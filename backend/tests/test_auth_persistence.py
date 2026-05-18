from app.auth import authenticate_user, hash_password, register_user, verify_password
from app.db.repository import get_user_by_email
from app.db.session import SessionLocal, init_db


def test_password_hash_verification():
    password_hash = hash_password("secret123")

    assert verify_password("secret123", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_register_and_authenticate_user():
    init_db()
    db = SessionLocal()
    email = "alpha-user@example.com"
    try:
        existing = get_user_by_email(db, email)
        if existing is None:
            user = register_user(db, email, "secret123")
        else:
            user = existing

        authenticated = authenticate_user(db, email, "secret123")

        assert user.email == email
        assert authenticated is not None
        assert authenticated.email == email
    finally:
        db.close()
