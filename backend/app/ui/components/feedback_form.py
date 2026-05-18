from datetime import date

import streamlit as st

from app.db.repository import load_behavior_memories, load_latest_progress_log
from app.db.session import SessionLocal, init_db
from app.memory.service import extract_behavior_memories, save_behavior_memory, save_progress_log, upsert_memory_to_chroma
from app.schemas.memory import ProgressLog
from app.ui.auth import current_user_id
from app.ui.theme import app_language, load_json, metric_card


def _render_html(markup: str) -> None:
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def render_feedback_form() -> None:
    user_id = current_user_id()
    progress = load_json("data/mock_progress.json", [])
    latest = progress[0] if progress else {"goal_title": "No goal yet", "rating": 3, "note": "No reflection recorded."}
    latest_db_log = None
    memories = []
    if user_id:
        init_db()
        db = SessionLocal()
        try:
            latest_db_log = load_latest_progress_log(db, user_id)
            memories = load_behavior_memories(db, user_id)
        finally:
            db.close()
        if latest_db_log:
            latest = {
                "goal_title": latest_db_log.notes or "Progress log",
                "rating": latest_db_log.energy_score,
                "note": f"Completed: {latest_db_log.completed_tasks}; missed: {latest_db_log.missed_tasks}",
            }

    completed_count = 2 if not latest_db_log else max(1, len(latest_db_log.completed_tasks))
    missed_count = 2 if not latest_db_log else len(latest_db_log.missed_tasks)
    target_count = 4
    average_energy = float(latest["rating"]) if latest else 3.4
    adherence = round(completed_count / max(1, completed_count + missed_count) * 100)
    next_action = _t("Move study block earlier", "Перенести учебный блок раньше")

    stat1, stat2, stat3, stat4 = st.columns(4)
    with stat1:
        metric_card(_t("Focus sessions", "Фокус-сессии"), f"{completed_count} / {target_count}", _t("Completed this week", "Выполнено за неделю"))
    with stat2:
        metric_card(_t("Missed tasks", "Пропущено"), str(missed_count), _t("Needs adaptation", "Нужна адаптация"))
    with stat3:
        metric_card(_t("Average energy", "Средняя энергия"), f"{average_energy:.1f}/5", _t("Latest signal included", "Учитывается последний сигнал"))
    with stat4:
        metric_card(_t("Plan adherence", "Следование плану"), f"{adherence}%", _t("Completed vs missed", "Выполнено vs пропущено"))

    trend_col, insight_col = st.columns([1.05, 0.95])
    with trend_col:
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_t("Trend", "Тренд")}</div>
                <div class="vm-card-value" style="font-size:1.16rem;">{_t("Energy is stable, but missed tasks increase after low-energy evenings.", "Энергия стабильна, но пропуски растут после вечеров с низкой энергией.")}</div>
                <div class="vm-card-note">{_t("Built from Daily Check-in + completed/missed tasks + memory signals.", "Собрано из Daily Check-in, выполненных/пропущенных задач и memory signals.")}</div>
            </div>
            """
        )
    with insight_col:
        memory_text = memories[0].observation if memories else _t(
            "Low energy after work often leads to missed study tasks.",
            "Низкая энергия после работы часто ведет к пропущенным учебным задачам.",
        )
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_t("Memory insight", "Инсайт памяти")}</div>
                <div class="vm-card-value" style="font-size:1.08rem;">{memory_text}</div>
            </div>
            """
        )

    left, right = st.columns([1.18, 0.82])
    with left:
        with st.form("feedback"):
            st.subheader(_t("Quick reflection", "Короткая рефлексия"))
            rating = st.slider(_t("Energy / progress signal", "Энергия / сигнал прогресса"), 1, 5, 3)
            reflection = st.text_area(
                _t("What changed today?", "Что изменилось сегодня?"),
                placeholder=_t("What worked, what got in the way, and what should change next?", "Что получилось, что помешало и что изменить дальше?"),
                height=130,
            )
            missed = st.text_input(_t("Missed tasks", "Пропущенные задачи"), placeholder="normal study, practice questions")
            save_clicked = st.form_submit_button(_t("Save reflection", "Сохранить рефлексию"), use_container_width=True)
            insight_clicked = st.form_submit_button(_t("Generate progress insight", "Сгенерировать progress insight"), use_container_width=True)
            adapt_clicked = st.form_submit_button(_t("Adapt tomorrow plan", "Адаптировать план на завтра"), use_container_width=True)

        if insight_clicked:
            st.session_state["progress_insight"] = memory_text
        if adapt_clicked:
            st.session_state["progress_next_action"] = next_action

        if save_clicked:
            if not user_id:
                st.error(_t("Login first to save progress logs to DB.", "Войдите, чтобы сохранить progress logs."))
            else:
                missed_tasks = [item.strip() for item in missed.split(",") if item.strip()]
                log = ProgressLog(
                    user_id=user_id,
                    date=date.today(),
                    completed_tasks=["reflection submitted"],
                    missed_tasks=missed_tasks,
                    energy_score=int(rating),
                    mood="reflected",
                    stress_score=3,
                    sleep_quality=3,
                    notes=reflection,
                )
                db = SessionLocal()
                try:
                    record = save_progress_log(db, log)
                    new_memories = extract_behavior_memories(log)
                    for memory in new_memories:
                        save_behavior_memory(db, memory)
                        upsert_memory_to_chroma(memory)
                finally:
                    db.close()
                st.success(_t(f"Progress log #{record.id} saved and linked to this user.", f"Progress log #{record.id} сохранен и связан с пользователем."))

    with right:
        _render_html(
            f"""
            <div class="vm-recommendation">
                <div class="vm-card-title">{_t("Next action", "Следующее действие")}</div>
                <div class="vm-card-value" style="font-size:1.18rem;">{st.session_state.get("progress_next_action", next_action)}</div>
                <div class="vm-card-note">{_t("Reason: evening misses are increasing, so tomorrow should reduce evening load.", "Причина: вечерние пропуски растут, поэтому завтра нужно снизить вечернюю нагрузку.")}</div>
            </div>
            """
        )
        st.write("")
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_t("Latest reflection note", "Последняя заметка")}</div>
                <div class="vm-card-note">{latest["note"]}</div>
            </div>
            """
        )
        if latest_db_log:
            st.caption(f"Loaded progress log #{latest_db_log.id} from DB.")
