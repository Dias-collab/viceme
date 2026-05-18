from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import (
    routes_feedback,
    routes_calendar,
    routes_goals,
    routes_life_schedule,
    routes_plans,
    routes_profile,
    routes_rag,
    routes_voice,
)
from app.config import get_settings
from app.db.session import init_db
from app.automation.scheduler import start_scheduler_from_settings
from app.safety.rate_limit import InMemoryRateLimiter


settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler = None
    if settings.autonomous_scheduler_enabled:
        scheduler = start_scheduler_from_settings()
        app.state.autonomous_scheduler = scheduler
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
rate_limiter = InMemoryRateLimiter(max_requests=120, window_seconds=60)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)
    user_key = request.headers.get("x-user-id")
    client_host = request.client.host if request.client else "unknown"
    key = user_key or client_host
    if not rate_limiter.allow(key):
        return JSONResponse(
            status_code=429,
            content={"detail": "rate limit exceeded", "limit": rate_limiter.max_requests, "window_seconds": rate_limiter.window_seconds},
        )
    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(rate_limiter.max_requests)
    response.headers["X-RateLimit-Remaining"] = str(rate_limiter.remaining(key))
    return response

app.include_router(routes_profile.router)
app.include_router(routes_life_schedule.router)
app.include_router(routes_goals.router)
app.include_router(routes_plans.router)
app.include_router(routes_feedback.router)
app.include_router(routes_rag.router)
app.include_router(routes_calendar.router)
app.include_router(routes_voice.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}
