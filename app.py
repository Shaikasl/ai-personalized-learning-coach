"""Home page - run with:  streamlit run app.py"""
import streamlit as st

import ai_service
import database as db
import utils

utils.setup_page("Home", "🎓")

st.markdown("""
<div class='hero'>
  <h1>AI Personalized Learning Coach</h1>
  <p>Tell the coach your goal, level and schedule. Get a day-by-day study plan, practice quizzes with instant feedback,
  and a dashboard that shows what to revise next.</p>
</div>""", unsafe_allow_html=True)

c1, c2, _ = st.columns([1, 1, 3])
if c1.button("🚀 Get Started"):
    st.switch_page("pages/1_Student_Setup.py")
if c2.button("📊 My Progress"):
    st.switch_page("pages/5_Progress_Dashboard.py")

st.write("")
features = [("🧭", "Personalised plan", "A day-wise plan that fits your level, duration and daily study time."),
            ("📝", "Topic quizzes", "Five multiple-choice questions per topic, scored by Python from the answer key."),
            ("🎯", "Weak-topic detection", "Low scores flag topics for revision and suggest more practice."),
            ("📈", "Progress dashboard", "Everything is saved in SQLite so you can continue after a restart.")]
for col, (icon, title, text) in zip(st.columns(4), features):
    col.markdown(f"<div class='card'><div style='font-size:1.8rem'>{icon}</div><h3>{title}</h3><p>{text}</p></div>",
                 unsafe_allow_html=True)

try:
    plan = db.get_active_plan()
except db.DatabaseError as exc:
    plan = None
    st.error(str(exc))
if plan:
    st.markdown(f"<div class='card accent'><div class='label'>Continue learning</div><h3>{utils.esc(plan['title'])}</h3>"
                f"<p>{utils.esc(plan['subject'])} · {plan['duration_days']} days · {plan['daily_minutes']} min/day</p></div>",
                unsafe_allow_html=True)
if not ai_service.is_configured():
    st.warning("Gemini API key not found. Copy `.env.example` to `.env`, add your key, and restart the app.")
