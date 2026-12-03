from fastapi import APIRouter
from app.api.routes import experience_content
from app.api.routes import carousels

from app.api.routes import ai, candidates, content, content_planner, experiences, health, lessons, series, settings, sources, visual

api_router = APIRouter()
api_router.include_router(health.router, tags=["system"])
api_router.include_router(settings.router, prefix="/settings", tags=["settings"])
api_router.include_router(lessons.router, prefix="/lessons", tags=["lessons"])
api_router.include_router(candidates.router, prefix="/lesson-candidates", tags=["inbox"])
api_router.include_router(sources.router, prefix="/sources", tags=["sources"])
api_router.include_router(series.router, prefix="/series", tags=["series"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(content.router, prefix="/content", tags=["content"])
api_router.include_router(content_planner.router, prefix="/content-planner", tags=["content-planner"])
api_router.include_router(experiences.router, prefix="/experiences", tags=["experiences"])

api_router.include_router(visual.router, tags=["visual"])
api_router.include_router(experience_content.router, tags=["experience-studio"])
api_router.include_router(carousels.router)
