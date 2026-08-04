from fastapi import APIRouter
from app.api.routes import auth, analyze, history

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(analyze.router)
api_router.include_router(history.router)
