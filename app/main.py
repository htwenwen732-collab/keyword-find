from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from app.providers import PROVIDER_CLASSES
from app.search_service import SearchService


BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title="KeywordFind", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
search_service = SearchService()


@app.middleware("http")
async def security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.on_event("shutdown")
async def shutdown() -> None:
    await search_service.close()


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "sources": [
                {"key": key, "label": provider.label}
                for key, provider in PROVIDER_CLASSES.items()
            ]
        },
    )


@app.get("/api/sources")
async def sources() -> dict[str, list[dict[str, str]]]:
    return {
        "sources": [
            {"key": key, "label": provider.label}
            for key, provider in PROVIDER_CLASSES.items()
        ]
    }


@app.get("/api/search")
async def search(
    q: str = Query(min_length=2, max_length=100),
    sources: str = "",
    limit: int = Query(default=10, ge=1, le=20),
) -> dict[str, object]:
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="關鍵字不可為空")

    selected = [source.strip() for source in sources.split(",") if source.strip()]
    unknown = [source for source in selected if source not in PROVIDER_CLASSES]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"未知來源：{', '.join(unknown)}",
        )
    return await search_service.search(query, selected, limit)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}

