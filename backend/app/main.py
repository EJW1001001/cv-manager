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
def health():
    return {"status": "ok"}
