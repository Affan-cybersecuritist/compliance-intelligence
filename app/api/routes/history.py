from fastapi import APIRouter, HTTPException, Depends
from app.services.history import storage
from app.api.dependencies import get_current_user_optional

router = APIRouter(prefix="/history", tags=["history"])

@router.get("/")
def list_history(limit: int = 50, user: dict | None = Depends(get_current_user_optional)):
    """Summary of past /analyze runs for the active user (newest first)."""
    user_id = user["user_id"] if user else None
    return {"runs": storage.list_runs(limit=limit, user_id=user_id)}

@router.delete("/")
def clear_history(user: dict | None = Depends(get_current_user_optional)):
    """Deletes stored analysis runs for the active user."""
    user_id = user["user_id"] if user else None
    count = storage.clear_runs(user_id=user_id)
    return {"status": "ok", "deleted_count": count}

@router.get("/{run_id}")
def get_history_run(run_id: int, user: dict | None = Depends(get_current_user_optional)):
    """Full stored report for one past run."""
    user_id = user["user_id"] if user else None
    run = storage.get_run(run_id, user_id=user_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"No history entry with id {run_id}")
    return run
