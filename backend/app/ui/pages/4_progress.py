import streamlit as st

from app.ui.components.feedback_form import render_feedback_form
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, page_header

st.set_page_config(page_title="ViceMe Progress", page_icon="VM", layout="wide")
apply_theme()
require_auth()
if app_language() == "RU":
    page_header("Сигнал прогресса", "Прогресс", "Короткая рефлексия, которая сохраняет прогресс и превращает его в личную память.")
else:
    page_header("Progress signal", "Progress", "A lightweight reflection page for saving progress signals and turning them into personal memory.")
render_feedback_form()
