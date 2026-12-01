"""Short-lived JWTs and revocable rotating refresh sessions."""
import hashlib
import os
import secrets
from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .store import RefreshSession, now

SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)
ACCESS_SECONDS = 600
REFRESH_SECONDS = 30 * 24 * 3600
DEMO_SECONDS = 24 * 3600
hasher = PasswordHasher(time_cost=2, memory_cost=32768, parallelism=1)
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
origin = os.getenv("WEB_ORIGIN", "http://localhost:3000").rstrip("/")
cookie_secure = os.getenv("COOKIE_SECURE", "0") == "1"


def password_matches(encoded: str | None, password: str) -> bool:
    try:
        valid = hasher.verify(encoded or dummy_hash, password)
        return bool(encoded and valid)
    except VerificationError:
        return False


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_session(db, user, response):
    refresh = secrets.token_urlsafe(48)
    ttl = DEMO_SECONDS if user.demo else REFRESH_SECONDS
    db.add(RefreshSession(token_hash=digest(refresh), user_id=user.id, expires_at=now() + ttl))
    access = jwt.encode(
        {"sub": user.id, "aud": "documind-api", "iss": "documind", "iat": now(), "exp": now() + ACCESS_SECONDS},
        SECRET,
        algorithm="HS256",
    )
    response.set_cookie("dm_refresh", refresh, max_age=ttl, httponly=True, secure=cookie_secure,
                        samesite="lax", path="/api/auth")
    return {"access_token": access, "user": {"id": user.id, "email": None if user.demo else user.email,
                                             "demo": user.demo}}


def subject(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]) -> str:
    if credentials is not None:
        try:
            return jwt.decode(credentials.credentials, SECRET, algorithms=["HS256"], audience="documind-api",
                              issuer="documind", options={"require": ["sub", "exp"]})["sub"]
        except jwt.InvalidTokenError:
            pass
    raise HTTPException(401, "Your session expired. Sign in again.", headers={"WWW-Authenticate": "Bearer"})


def check_origin(request: Request) -> None:
    supplied = request.headers.get("origin")
    if supplied and supplied.rstrip("/") != origin:
        raise HTTPException(403, "This request did not originate from the workspace.")


class RateLimiter:
    def __init__(self):
        self.visits = OrderedDict()
        self.lock = Lock()

    def check(self, key: tuple[str, str], limit: int, period: int) -> None:
        current = monotonic()
        with self.lock:
            bucket = self.visits.setdefault(key, deque())
            self.visits.move_to_end(key)
            while bucket and bucket[0] <= current - period:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(429, "Too many requests. Try again shortly.")
            bucket.append(current)
            if len(self.visits) > 4096:
                self.visits.popitem(last=False)


rates = RateLimiter()
