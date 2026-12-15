"""Authentication: exchange email + password for a JWT access token."""
from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user
from app.core.security import create_access_token
from app.database import get_db
from app.models import User
from app.schemas.auth import Token, UserOut
from app.services import user_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=Token, summary="Log in (OAuth2 password flow; username = email)")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = user_service.authenticate(db, form.username, form.password)
    settings = get_settings()
    token = create_access_token(subject=str(user.id), role=user.role)
    return Token(access_token=token, expires_in_minutes=settings.access_token_expire_minutes,
                 user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut, summary="Current user profile")
def me(user: User = Depends(get_current_user)):
    return user
