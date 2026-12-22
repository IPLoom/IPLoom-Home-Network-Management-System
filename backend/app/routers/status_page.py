"""Minimal uptime status page API (public opt-in via status_page_public, hides internal targets)."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from jose import JWTError, jwt

from pydantic import BaseModel

from app.core.auth import get_current_user
from app.core.config import get_settings
from app.services.status_page import (
    build_status_page_payload,
    is_status_page_public,
    set_status_page_public,
)

router = APIRouter()


class StatusPageConfigPayload(BaseModel):
    public: bool


def _is_valid_bearer(authorization: Optional[str]) -> bool:
    if not authorization or not authorization.lower().startswith("bearer "):
        return False
    token = authorization[7:].strip()
    if not token:
        return False
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return bool(payload.get("sub"))
    except JWTError:
        return False


@router.get("")
def read_status_page(authorization: Optional[str] = Header(default=None)):
    authed = _is_valid_bearer(authorization)
    if not authed and not is_status_page_public():
        raise HTTPException(status_code=401, detail="Status page is private. Sign in or enable public access in Settings.")
    return build_status_page_payload(days=30, include_targets=authed)


@router.get("/config")
def read_status_page_config(_user: dict = Depends(get_current_user)):
    return {"public": is_status_page_public()}


@router.put("/config")
def update_status_page_config(body: StatusPageConfigPayload, _user: dict = Depends(get_current_user)):
    return {"public": set_status_page_public(body.public)}
