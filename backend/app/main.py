"""FastAPI entry point: ``uvicorn backend.app.main:app`` (run from the repository root).

The Vite dev server proxies ``/api`` to this app, so requests are same-origin and CORS only
matters when the frontend is opened from another origin (development only).
"""

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .api import applications, ats, auth, dashboard, inbox, profile

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Refuse to start with an unsafe production configuration (e.g. missing ``SECRET_KEY``)."""
    config.validate_startup()
    yield


app = FastAPI(title="CV Manager API", lifespan=lifespan)

if not config.is_production():
    # Production is same-origin behind the reverse proxy: no cross-origin access at all.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["Content-Type", config.CSRF_HEADER],
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Add conservative security headers to every response.

    ``X-Frame-Options: SAMEORIGIN`` (not DENY) because the app embeds its own PDFs.
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'self'")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if config.cookie_secure():
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith("/api/auth/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(applications.router)
app.include_router(profile.router)
app.include_router(ats.router)
app.include_router(inbox.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness probe used by ``launcher/start.ps1`` to know the backend is up."""
    return {"status": "ok"}
