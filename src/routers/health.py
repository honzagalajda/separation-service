from fastapi import APIRouter

router = APIRouter()


@router.get(
    "/health",
    summary="Check that the service is up",
    description='Render\'s health check. Always answers `{"ok": true}`.',
)
def check_health() -> dict:
    return {"ok": True}
