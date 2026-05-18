from __future__ import annotations

import streamlit as st

from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, metric_card, page_header
from app.voice.service import transcribe


st.set_page_config(page_title="ViceMe Voice", page_icon="VM", layout="wide")
apply_theme()
require_auth()
if app_language() == "RU":
    page_header("Быстрый ввод", "Голосовая цель", "Пользователь говорит цель своими словами, а ViceMe превращает текст в цель для планирования.")
else:
    page_header("Low-friction capture", "Voice Goal Capture", "Let the user speak a messy goal, transcribe it, and send the cleaned text directly into Goal Planning.")

upload_col, result_col = st.columns([1, 1.15])

with upload_col:
    st.subheader("Upload a voice note")
    uploaded_file = st.file_uploader("Upload voice note", type=["wav", "mp3", "m4a"])
    provider = st.selectbox("Speech-to-text provider", ["mock", "whisper"], index=0)

    if st.button("Transcribe", disabled=uploaded_file is None, use_container_width=True):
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
                st.error(f"Transcription failed: {exc}")
            else:
                st.session_state["voice_transcript"] = transcript.model_dump(mode="json")

    st.markdown(
        """
        <div class="vm-plan-step">
            <strong>Flow</strong><br>
            Upload audio -> transcribe -> review text -> use as goal -> Goal Planning reads current_goal.
        </div>
        """,
        unsafe_allow_html=True,
    )

with result_col:
    st.subheader("Transcript")
    transcript_payload = st.session_state.get("voice_transcript")
    if transcript_payload:
        transcript_text = transcript_payload["text"]
        metric_1, metric_2, metric_3 = st.columns(3)
        with metric_1:
            metric_card("Provider", transcript_payload["provider"], "Speech-to-text")
        with metric_2:
            metric_card("Confidence", f'{float(transcript_payload["confidence"]):.0%}', "Transcript score")
        with metric_3:
            metric_card("Duration", f'{float(transcript_payload["duration_seconds"]):.1f}s', "Estimated audio length")

        st.text_area("Transcript text", value=transcript_text, height=150, key="voice_transcript_text")

        if st.button("Use as goal", use_container_width=True):
            st.session_state["current_goal"] = st.session_state["voice_transcript_text"]
            st.session_state["plan_generated"] = False
            st.success("Transcript saved as the current goal. Open Goal Planning to generate the plan.")

        with st.expander("Voice transcript payload"):
            st.json(transcript_payload)
    else:
        st.info("Upload a voice note and click Transcribe to create a goal transcript.")
