"""Hồ sơ cá nhân của người đang đăng nhập."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserOut
from app.database import get_db
from app.users import service
from app.users.models import User
from app.users.schemas import ProfileUpdate

router = APIRouter(prefix="/users", tags=["users"])
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("/me", response_model=UserOut)
def profile(user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(
    payload: ProfileUpdate,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    return service.update_profile(db, user.id, payload)
