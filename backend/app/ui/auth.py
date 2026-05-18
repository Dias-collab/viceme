from __future__ import annotations

import streamlit as st

from app.auth import authenticate_user, register_user
from app.db.session import SessionLocal, init_db
from app.ui.theme import app_language


def current_user_id() -> str | None:
    value = st.session_state.get("user_id")
    return str(value) if value else None


def require_auth() -> str | None:
    init_db()
    lang = app_language()
    text = {
        "RU": {
            "account": "Аккаунт",
            "signed": "Вы вошли как",
            "logout": "Выйти",
            "login": "Войти",
            "register": "Регистрация",
            "email": "Email",
            "password": "Пароль",
            "logged": "Вход выполнен.",
            "invalid": "Неверный email или пароль.",
            "registered": "Аккаунт создан, вход выполнен.",
            "demo": "Demo mode: данные хранятся локально. Войдите, чтобы синхронизировать профиль и планы.",
        },
        "EN": {
            "account": "Account",
            "signed": "Signed in as",
            "logout": "Logout",
            "login": "Login",
            "register": "Register",
            "email": "Email",
            "password": "Password",
            "logged": "Logged in.",
            "invalid": "Invalid email or password.",
            "registered": "Registered and logged in.",
            "demo": "Demo mode: profile data is stored locally. Sign in to sync your profile and plans.",
        },
    }[lang]
    with st.sidebar:
        with st.expander(text["account"], expanded=False):
            if current_user_id():
                st.caption(f"{text['signed']} {st.session_state.get('user_email', '')}")
                if st.button(text["logout"], use_container_width=True):
                    st.session_state.pop("user_id", None)
                    st.session_state.pop("user_email", None)
                    st.rerun()
                return current_user_id()

            tab_login, tab_register = st.tabs([text["login"], text["register"]])
            with tab_login:
                email = st.text_input(text["email"], key="login_email")
                password = st.text_input(text["password"], type="password", key="login_password")
                if st.button(text["login"], use_container_width=True):
                    db = SessionLocal()
                    try:
                        user = authenticate_user(db, email, password)
                    finally:
                        db.close()
                    if user:
                        st.session_state["user_id"] = str(user.id)
                        st.session_state["user_email"] = user.email
                        st.success(text["logged"])
                        st.rerun()
                    else:
                        st.error(text["invalid"])

            with tab_register:
                email = st.text_input(text["email"], key="register_email")
                password = st.text_input(text["password"], type="password", key="register_password")
                if st.button(text["register"], use_container_width=True):
                    db = SessionLocal()
                    try:
                        user = register_user(db, email, password)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state["user_id"] = str(user.id)
                        st.session_state["user_email"] = user.email
                        st.success(text["registered"])
                        st.rerun()
                    finally:
                        db.close()

    st.info(text["demo"])
    return None
