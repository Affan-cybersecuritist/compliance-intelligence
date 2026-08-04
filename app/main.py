from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import settings
from app.core.exceptions import setup_exception_handlers
from app.services.history import storage
from app.services.auth import auth
from app.api.routes.analyze import FRAMEWORKS

app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

setup_exception_handlers(app)

storage.init_db()
auth.init_user_db()

app.include_router(api_router)

@app.get("/")
def health_check():
    return {
        "status": "ok",
        "controls_loaded": {name: len(controls) for name, controls in FRAMEWORKS.items()},
    }

class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response

_FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND.exists():
    app.mount("/ui", NoCacheStaticFiles(directory=str(_FRONTEND), html=True), name="frontend")
