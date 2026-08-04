from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from .logger import logger

class ProviderUnavailableError(Exception):
    """The configured LLM backend can't be reached or isn't set up correctly."""
    pass

class AffinexError(Exception):
    """Base class for AFFINEX specific exceptions."""
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)

async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"[GlobalError] Unhandled exception on {request.url.path}: {exc}")
    err_msg = str(exc) or "Internal server error during processing."
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "success": False,
            "error": err_msg,
            "detail": f"Internal Server Error",
        },
    )

async def custom_http_exception_handler(request: Request, exc: HTTPException):
    detail_str = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    logger.warning(f"[HTTPError] {exc.status_code} on {request.url.path}: {detail_str}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status": "error",
            "success": False,
            "error": detail_str,
            "detail": exc.detail,
        },
    )

async def provider_unavailable_handler(request: Request, exc: ProviderUnavailableError):
    logger.error(f"[ProviderError] {exc}")
    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "success": False,
            "error": str(exc),
            "detail": "LLM Provider Unavailable",
        }
    )

async def affinex_exception_handler(request: Request, exc: AffinexError):
    logger.warning(f"[AffinexError] {exc.status_code} on {request.url.path}: {exc.message}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status": "error",
            "success": False,
            "error": exc.message,
            "detail": exc.message,
        },
    )

def setup_exception_handlers(app):
    app.add_exception_handler(Exception, global_exception_handler)
    app.add_exception_handler(HTTPException, custom_http_exception_handler)
    app.add_exception_handler(ProviderUnavailableError, provider_unavailable_handler)
    app.add_exception_handler(AffinexError, affinex_exception_handler)
