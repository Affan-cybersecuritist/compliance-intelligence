from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from app.core.config import settings

class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str

class LoginRequest(BaseModel):
    username_or_email: str
    password: str

class FaceVerifyRequest(BaseModel):
    token: Optional[str] = None
    face_descriptor: Optional[List[float]] = None
    model_version: Optional[str] = settings.DEFAULT_MODEL_VERSION
    detection_confidence: Optional[float] = 1.0
    bounding_box: Optional[Dict[str, Any]] = None
    image_data: Optional[str] = None
    cosine_threshold: Optional[float] = None
    distance_threshold: Optional[float] = None
