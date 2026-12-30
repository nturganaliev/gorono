from fastapi import APIRouter

from app.api.v1 import admin, assignments, auth, health, notifications, public, school, schools

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(schools.router)
api_router.include_router(assignments.router)
api_router.include_router(public.router)
api_router.include_router(notifications.router)
api_router.include_router(school.router)
api_router.include_router(admin.router)
