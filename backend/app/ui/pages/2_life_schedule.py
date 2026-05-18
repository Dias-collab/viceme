import streamlit as st

from app.ui.components.schedule_view import render_schedule_view
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, page_header

st.set_page_config(page_title="ViceMe Schedule", page_icon="VM", layout="wide")
apply_theme()
require_auth()
if app_language() == "RU":
    page_header("Модель дня", "Расписание", "Сначала фиксированные блоки, затем свободные окна, capacity и риск перегруза.")
else:
    page_header("Real day model", "Life Schedule", "Map the fixed parts of the day first, then reveal free windows, capacity, and overload risk.")
render_schedule_view()
