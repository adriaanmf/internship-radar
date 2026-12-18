from fastapi import APIRouter

from app.api.v1.endpoints import applications, auth, health, ingest, jobs, matches, profile

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(jobs.router)
api_router.include_router(matches.router)
api_router.include_router(ingest.router)
api_router.include_router(applications.router)
