"""
FastAPI backend for the Compliance Gap Analyzer.

Single main endpoint: upload a policy document -> get back a gap analysis
report against one or more compliance frameworks (ISO 27001, DPDP Act).

Run with: uvicorn app.main:app --reload
"""

import json
import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.document_parser import extract_text, chunk_text
from app.services.retriever import get_retriever
from app.services.evaluator import ControlEvaluator, ProviderUnavailableError
from app.services.report import build_report, build_dpdp_gap_analysis
from app.services import storage, auth

app = FastAPI(title="Compliance Gap Analyzer", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this before any real deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

with open(DATA_DIR / "iso27001_controls.json") as f:
    ISO_CONTROLS = json.load(f)["controls"]

with open(DATA_DIR / "dpdp_controls.json") as f:
    DPDP_CONTROLS = json.load(f)["controls"]

FRAMEWORKS = {
    "iso27001": ISO_CONTROLS,
    "dpdp": DPDP_CONTROLS,
}

storage.init_db()
auth.init_user_db()

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20MB — plenty for a policy document


import hashlib

_ANALYSIS_CACHE: dict[str, dict] = {}

# In-memory per-request progress, keyed by a client-generated job_id. The
# frontend polls GET /analyze/progress/{job_id} while the main /analyze
# request is still in flight, so the "Analyzing" screen can show real
# "N of M controls done" instead of a progress bar frozen at a hardcoded
# percentage for the entire multi-minute run — which read as the app having
# hung, not as it being slow.
_ANALYSIS_PROGRESS: dict[str, dict] = {}


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class LoginRequest(BaseModel):
    username_or_email: str
    password: str


class FaceVerifyRequest(BaseModel):
    token: str | None = None
    face_descriptor: list[float] | None = None


def get_current_user_optional(authorization: str | None = Header(None)) -> dict | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1]
    return auth.verify_session_token(token)


def get_current_user_required(authorization: str | None = Header(None)) -> dict:
    user = get_current_user_optional(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
    return user


@app.post("/auth/register")
def register(req: RegisterRequest):
    try:
        user_info = auth.register_user(req.username, req.email, req.password)
        token = auth.generate_session_token(user_info["user_id"], user_info["username"])
        return {
            "status": "ok",
            "message": "User registered successfully.",
            "user": user_info,
            "token": token,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/auth/login")
def login(req: LoginRequest):
    user = auth.authenticate_user(req.username_or_email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")
    token = auth.generate_session_token(user["user_id"], user["username"])
    return {
        "status": "ok",
        "message": "Credentials verified. Face verification required next.",
        "user": user,
        "pre_auth_token": token,
    }


@app.post("/auth/verify-face")
def verify_face(req: FaceVerifyRequest, authorization: str | None = Header(None)):
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1]
    elif req.token:
        token = req.token

    user = auth.verify_session_token(token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid token.")

    # face_descriptor is the 128-value embedding face-api.js extracts from a live
    # camera frame in the browser — no descriptor means no face was actually
    # detected client-side (empty frame, covered face, camera blocked), so there
    # is nothing real to check and the request is rejected before it can even
    # reach the enroll-or-compare logic below.
    if not req.face_descriptor or len(req.face_descriptor) != auth.FACE_DESCRIPTOR_LENGTH:
        raise HTTPException(
            status_code=400,
            detail="No face descriptor received — make sure your face is clearly visible to the camera and try again.",
        )

    result = auth.verify_or_enroll_face(user["user_id"], req.face_descriptor)
    if not result["match"]:
        raise HTTPException(
            status_code=401,
            detail="This face does not match the biometric profile enrolled for this account.",
        )

    return {
        "status": "ok",
        "message": (
            "Face enrolled for this account — this is now the only face that can log in as this user."
            if result["enrolled_now"]
            else "Biometric face verification successful. Access granted."
        ),
        "enrolled_now": result["enrolled_now"],
        "distance": result["distance"],
        "user": user,
        "token": token,
    }


@app.get("/auth/me")
def get_me(authorization: str | None = Header(None)):
    curr_user = get_current_user_required(authorization)
    return {"user": curr_user}


@app.get("/")
def health_check():
    return {
        "status": "ok",
        "controls_loaded": {name: len(controls) for name, controls in FRAMEWORKS.items()},
    }


@app.get("/analyze/progress/{job_id}")
def get_analysis_progress(job_id: str):
    """Polled by the frontend during a long-running /analyze call to show
    real progress instead of a static bar. Returns found=False once the
    job is done and cleaned up (or if the id never existed)."""
    progress = _ANALYSIS_PROGRESS.get(job_id)
    if progress is None:
        return {"found": False, "completed": 0, "total": 0}
    return {"found": True, **progress}


@app.post("/analyze")
async def analyze_document(
    files: list[UploadFile] = File(...),
    limit: int | None = None,
    provider: str | None = None,
    frameworks: str = "iso27001,dpdp",
    retrieval_method: str | None = None,
    top_k: int = 2,
    job_id: str | None = None,
    authorization: str | None = Header(None),
):
    current_user = get_current_user_optional(authorization)
    user_id = current_user["user_id"] if current_user else None

    requested = [f.strip().lower() for f in frameworks.split(",") if f.strip()]
    unknown = [f for f in requested if f not in FRAMEWORKS]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown framework(s): {unknown}. Choose from {list(FRAMEWORKS)}.",
        )

    if not files:
        raise HTTPException(status_code=400, detail="No file uploaded.")

    for f in files:
        suffix = Path(f.filename).suffix.lower()
        if suffix not in (".pdf", ".docx", ".txt", ".md"):
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {suffix} ({f.filename})")

    tmp_paths: list[str] = []
    combined_filename = files[0].filename if len(files) == 1 else f"{files[0].filename} (+{len(files) - 1} more)"

    try:
        total_bytes = 0
        for f in files:
            suffix = Path(f.filename).suffix.lower()
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp_paths.append(tmp.name)
                while block := f.file.read(1024 * 1024):
                    total_bytes += len(block)
                    if total_bytes > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Combined upload too large — max {MAX_UPLOAD_BYTES // (1024 * 1024)}MB total.",
                        )
                    tmp.write(block)

        text_parts = []
        for f, tmp_path in zip(files, tmp_paths):
            try:
                part_text = extract_text(tmp_path)
            except Exception as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Could not read '{f.filename}' — it may be corrupted or not a valid file. ({e})",
                )
            if part_text.strip():
                text_parts.append(f"--- {f.filename} ---\n\n{part_text.strip()}")

        if not text_parts:
            raise HTTPException(status_code=400, detail="Could not extract any text from the uploaded document(s).")

        text = "\n\n".join(text_parts)
        doc_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cache_key = f"{doc_hash}:{','.join(requested)}:{provider}:{limit}:{top_k}"

        if cache_key in _ANALYSIS_CACHE:
            cached_resp = dict(_ANALYSIS_CACHE[cache_key])
            cached_resp["history_id"] = storage.save_run(
                filename=combined_filename,
                frameworks=",".join(requested),
                llm_provider=provider or "ollama",
                retrieval_method=retrieval_method or "embeddings",
                response=cached_resp,
                user_id=user_id,
            )
            return cached_resp

        chunks = chunk_text(text)

        try:
            retriever = get_retriever(retrieval_method)
            retriever.index_chunks(chunks)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        if job_id:
            expected_total = sum(
                len(FRAMEWORKS[fw][:limit] if limit else FRAMEWORKS[fw]) for fw in requested
            )
            _ANALYSIS_PROGRESS[job_id] = {"completed": 0, "total": expected_total}

        def bump_progress():
            if job_id and job_id in _ANALYSIS_PROGRESS:
                _ANALYSIS_PROGRESS[job_id]["completed"] += 1

        reports = {}
        results_by_framework = {}
        total_controls = 0
        total_zero_chunk = 0
        try:
            evaluator = ControlEvaluator(provider=provider)
            for fw_name in requested:
                controls = FRAMEWORKS[fw_name]
                controls_to_run = controls[:limit] if limit else controls
                results, zero_chunk_count = await evaluator.evaluate_all(
                    controls_to_run, retriever, framework=fw_name.upper(), top_k=top_k,
                    on_progress=bump_progress,
                )
                results_dicts = [r.to_dict() for r in results]
                reports[fw_name] = build_report(results_dicts)
                results_by_framework[fw_name] = (results_dicts, controls_to_run)
                total_controls += len(controls_to_run)
                total_zero_chunk += zero_chunk_count
        except ProviderUnavailableError as e:
            raise HTTPException(status_code=503, detail=str(e))

        response = {
            "reports": reports,
            "llm_provider_used": evaluator.provider_name,
            "retrieval_method_used": getattr(retriever, "method_name", "unknown"),
            "chunks_indexed": len(chunks),
            "top_k": top_k,
        }

        if total_controls and (total_zero_chunk / total_controls) >= 0.85:
            response["document_relevance_warning"] = (
                "This document doesn't appear to contain content relevant to most of the "
                "checked controls — retrieval found no matching text for "
                f"{total_zero_chunk} of {total_controls} controls. Double-check you uploaded "
                "the intended policy document; the scores below likely just reflect a mismatch, "
                "not real compliance gaps."
            )

        if "dpdp" in results_by_framework:
            dpdp_results, dpdp_controls_used = results_by_framework["dpdp"]
            response["dpdp_gap_analysis"] = build_dpdp_gap_analysis(dpdp_results, dpdp_controls_used)

        _ANALYSIS_CACHE[cache_key] = response

        response["history_id"] = storage.save_run(
            filename=combined_filename,
            frameworks=",".join(requested),
            llm_provider=evaluator.provider_name,
            retrieval_method=getattr(retriever, "method_name", "unknown"),
            response=response,
            user_id=user_id,
        )

        return response

    finally:
        for tmp_path in tmp_paths:
            os.unlink(tmp_path)
        if job_id:
            _ANALYSIS_PROGRESS.pop(job_id, None)


@app.get("/history")
def list_history(limit: int = 50, authorization: str | None = Header(None)):
    """Summary of past /analyze runs for the active user (newest first)."""
    current_user = get_current_user_optional(authorization)
    user_id = current_user["user_id"] if current_user else None
    return {"runs": storage.list_runs(limit=limit, user_id=user_id)}


@app.delete("/history")
def clear_history(authorization: str | None = Header(None)):
    """Deletes stored analysis runs for the active user."""
    current_user = get_current_user_optional(authorization)
    user_id = current_user["user_id"] if current_user else None
    count = storage.clear_runs(user_id=user_id)
    return {"status": "ok", "deleted_count": count}


@app.get("/history/{run_id}")
def get_history_run(run_id: int, authorization: str | None = Header(None)):
    """Full stored report for one past run, ensuring multi-tenant data access control."""
    current_user = get_current_user_optional(authorization)
    user_id = current_user["user_id"] if current_user else None
    run = storage.get_run(run_id, user_id=user_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"No history entry with id {run_id}")
    return run


# Mount frontend after all API routes so API routes always take priority.
# no-cache: this project is under active local iteration, and a stale
# cached index.html/app.js silently running against a newer /analyze
# contract (e.g. a field rename) produces confusing "it's broken" bugs
# that have nothing to do with the actual code on disk.
class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response


_FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND.exists():
    app.mount("/ui", NoCacheStaticFiles(directory=str(_FRONTEND), html=True), name="frontend")
