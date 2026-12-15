from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.recipes import service
from app.recipes.schemas import RecipeQuery, RecipeResults, RecipeStats
from app.users.models import UserRole

router = APIRouter(tags=["recipes"])
Database = Annotated[Session, Depends(get_db)]


@router.post("/recipes/suggestions")
def suggest_recipes(payload: RecipeQuery, db: Database) -> RecipeResults:
    result = service.recommend(db, payload)
    service.record_search(db, result)
    return result


@router.get("/admin/recipes/stats", dependencies=[Depends(require_role(UserRole.ADMIN))])
def recipe_statistics(db: Database) -> RecipeStats:
    return service.statistics(db)
