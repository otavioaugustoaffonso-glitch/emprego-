from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import COOKIE_NAME, get_current_user, login_limiter
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import SearchProfile, User, UserPreferences
from app.schemas import LoginIn, PasswordChange, RegisterIn, UserOut, UserUpdate
from app.services.notifier import DEFAULT_RULES

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=settings.cookie_secure, samesite="lax",
                        max_age=settings.access_token_expire_minutes * 60, path="/")


@router.post("/register", response_model=dict)
def register(data: RegisterIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(403, "Cadastro desativado.")
    login_limiter.hit("register:" + (request.client.host if request.client else "?"))
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "E-mail já cadastrado.")
    first = db.scalar(select(User.id).limit(1)) is None
    user = User(email=email, name=data.name.strip(), password_hash=hash_password(data.password), consent_at=datetime.now(timezone.utc),
                is_admin=first)
    db.add(user)
    db.flush()
    db.add(UserPreferences(user_id=user.id, match_weights={}, notification_rules=dict(DEFAULT_RULES), favorite_companies=[], blocked_companies=[]))
    db.add(SearchProfile(user_id=user.id, name="Busca principal", schedule_type="interval", interval_minutes=360, titles=[], keywords=[],
                         locations=[], companies=[], source_keys=[], schedule_times=[]))
    db.commit()
    token = create_access_token(user.id)
    _set_cookie(response, token)
    return {"access_token": token, "token_type": "bearer", "user": UserOut.model_validate(user).model_dump(mode="json")}


@router.post("/login", response_model=dict)
def login(data: LoginIn, response: Response, request: Request, db: Session = Depends(get_db)):
    login_limiter.hit(f"login:{request.client.host if request.client else '?'}:{data.email.lower()}")
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "E-mail ou senha inválidos.")
    token = create_access_token(user.id)
    _set_cookie(response, token)
    return {"access_token": token, "token_type": "bearer", "user": UserOut.model_validate(user).model_dump(mode="json")}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.put("/me", response_model=UserOut)
def update_me(data: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.name:
        user.name = data.name.strip()
    if data.timezone:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(data.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "Fuso horário inválido")
        user.timezone = data.timezone
    db.commit()
    return user


@router.post("/change-password")
def change_password(data: PasswordChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Senha atual incorreta.")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"ok": True}
