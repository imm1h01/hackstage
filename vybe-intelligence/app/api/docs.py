from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

ASSET_DIRECTORY = Path(__file__).with_name("docs_assets")


def add_documentation(app: FastAPI) -> None:
    """Serve the interactive API documentation from local assets."""
    app.mount("/docs-assets", StaticFiles(directory=ASSET_DIRECTORY), name="docs-assets")

    @app.get("/docs", include_in_schema=False)
    def swagger_ui(request: Request) -> HTMLResponse:
        root = request.scope.get("root_path", "").rstrip("/")
        return get_swagger_ui_html(
            openapi_url=f"{root}/openapi.json",
            title=f"{escape(app.title)} | Swagger UI",
            swagger_js_url=f"{root}/docs-assets/swagger-ui-bundle.js",
            swagger_css_url=f"{root}/docs-assets/swagger-ui.css",
            swagger_favicon_url="data:,",
            swagger_ui_parameters={"validatorUrl": None},
        )

    @app.get("/redoc", include_in_schema=False)
    def redoc(request: Request) -> HTMLResponse:
        root = escape(request.scope.get("root_path", "").rstrip("/"))
        return HTMLResponse(
            f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{escape(app.title)} | ReDoc</title>
    <link rel="icon" href="data:,">
    <style>body {{ margin: 0 }}</style>
  </head>
  <body>
    <redoc spec-url="{root}/openapi.json" disable-telemetry="true"></redoc>
    <script type="module" src="{root}/docs-assets/redoc.standalone.js"></script>
  </body>
</html>""",
            headers={
                "Content-Security-Policy": "connect-src 'self'; img-src 'self' data:; "
                "font-src 'self' data:; script-src 'self'"
            },
        )
