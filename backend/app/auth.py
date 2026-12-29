import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from .db import User, get_db

# Without JWT_SECRET a random one is used, so sessions end when the server restarts.
SECRET = os.environ.get("JWT_SECRET") or secrets.token_hex(32)
SESSION = timedelta(hours=12)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    return f"{salt.hex()}:{hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()}"


def check_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, bytes.fromhex(stored.split(":")[0])), stored)


def make_token(user_id: int) -> str:
    return jwt.encode({"sub": str(user_id), "exp": datetime.now(UTC) + SESSION}, SECRET, "HS256")


def current_user(db: Annotated[Session, Depends(get_db)], session: Annotated[str | None, Cookie()] = None) -> User:
    try:
        user = db.get(User, int(jwt.decode(session or "", SECRET, ["HS256"])["sub"]))
    except jwt.InvalidTokenError:
        user = None
    if user is None:
        raise HTTPException(401, "Please log in")
    return user
