from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def mount_spa(app: FastAPI, dist: Path) -> bool:
    """Serve a built single-page app for paths nothing else handles.

    Done in the 404 handler rather than with a catch-all route, so real routes, methods and error codes are untouched:
    an unknown /api or /mcp path stays a JSON 404 and a POST to an unknown path is still a 404.
    """
    root = dist.resolve()
    if not (root / "index.html").is_file():
        return False

    @app.exception_handler(StarletteHTTPException)
    async def fallback(request: Request, exc: StarletteHTTPException):
        path = request.url.path.lstrip("/")
        if exc.status_code == 404 and request.method in ("GET", "HEAD") and not path.startswith(("api/", "mcp")) and path != "api":
            target = (root / path).resolve()
            if path and target.is_file() and root in target.parents:  # never serve outside dist (../ tricks)
                return FileResponse(target)
            return FileResponse(root / "index.html")
        if exc.status_code == 404:
            return JSONResponse({"error": {"code": "NOT_FOUND", "message": "Not found."}}, status_code=404)
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))
    return True
