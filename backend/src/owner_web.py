"""Same-origin UI. Authentication is enforced by Cloud Run IAM/IAP."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteError


class Frontend(StaticFiles):
    async def get_response(self, path, scope):
        if any(part.startswith(".") for part in Path(path).parts):
            raise HTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except StarletteError as error:
            if error.status_code != 404:
                raise
            request = Request(scope)
            if (Path(path).suffix or ".." in Path(path).parts
                    or "text/html" not in request.headers.get("accept", "")):
                raise
            return await super().get_response("index.html", scope)


def attach_frontend(app: FastAPI, root: Path):
    if not (root / "index.html").is_file():
        raise RuntimeError("Missing frontend build")

    @app.api_route("/api", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/api/{rest:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def unknown_api():
        raise HTTPException(status_code=404)

    app.mount("/", Frontend(directory=root, html=True), name="frontend")
    return app
