from fastapi import APIRouter

# from app.api.routes import items, login, private, users, utils, resumes
from app.api.routes import resumes
from app.core.config import settings

api_router = APIRouter()
# api_router.include_router(login.router)
# api_router.include_router(users.router)
# api_router.include_router(utils.router)
# api_router.include_router(items.router)

# Include only the resumes router as requested
api_router.include_router(resumes.router)

# Comment out private router as well
# if settings.ENVIRONMENT == "local":
#     api_router.include_router(private.router)
