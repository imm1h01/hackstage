from copy import deepcopy
from typing import Any

from uvicorn.config import LOGGING_CONFIG

from app.core.config import LogLevel


def server_log_config(level: LogLevel) -> dict[str, Any]:
    """Use Uvicorn's console formatting for application events."""
    config = deepcopy(LOGGING_CONFIG)
    config["loggers"]["app"] = {"handlers": ["default"], "level": level, "propagate": False}
    return config
