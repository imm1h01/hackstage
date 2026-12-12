import uvicorn

from app.core.config import Settings
from app.core.logging import server_log_config
from app.main import create_app


def main() -> None:
    """Run the API with the local environment and server configuration."""
    settings = Settings()
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        log_config=server_log_config(settings.log_level),
        access_log=False,
    )


if __name__ == "__main__":
    main()
