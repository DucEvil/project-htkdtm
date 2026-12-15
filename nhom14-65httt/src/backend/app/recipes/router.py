from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.images import FORMATS, read_image
from app.recipes import assistant, gemini, service
from app.recipes.schemas import (
    AnalysisResult,
    AssistantStatus,
    RecipeDescription,
    RecipeQuery,
    RecipeResults,
    RecipeStats,
)
from app.users.models import User, UserRole

router = APIRouter(tags=["recipes"])
Database = Annotated[Session, Depends(get_db)]
Account = Annotated[User, Depends(get_current_user)]


@router.get("/recipes/assistant")
def assistant_status(user: Account, db: Database, response: Response) -> AssistantStatus:
    response.headers["Cache-Control"] = "no-store"
    return assistant.status(db, user.id)


@router.post("/recipes/analyze-text")
def analyze_text(
    payload: RecipeDescription, user: Account, db: Database, response: Response
) -> AnalysisResult:
    response.headers["Cache-Control"] = "no-store"
    return assistant.analyze(db, user.id, payload.text)


@router.post(
    "/recipes/analyze-image",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}} for mime in FORMATS
            },
        }
    },
)
def analyze_image(
    user: Account,
    db: Database,
    response: Response,
    photo: Annotated[tuple[bytes, str], Depends(read_image)],
) -> AnalysisResult:
    response.headers["Cache-Control"] = "no-store"
    return assistant.analyze(db, user.id, gemini.prepare_photo(*photo))


@router.post("/recipes/suggestions")
def suggest_recipes(payload: RecipeQuery, db: Database) -> RecipeResults:
    result = service.recommend(db, payload)
    service.record_search(db, result)
    return result


@router.get("/admin/recipes/stats", dependencies=[Depends(require_role(UserRole.ADMIN))])
def recipe_statistics(db: Database) -> RecipeStats:
    return service.statistics(db)
