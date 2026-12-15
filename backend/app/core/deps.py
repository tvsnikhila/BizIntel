"""FastAPI dependencies: current user, role checks, common query parameters."""
from collections.abc import Callable
from datetime import date

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import decode_access_token
from app.database import get_db
from app.models import User
from app.schemas.common import FilterParams, PageParams

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_prefix}/auth/login")

# Role groups used across routers
ALL_ROLES = ("admin", "analyst", "manager")
ANALYTICS_ROLES = ("admin", "analyst")
ADMIN_ONLY = ("admin",)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError as exc:
        raise credentials_error from exc
    user = db.get(User, int(payload.get("sub", 0) or 0))
    if user is None or not user.is_active:
        raise credentials_error
    return user


def require_roles(*roles: str) -> Callable[..., User]:
    """Dependency factory: allow only users whose role is in `roles`."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not allowed to access this resource",
            )
        return user

    return checker


def get_filters(
    start_date: date | None = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    region: list[str] = Query(default=[], description="Region code(s), e.g. NORTH"),
    business_unit: list[str] = Query(default=[], description="Business unit code(s), e.g. ELEC"),
    category: list[str] = Query(default=[], description="Product category name(s)"),
    channel: list[str] = Query(default=[], description="Sales channel code(s), e.g. ONLINE"),
) -> FilterParams:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    return FilterParams(
        start_date=start_date, end_date=end_date,
        regions=[r.upper() for r in region], business_units=[b.upper() for b in business_unit],
        categories=category, channels=[c.upper() for c in channel],
    )


def get_page(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
) -> PageParams:
    return PageParams(page=page, page_size=page_size)
