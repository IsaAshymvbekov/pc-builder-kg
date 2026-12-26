import uuid

from fastapi import Cookie, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Forbidden, Unauthorized
from app.core.security import read_access_token
from app.db.session import get_db
from app.models import User

COOKIE = "pcb_session"


def current_user(request: Request, db: Session = Depends(get_db),
                 session: str | None = Cookie(None, alias=COOKIE)) -> User:
    user_id = read_access_token(session) if session else None
    user = db.get(User, uuid.UUID(user_id)) if user_id else None
    if not user:
        raise Unauthorized("Войдите в аккаунт")
    # SameSite=Strict already blocks cross-site posts; the Origin check covers sibling subdomains.
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and origin not in get_settings().cors_origins:
        raise Forbidden("Запрос с постороннего сайта отклонён")
    return user


def require_role(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise Forbidden("Недостаточно прав")
        return user

    return dependency


editor = require_role("admin", "editor")
admin = require_role("admin")
