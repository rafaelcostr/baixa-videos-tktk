from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import (
    admin,
    collections,
    contentos,
    dashboard,
    discovery,
    media,
    schedules,
    search,
    semantic,
    videos,
    webhooks,
)
from app.config import settings
from app.core.health import readiness_status
from app.core.scale import scale_status
from app.database.db import init_db
from app.services.scheduler_service import load_scheduled_jobs, shutdown_scheduler, start_scheduler
from app.workers.job_queue import job_queue

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'"
        )
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.max_request_body_bytes:
                    return JSONResponse(status_code=413, content={"detail": "Requisição muito grande"})
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Content-Length inválido"})
        return await call_next(request)


class ApiV1AliasMiddleware(BaseHTTPMiddleware):
    """Expõe /api/v1/* como alias estável de /api/*."""

    async def dispatch(self, request: Request, call_next):
        path = request.scope.get("path") or ""
        if path.startswith("/api/v1/"):
            request.scope["path"] = "/api/" + path[len("/api/v1/") :]
        elif path == "/api/v1":
            request.scope["path"] = "/api"
        return await call_next(request)


@asynccontextmanager
async def lifespan(_: FastAPI):
    public_hosts = {"0.0.0.0", "::"}
    if settings.host.strip() in public_hosts and not (
        settings.require_api_key and settings.contentos_api_key.strip()
    ):
        raise RuntimeError(
            "Servidor público exige REQUIRE_API_KEY=true e CONTENTOS_API_KEY configurada"
        )
    await init_db()
    job_queue.workers = settings.worker_concurrency
    await job_queue.start()
    start_scheduler()
    await load_scheduled_jobs()
    try:
        from datetime import datetime, timezone

        from sqlalchemy import select

        from app.database.db import SessionLocal
        from app.database.models import Collection
        from app.services.library_sync import purge_missing_library_videos

        async with SessionLocal() as session:
            removed = await purge_missing_library_videos(session, force=True)
            if removed:
                print(f"Biblioteca: {removed} itens sem arquivo removidos na inicialização")

            # Coletas órfãs (app reiniciou no meio) — libera a UI.
            stuck = await session.execute(
                select(Collection).where(
                    Collection.status.in_(("pending", "searching", "processing"))
                )
            )
            reset = 0
            for collection in stuck.scalars():
                collection.status = "failed"
                collection.error_message = (
                    "Coleta interrompida (app reiniciou ou busca travou). "
                    "Remova e inicie de novo."
                )
                collection.completed_at = datetime.now(timezone.utc)
                reset += 1
            if reset:
                await session.commit()
                print(f"Coletas: {reset} travada(s) marcada(s) como falha na inicialização")
    except Exception as exc:
        print(f"Aviso sync biblioteca: {exc}")
    yield
    shutdown_scheduler()
    await job_queue.shutdown()


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(ApiV1AliasMiddleware)

app.include_router(collections.router)
app.include_router(discovery.router)
app.include_router(media.router)
app.include_router(videos.router)
app.include_router(search.router)
app.include_router(schedules.router)
app.include_router(semantic.router)
app.include_router(contentos.router)
app.include_router(dashboard.router)
app.include_router(webhooks.router)
app.include_router(admin.router)

if settings.storage_backend.strip().lower() == "local":
    app.mount("/media", StaticFiles(directory=str(settings.media_dir)), name="media")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name}

@app.get("/health/live")
async def health_live():
    return {"status": "ok"}

@app.get("/health/ready")
async def health_ready():
    payload = await readiness_status()
    return JSONResponse(status_code=200 if payload["ready"] else 503, content=payload)


@app.get("/health/scale")
async def health_scale():
    return {"status": "ok", **scale_status()}
