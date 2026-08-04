from fastapi import APIRouter, HTTPException, Depends, Header
from fastapi.responses import JSONResponse

from app.models.api import RegisterRequest, LoginRequest, FaceVerifyRequest
from app.services.auth import auth
from app.services.biometrics import biometrics
from app.api.dependencies import get_current_user_required, get_current_user_optional
from app.core.logger import logger
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register")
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

@router.post("/login")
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

@router.post("/verify-face")
def verify_face(req: FaceVerifyRequest, authorization: str | None = Header(None)):
    logger.info("[BiometricAPI] Stage 1: Request received for biometric face verification")

    try:
        token = None
        if authorization and authorization.startswith("Bearer "):
            token = authorization.split(" ", 1)[1]
        elif req.token:
            token = req.token

        user = auth.verify_session_token(token) if token else None
        if not user:
            logger.warning("[BiometricAPI] Stage 1: Session expired or invalid token")
            return JSONResponse(
                status_code=401,
                content={
                    "status": "error",
                    "success": False,
                    "verified": False,
                    "error": "Session expired or invalid token.",
                    "failure_reason": "Session expired or invalid token.",
                    "detail": "Session expired or invalid token.",
                    "verification_report": {"decision": "REJECTED", "failure_reason": "Session expired"},
                },
            )

        user_id = user["user_id"]
        logger.info(f"[BiometricAPI] Stage 1: Session validated for user_id={user_id}")

        quality_report = None
        if req.image_data:
            logger.info("[BiometricAPI] Stage 2: Base64 OpenCV frame image received — decoding frame")
            bgr_img = biometrics.decode_base64_image(req.image_data)
            if bgr_img is not None:
                logger.info(f"[BiometricAPI] Stage 3: Frame decoded ({bgr_img.shape[1]}x{bgr_img.shape[0]}px). Converting BGR -> RGB & applying CLAHE")
                rgb_img = biometrics.convert_bgr_to_rgb(bgr_img)
                norm_rgb = biometrics.normalize_lighting(rgb_img)
                quality_report = biometrics.assess_face_quality(bgr_img, req.bounding_box)
                logger.info(f"[BiometricAPI] Stage 3: Face quality assessment complete: passed={quality_report['passed']}")

                if not quality_report["passed"]:
                    warn_msg = "; ".join(quality_report["warnings"])
                    logger.warning(f"[BiometricAPI] Stage 3: Quality check failed: {warn_msg}")
                    return JSONResponse(
                        status_code=400,
                        content={
                            "status": "error",
                            "success": False,
                            "verified": False,
                            "error": f"Face quality check failed: {warn_msg}",
                            "failure_reason": f"Face quality check failed: {warn_msg}",
                            "detail": f"Face quality check failed: {warn_msg}",
                            "quality": quality_report,
                            "verification_report": {"decision": "REJECTED", "failure_reason": warn_msg},
                        },
                    )

        if not req.face_descriptor or len(req.face_descriptor) != settings.FACE_DESCRIPTOR_LENGTH:
            err = f"No face descriptor received — expected {settings.FACE_DESCRIPTOR_LENGTH}-d vector"
            logger.warning(f"[BiometricAPI] Stage 4: {err}")
            return JSONResponse(
                status_code=400,
                content={
                    "status": "error",
                    "success": False,
                    "verified": False,
                    "error": err,
                    "failure_reason": err,
                    "detail": err,
                    "verification_report": {"decision": "REJECTED", "failure_reason": err},
                },
            )

        model_ver = req.model_version or settings.DEFAULT_MODEL_VERSION
        confidence = req.detection_confidence if req.detection_confidence is not None else 1.0
        logger.info(f"[BiometricAPI] Stage 4: Embedding vector size {len(req.face_descriptor)}-d confirmed")

        logger.info(f"[BiometricAPI] Stage 5 & 6: Performing database lookup & vector similarity calculation")
        report = auth.verify_or_enroll_face(
            user_id=user_id,
            descriptor=req.face_descriptor,
            model_version=model_ver,
            detection_confidence=confidence,
            bounding_box=req.bounding_box,
            cosine_threshold=req.cosine_threshold,
            distance_threshold=req.distance_threshold,
        )

        logger.info(f"[BiometricAPI] Stage 7: Decision: {report['decision']}")

        if not report["match"]:
            reason = report.get("failure_reason") or "Biometric face verification failed."
            logger.warning(f"[BiometricAPI] Stage 8: Verification rejected for user_id={user_id}: {reason}")
            return JSONResponse(
                status_code=401,
                content={
                    "status": "error",
                    "success": False,
                    "verified": False,
                    "enrolled_now": False,
                    "error": reason,
                    "failure_reason": reason,
                    "detail": f"Biometric verification failed — {reason}",
                    "verification_report": report,
                    "report": report,
                    "quality": quality_report,
                },
            )

        success_msg = (
            "Face enrolled for this account — this is now the only face that can log in as this user."
            if report["enrolled_now"]
            else "Biometric face verification successful. Access granted."
        )
        logger.info(f"[BiometricAPI] Stage 8: Verification SUCCESS for user_id={user_id} — returning HTTP 200 JSON")

        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "success": True,
                "verified": True,
                "message": success_msg,
                "enrolled_now": report["enrolled_now"],
                "verification_report": report,
                "report": report,
                "quality": quality_report,
                "user": user,
                "token": token,
            },
        )

    except Exception as e:
        logger.exception(f"[BiometricAPI] Unhandled exception in verify_face: {e}")
        err_str = str(e) or "Internal server error during biometric verification."
        fallback_report = {
            "detection_confidence": req.detection_confidence or 0.0,
            "embedding_generated": bool(req.face_descriptor),
            "embedding_vector_size": len(req.face_descriptor) if req.face_descriptor else 0,
            "cosine_similarity": 0.0,
            "euclidean_distance": 999.0,
            "cosine_threshold": req.cosine_threshold or settings.DEFAULT_COSINE_THRESHOLD,
            "distance_threshold": req.distance_threshold or settings.DEFAULT_DISTANCE_THRESHOLD,
            "decision": "REJECTED",
            "failure_reason": err_str,
        }
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "success": False,
                "verified": False,
                "error": err_str,
                "failure_reason": err_str,
                "detail": f"Internal Server Error: {err_str}",
                "verification_report": fallback_report,
                "report": fallback_report,
            },
        )

@router.get("/me")
def get_me(user: dict = Depends(get_current_user_required)):
    return {"user": user}

@router.post("/reset-face")
def reset_face(user: dict = Depends(get_current_user_required)):
    auth.reset_face_descriptor(user["user_id"])
    return {"status": "ok", "message": "Enrolled face profile cleared. You can now enroll a new face."}
