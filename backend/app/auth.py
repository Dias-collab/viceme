from __future__ import annotations

import hashlib
import hmac
import os

from sqlalchemy.orm import Session

from app.db.repository import create_user, get_user_by_email


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, salt, expected = password_hash.split("$", maxsplit=2)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    actual = hash_password(password, salt).split("$", maxsplit=2)[2]
    return hmac.compare_digest(actual, expected)


def register_user(db: Session, email: str, password: str):
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters")
    return create_user(db, email=email, password_hash=hash_password(password))


def authenticate_user(db: Session, email: str, password: str):
    user = get_user_by_email(db, email)
    if not user or not verify_password(password, user.password_hash):
        return None
    return user
