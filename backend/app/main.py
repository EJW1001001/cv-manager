"""FastAPI entry point: ``uvicorn backend.app.main:app`` (run from the repository root).

The Vite dev server proxies ``/api`` to this app, so CORS only matters when the
frontend is opened from another origin.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import applications, ats, dashboard, inbox, profile

app = FastAPI(title="CV Manager API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(applications.router)
app.include_router(profile.router)
app.include_router(ats.router)
app.include_router(inbox.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness probe used by ``launcher/start.ps1`` to know the backend is up."""
    return {"status": "ok"}
