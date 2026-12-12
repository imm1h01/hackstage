from fastapi import APIRouter

from app.core.config import Settings
from app.schemas.system import HealthResponse, SystemInfoResponse


def create_system_router(settings: Settings, dataset_available: bool) -> APIRouter:
    """Expose the identity and current capabilities of this application."""
    router = APIRouter(tags=["System"])

    @router.get("/health", summary="Check service liveness")
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service=settings.app_name, version=settings.app_version)

    @router.get("/system/info", summary="Get service information")
    def system_info() -> SystemInfoResponse:
        return SystemInfoResponse(
            name=settings.app_name,
            version=settings.app_version,
            environment=settings.app_env,
            modules=["artist_dataset"] if dataset_available else [],
            data_mode="synthetic" if dataset_available else "not_configured",
        )

    return router
