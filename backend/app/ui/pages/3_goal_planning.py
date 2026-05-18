import streamlit as st

from app.ui.components.plan_view import render_plan_view
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, page_header

st.set_page_config(page_title="ViceMe Planning", page_icon="VM", layout="wide")
apply_theme()
require_auth()
if app_language() == "RU":
    page_header("План с доказательствами", "Цели", "Превратите цель в план на месяц, неделю и день с источниками, контекстом и объяснениями.")
else:
    page_header("Plan with evidence", "Goal Planning", "Turn a user goal into a realistic weekly plan with sources, context, confidence, and fallback warnings visible.")
render_plan_view()
