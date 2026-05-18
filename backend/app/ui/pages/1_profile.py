import streamlit as st

from app.ui.components.profile_form import render_profile_form
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, page_header

st.set_page_config(page_title="ViceMe Profile", page_icon="VM", layout="wide")
apply_theme()
require_auth()
if app_language() == "RU":
    page_header(
        "Planning baseline",
        "Профиль",
        "Профиль превращается в правила для агентов: как ставить фокус, где снижать нагрузку, когда добавлять восстановление и что делать, если план сорвался.",
    )
else:
    page_header(
        "Personal baseline",
        "Profile",
        "Set the baseline context that changes planning behavior: energy rhythm, workload, work style, and constraints.",
    )
render_profile_form()
