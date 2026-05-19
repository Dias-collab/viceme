from __future__ import annotations

import streamlit as st

from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, metric_card, page_header
from app.voice.service import transcribe


st.set_page_config(page_title="ViceMe Voice", page_icon="VM", layout="wide")
apply_theme()
require_auth()


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


if app_language() == "RU":
    page_header("Быстрый ввод", "Голосовая цель", "Скажите цель своими словами — ViceMe превратит текст в цель для планирования.")
else:
    page_header("Low-friction capture", "Voice Goal Capture", "Speak a goal in your own words — ViceMe transcribes it and sends it directly into Goal Planning.")

upload_col, result_col = st.columns([1, 1.15])

with upload_col:
    st.subheader(_t("Upload a voice note", "Загрузить голосовую заметку"))
    uploaded_file = st.file_uploader(_t("Upload voice note", "Голосовая заметка"), type=["wav", "mp3", "m4a"])
    provider = st.selectbox(_t("Speech-to-text provider", "Провайдер распознавания речи"), ["mock", "whisper"], index=0)

    if st.button(_t("Transcribe", "Транскрибировать"), disabled=uploaded_file is None, use_container_width=True):
        if uploaded_file is not None:
            try:
                transcript = transcribe(
                    audio_bytes=uploaded_file.getvalue(),
                    filename=uploaded_file.name,
                    provider=provider,
                )
            except NotImplementedError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(_t(f"Transcription failed: {exc}", f"Ошибка транскрибации: {exc}"))
            else:
                st.session_state["voice_transcript"] = transcript.model_dump(mode="json")

    st.markdown(
        f"""
        <div class="vm-plan-step">
            <strong>{_t("How it works", "Как это работает")}</strong><br>
            <span class="vm-card-note">
                {_t(
                    "Upload audio → transcribe → review text → use as goal → Goal Planning reads it automatically.",
                    "Загрузите аудио → транскрибация → проверка текста → использовать как цель → Goal Planning подхватит автоматически."
                )}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

with result_col:
    st.subheader(_t("Transcript", "Транскрипт"))
    transcript_payload = st.session_state.get("voice_transcript")
    if transcript_payload:
        transcript_text = transcript_payload["text"]
        metric_1, metric_2, metric_3 = st.columns(3)
        with metric_1:
            metric_card(_t("Provider", "Провайдер"), transcript_payload["provider"], _t("Speech-to-text", "Распознавание речи"))
        with metric_2:
            metric_card(_t("Confidence", "Уверенность"), f'{float(transcript_payload["confidence"]):.0%}', _t("Transcript score", "Оценка транскрипта"))
        with metric_3:
            metric_card(_t("Duration", "Длительность"), f'{float(transcript_payload["duration_seconds"]):.1f}s', _t("Estimated audio length", "Примерная длина аудио"))

        st.text_area(_t("Transcript text", "Текст транскрипта"), value=transcript_text, height=150, key="voice_transcript_text")

        if st.button(_t("Use as goal", "Использовать как цель"), use_container_width=True):
            st.session_state["current_goal"] = st.session_state["voice_transcript_text"]
            st.session_state["plan_generated"] = False
            st.success(_t(
                "Transcript saved as the current goal. Open Goal Planning to generate the plan.",
                "Транскрипт сохранён как текущая цель. Откройте Goal Planning, чтобы сгенерировать план."
            ))
            st.page_link("pages/3_goal_planning.py", label=_t("→ Open Goal Planning", "→ Перейти к Goal Planning"))

        with st.expander(_t("Voice transcript payload", "Voice transcript payload")):
            st.json(transcript_payload)
    else:
        st.info(_t(
            "Upload a voice note and click Transcribe to create a goal transcript.",
            "Загрузите голосовую заметку и нажмите «Транскрибировать», чтобы создать транскрипт цели."
        ))
