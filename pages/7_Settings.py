import json

import streamlit as st

import ai_service
import database as db
import utils

utils.setup_page("Settings", "⚙️")
utils.page_header("Settings", "API configuration, data export and reset.")

st.subheader("Gemini API")
if ai_service.is_configured():
    st.success(f"API key found in `.env`. Model: `{ai_service.get_model()}`")
else:
    st.warning("No API key found. Copy `.env.example` to `.env`, set `GEMINI_API_KEY`, then restart the app.")
st.caption("The key is read from the `.env` file only and is never stored in the database or shown here.")

st.subheader("Database")
path = db.db_path()
size = path.stat().st_size / 1024 if path.exists() else 0
st.markdown(f"Location: `{path}` · Size: {size:.1f} KB")
try:
    st.download_button("⬇️ Export all data (JSON)", json.dumps(db.export_all(), indent=2), "learning_coach_export.json", "application/json")
except db.DatabaseError as exc:
    st.error(str(exc))

st.subheader("Danger zone")
sure = st.checkbox("I understand this permanently deletes all plans, quizzes and scores")
if st.button("🗑️ Reset all data", disabled=not sure):
    try:
        db.reset_database()
    except db.DatabaseError as exc:
        st.error(str(exc))
    else:
        for k in ("quiz_id", "last_attempt_id", "quiz_topic_id"):
            st.session_state.pop(k, None)
        st.success("All data deleted.")
