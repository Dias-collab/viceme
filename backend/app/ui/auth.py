from __future__ import annotations

import streamlit as st

from app.auth import authenticate_user, register_user
from app.db.session import SessionLocal, init_db
from app.ui.theme import app_language
from app.ui.session_store import create_session, delete_session, get_session

_COOKIE_NAME = "viceme_session"
_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 days in seconds


def _cookie_manager():
    import extra_streamlit_components as stx
    return stx.CookieManager(key="viceme_cookie_mgr")


def current_user_id() -> str | None:
    value = st.session_state.get("user_id")
    return str(value) if value else None


def _restore_from_cookie() -> bool:
    """Try to restore session from browser cookie. Returns True if restored."""
    if current_user_id():
        return True
    try:
        cm = _cookie_manager()
        token = cm.get(_COOKIE_NAME)
        if not token:
            return False
        session = get_session(str(token))
        if not session:
            return False
        st.session_state["user_id"] = session["user_id"]
        st.session_state["user_email"] = session["email"]
        st.session_state["session_token"] = str(token)
        return True
    except Exception:
        return False


def _text() -> dict[str, str]:
    lang = app_language()
    return {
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
            "welcome": "Добро пожаловать! Войдите или создайте аккаунт.",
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
            "welcome": "Welcome! Sign in or create an account to continue.",
        },
    }[lang]


@st.dialog("ViceMe")
def _auth_dialog() -> None:
    text = _text()
    st.markdown(f"**{text['welcome']}**")
    st.write("")

    tab_login, tab_register = st.tabs([text["login"], text["register"]])

    with tab_login:
        email = st.text_input(text["email"], key="dlg_login_email")
        password = st.text_input(text["password"], type="password", key="dlg_login_password")
        if st.button(text["login"], use_container_width=True, type="primary"):
            db = SessionLocal()
            try:
                user = authenticate_user(db, email, password)
            finally:
                db.close()
            if user:
                _login_user(str(user.id), user.email)
                st.success(text["logged"])
                st.rerun()
            else:
                st.error(text["invalid"])

    with tab_register:
        email = st.text_input(text["email"], key="dlg_reg_email")
        password = st.text_input(text["password"], type="password", key="dlg_reg_password")
        if st.button(text["register"], use_container_width=True, type="primary"):
            db = SessionLocal()
            try:
                user = register_user(db, email, password)
            except ValueError as exc:
                st.error(str(exc))
                return
            finally:
                db.close()
            _login_user(str(user.id), user.email)
            st.success(text["registered"])
            st.rerun()


def _login_user(user_id: str, email: str) -> None:
    """Save session to state + cookie."""
    token = create_session(user_id, email)
    st.session_state["user_id"] = user_id
    st.session_state["user_email"] = email
    st.session_state["session_token"] = token
    try:
        cm = _cookie_manager()
        cm.set(_COOKIE_NAME, token, max_age=_COOKIE_MAX_AGE)
    except Exception:
        pass


def _logout_user() -> None:
    token = st.session_state.pop("session_token", None)
    st.session_state.pop("user_id", None)
    st.session_state.pop("user_email", None)
    if token:
        delete_session(token)
    try:
        cm = _cookie_manager()
        cm.delete(_COOKIE_NAME)
    except Exception:
        pass


def _sidebar_logout() -> None:
    text = _text()
    with st.sidebar:
        with st.expander(text["account"], expanded=False):
            st.caption(f"{text['signed']} {st.session_state.get('user_email', '')}")
            if st.button(text["logout"], use_container_width=True):
                _logout_user()
                st.rerun()


def require_auth() -> str | None:
    """
    1. Try to restore session from browser cookie (survives page refresh).
    2. If not logged in → show auth dialog modal + st.stop().
    3. If logged in → show logout button in sidebar.
    """
    init_db()
    _restore_from_cookie()

    if current_user_id():
        _sidebar_logout()
        return current_user_id()

    _auth_dialog()
    st.stop()
