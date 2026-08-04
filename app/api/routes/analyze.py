import hashlib
import os
import tempfile
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends

from app.api.dependencies import get_current_user_optional
from app.services.retrieval.parser import extract_text, chunk_text
from app.services.retrieval.retriever import get_retriever
from app.services.compliance.evaluator import ControlEvaluator
from app.services.reporting.report import build_report, build_dpdp_gap_analysis
from app.services.history import storage
from app.core.config import settings
from app.core.logger import logger
from app.core.metrics import MetricsTracker
from app.models.domain import Control, AnalysisReport, ComplianceResult
import json

router = APIRouter(prefix="/analyze", tags=["analyze"])

DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data"

try:
    with open(DATA_DIR / "iso27001_controls.json") as f:
        ISO_CONTROLS = [Control(**c) for c in json.load(f)["controls"]]
    with open(DATA_DIR / "dpdp_controls.json") as f:
        # dpdp controls might have 'overlap' in json but our model supports it via the Optional field
        DPDP_CONTROLS = [Control(**c) for c in json.load(f)["controls"]]
except Exception as e:
    logger.error(f"Error loading controls: {e}")
    ISO_CONTROLS = []
    DPDP_CONTROLS = []

FRAMEWORKS = {
    "iso27001": ISO_CONTROLS,
    "dpdp": DPDP_CONTROLS,
}

_ANALYSIS_CACHE: dict[str, dict] = {}
_ANALYSIS_PROGRESS: dict[str, dict] = {}

@router.get("/progress/{job_id}")
def get_analysis_progress(job_id: str):
    progress = _ANALYSIS_PROGRESS.get(job_id)
    if progress is None:
        return {"found": False, "completed": 0, "total": 0}
    return {"found": True, **progress}

@router.post("")
async def analyze_document(
    files: list[UploadFile] = File(...),
    limit: int | None = None,
    provider: str | None = None,
    frameworks: str = "iso27001,dpdp",
    retrieval_method: str | None = None,
    top_k: int = 2,
    job_id: str | None = None,
    user: dict | None = Depends(get_current_user_optional),
):
    tracker = MetricsTracker()
    user_id = user["user_id"] if user else None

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

    import time
    start_total = time.perf_counter()

    try:
        total_bytes = 0
        for f in files:
            suffix = Path(f.filename).suffix.lower()
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp_paths.append(tmp.name)
                while block := f.file.read(1024 * 1024):
                    total_bytes += len(block)
                    if total_bytes > settings.MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Combined upload too large — max {settings.MAX_UPLOAD_BYTES // (1024 * 1024)}MB total.",
                        )
                    tmp.write(block)

        start_parse = time.perf_counter()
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
        
        tracker.add_time("document_parsing_time_ms", (time.perf_counter() - start_parse) * 1000)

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
                llm_provider=provider or settings.LLM_PROVIDER,
                retrieval_method=retrieval_method or settings.RETRIEVAL_METHOD,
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
        
        evaluator = ControlEvaluator(provider=provider, metrics_tracker=tracker)
        for fw_name in requested:
            controls = FRAMEWORKS[fw_name]
            controls_to_run = controls[:limit] if limit else controls
            
            results, zero_chunk_count = await evaluator.evaluate_all(
                controls_to_run, retriever, framework=fw_name.upper(), top_k=top_k,
                on_progress=bump_progress,
            )
            
            reports[fw_name] = build_report(results)
            results_by_framework[fw_name] = (results, controls_to_run)
            total_controls += len(controls_to_run)
            total_zero_chunk += zero_chunk_count

        tracker.add_time("total_analysis_time_ms", (time.perf_counter() - start_total) * 1000)

        response = {
            "reports": reports,
            "llm_provider_used": evaluator.provider_name,
            "retrieval_method_used": getattr(retriever, "method_name", "unknown"),
            "chunks_indexed": len(chunks),
            "top_k": top_k,
            "metrics": tracker.get_metrics(),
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
