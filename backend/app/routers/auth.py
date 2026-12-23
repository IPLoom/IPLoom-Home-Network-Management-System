from collections import defaultdict
import time
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from app.core.auth import verify_password, get_password_hash, create_access_token, get_current_user
from app.core.db import get_connection, commit
from app.models.auth import User, UserCreate, Token, SetupStatus
import uuid
import asyncio

router = APIRouter()

# ponytail: in-memory sliding-window login rate limiter; single-worker process only, upgrade to Redis for multi-worker
_LOGIN_WINDOW_SECONDS = 60
_LOGIN_MAX_ATTEMPTS = 10
_LOGIN_IP_MAX_ATTEMPTS = 30
_login_attempts: dict[str, list[float]] = defaultdict(list)


def _prune_expired_attempts(now: float) -> None:
    if len(_login_attempts) > 256:
        cutoff = now - _LOGIN_WINDOW_SECONDS
        stale = [k for k, v in _login_attempts.items() if not v or v[-1] <= cutoff]
        for k in stale:
            _login_attempts.pop(k, None)


def _check_login_rate_limit(key: str, ip_key: str | None = None) -> None:
    now = time.monotonic()
    cutoff = now - _LOGIN_WINDOW_SECONDS
    _prune_expired_attempts(now)

    recent = [ts for ts in _login_attempts[key] if ts > cutoff]
    if recent:
        _login_attempts[key] = recent
    else:
        _login_attempts.pop(key, None)
    if len(recent) >= _LOGIN_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
        )

    if ip_key:
        ip_recent = [ts for ts in _login_attempts[ip_key] if ts > cutoff]
        if ip_recent:
            _login_attempts[ip_key] = ip_recent
        else:
            _login_attempts.pop(ip_key, None)
        if len(ip_recent) >= _LOGIN_IP_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts from this IP. Try again later.",
            )


def _record_failed_login(key: str, ip_key: str | None = None) -> None:
    now = time.monotonic()
    _login_attempts[key].append(now)
    if ip_key:
        _login_attempts[ip_key].append(now)


@router.post("/login", response_model=Token)
async def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends()):
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{form_data.username}"
    ip_rate_key = f"ip:{client_ip}"
    _check_login_rate_limit(rate_key, ip_rate_key)

    def query():
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT username, hashed_password, is_active FROM users WHERE username = ?",
                [form_data.username],
            ).fetchone()
            if not row:
                return None
            return {"username": row[0], "hashed_password": row[1], "is_active": bool(row[2])}
        finally:
            conn.close()
            
    user = await asyncio.to_thread(query)
    pw_ok = await asyncio.to_thread(verify_password, form_data.password, user["hashed_password"]) if user else False
    if not user or not pw_ok:
        _record_failed_login(rate_key, ip_rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )

    _login_attempts.pop(rate_key, None)
    access_token = create_access_token(data={"sub": user["username"]})
    return {"access_token": access_token, "token_type": "bearer"}

@router.post("/register", response_model=User)
async def register(user_in: UserCreate):
    # Check if any user exists
    def count_users():
        conn = get_connection()
        try:
            return conn.execute("SELECT count(*) FROM users").fetchone()[0]
        finally:
            conn.close()
            
    count = await asyncio.to_thread(count_users)
    
    # If users exist, we might want to restrict registration to only authenticated admins,
    # but for the "first-time setup" flow, we allow the first one.
    if count > 0:
        # For now, if users exist, registration is closed unless we add admin logic later.
        raise HTTPException(status_code=400, detail="Registration is disabled. An admin account already exists.")

    hashed_pw = await asyncio.to_thread(get_password_hash, user_in.password)
    user_id = str(uuid.uuid4())
    
    def create_user():
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO users (id, username, hashed_password, full_name, region) VALUES (?, ?, ?, ?, ?)",
                [user_id, user_in.username, hashed_pw, user_in.full_name, user_in.region]
            )
            commit(conn)
            return {
                "id": user_id,
                "username": user_in.username,
                "full_name": user_in.full_name,
                "region": user_in.region,
                "is_active": True
            }
        finally:
            conn.close()
            
    return await asyncio.to_thread(create_user)

@router.get("/me", response_model=User)
async def read_users_me(current_user: dict = Depends(get_current_user)):
    return current_user

@router.get("/setup-status", response_model=SetupStatus)
async def get_setup_status():
    def check():
        conn = get_connection()
        try:
            user_count = conn.execute("SELECT count(*) FROM users").fetchone()[0]
            # Check config for onboarding_completed
            onboarding_row = conn.execute("SELECT value FROM config WHERE key = 'onboarding_completed'").fetchone()
            setup_completed = onboarding_row[0] == "true" if onboarding_row else False
            
            return {
                "user_exists": user_count > 0,
                "setup_completed": setup_completed,
                "needs_setup": user_count == 0 or not setup_completed
            }
        finally:
            conn.close()
            
    return await asyncio.to_thread(check)

@router.post("/onboarding-complete")
async def complete_onboarding(current_user: dict = Depends(get_current_user)):
    def update():
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('onboarding_completed', 'true', now())"
            )
            commit(conn)
        finally:
            conn.close()
            
    await asyncio.to_thread(update)
    return {"status": "success"}
