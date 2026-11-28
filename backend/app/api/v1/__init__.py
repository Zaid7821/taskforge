from fastapi import APIRouter

from app.api.v1 import ai, auth, collab, issues, orgs, planning, projects, realtime, reports

router = APIRouter()
for module in (auth, orgs, projects, issues, planning, collab, reports, ai, realtime):
    router.include_router(module.router)
