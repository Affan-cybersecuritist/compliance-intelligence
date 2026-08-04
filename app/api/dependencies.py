from fastapi import Header, HTTPException
from app.services.auth import auth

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
