from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from app.auth import (
    AuthConfig,
    SESSION_COOKIE_NAME,
    create_session_token,
    load_auth_config,
    verify_credentials,
    verify_session_token,
)
from app.providers import PROVIDER_CLASSES
from app.search_service import SearchService


BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title="KeywordFind", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
search_service = SearchService()


def _current_user(request: Request, config: AuthConfig) -> str | None:
    if not config.enabled:
        return None
    token = request.cookies.get(SESSION_COOKIE_NAME)
    return verify_session_token(token, config)


def _is_cookie_secure(request: Request, config: AuthConfig) -> bool:
    if config.cookie_secure is not None:
        return config.cookie_secure
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    return request.url.scheme == "https" or forwarded_proto == "https"


def require_api_auth(request: Request) -> None:
    config = load_auth_config()
    if config.enabled and _current_user(request, config) is None:
        raise HTTPException(status_code=401, detail="請先登入")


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
    if not request.url.path.startswith("/static/") and load_auth_config().enabled:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.on_event("shutdown")
async def shutdown() -> None:
    await search_service.close()


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> Response:
    config = load_auth_config()
    if not config.enabled or _current_user(request, config) is not None:
        return RedirectResponse(url="/", status_code=303)
    error = None
    status_code = 200
    if not config.configured:
        error = "尚未設定登入帳號或密碼雜湊，請檢查伺服器環境變數。"
        status_code = 503
    return templates.TemplateResponse(
        request,
        "login.html",
        {"error": error},
        status_code=status_code,
    )


@app.post("/login", response_class=HTMLResponse)
async def login_submit(request: Request) -> Response:
    config = load_auth_config()
    if not config.enabled:
        return RedirectResponse(url="/", status_code=303)
    if not config.configured:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "尚未設定登入帳號或密碼雜湊，請檢查伺服器環境變數。"},
            status_code=503,
        )

    body = await request.body()
    if len(body) > 8192:
        raise HTTPException(status_code=400, detail="請求內容過大")
    try:
        form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="無法解析表單資料")

    username = form.get("username", [""])[0].strip()
    password = form.get("password", [""])[0]
    if not verify_credentials(username, password, config):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "帳號或密碼錯誤。"},
            status_code=401,
        )

    token = create_session_token(config.username, config.session_secret, config.ttl_seconds)
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=config.ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request, config),
        path="/",
    )
    return response


@app.post("/logout")
async def logout() -> RedirectResponse:
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return response


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> Response:
    config = load_auth_config()
    user = _current_user(request, config)
    if config.enabled and user is None:
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "auth_enabled": config.enabled,
            "current_user": user,
            "top_ai_keywords": search_service.get_top_ai_keywords(),
            "sources": [
                {"key": key, "label": provider.label}
                for key, provider in PROVIDER_CLASSES.items()
            ],
        },
    )


@app.get("/api/sources", dependencies=[Depends(require_api_auth)])
async def sources() -> dict[str, list[dict[str, str]]]:
    return {
        "sources": [
            {"key": key, "label": provider.label}
            for key, provider in PROVIDER_CLASSES.items()
        ]
    }


@app.get("/api/top-ai-keywords", dependencies=[Depends(require_api_auth)])
async def top_ai_keywords(refresh: bool = False) -> dict[str, object]:
    items = await search_service.get_top_ai_keywords_live(
        limit=5,
        force_refresh=refresh,
    )
    return {"items": items}


@app.post("/api/top-ai-keywords/hit", dependencies=[Depends(require_api_auth)])
async def top_ai_keyword_hit(
    q: str = Query(min_length=2, max_length=100),
) -> dict[str, object]:
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="關鍵字不可為空")
    search_service.keyword_stats.record(query)
    items = await search_service.get_top_ai_keywords_live(limit=5)
    return {"query": query, "items": items}


@app.get("/api/related-ai-searches", dependencies=[Depends(require_api_auth)])
async def related_ai_searches(
    q: str = Query(min_length=2, max_length=100),
) -> dict[str, object]:
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="關鍵字不可為空")
    search_service.keyword_stats.record(query)
    items = await search_service.fetch_related_ai_searches(query)
    top_items = await search_service.get_top_ai_keywords_live(limit=5)
    return {"query": query, "items": items, "top_ai_keywords": top_items}


@app.get("/api/search", dependencies=[Depends(require_api_auth)])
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

