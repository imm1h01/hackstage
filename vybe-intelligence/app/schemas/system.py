from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness and service identity."""

    status: Literal["ok"]
    service: str
    version: str


class SystemInfoResponse(BaseModel):
    """Service identity, environment and enabled capabilities."""

    name: str
    version: str
    environment: str
    modules: list[str]
    data_mode: Literal["not_configured", "synthetic"]
