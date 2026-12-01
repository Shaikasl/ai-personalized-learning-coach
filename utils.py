"""Shared UI helpers: theme/CSS, page setup, validation, small formatters."""
from __future__ import annotations

import html
from datetime import datetime

import streamlit as st

import ai_service
import database as db

LEVELS = ["Beginner", "Intermediate", "Advanced"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stApp { font-family: 'Inter', 'Segoe UI', sans-serif; }
.stApp { background: radial-gradient(1200px 600px at 10% -10%, #1d2a6b55, transparent),
                     radial-gradient(900px 500px at 100% 0%, #6d3bd255, transparent), #0b1020; }
[data-testid="stSidebar"] { background: #0e1430; border-right: 1px solid #ffffff12; }
[data-testid="stHeader"] { background: transparent; }
h1, h2, h3 { letter-spacing: -0.02em; }
.hero { padding: 3rem 2.2rem; border-radius: 24px; border: 1px solid #ffffff1a;
        background: linear-gradient(135deg, #5b3df5cc 0%, #2563ebcc 55%, #06b6d4cc 100%); margin-bottom: 1.5rem; }
.hero h1 { font-size: 2.8rem; font-weight: 800; margin: 0 0 .6rem; color: #fff; }
.hero p { font-size: 1.1rem; color: #eaf0ff; max-width: 680px; margin: 0; }
.page-title { font-size: 2rem; font-weight: 800; margin-bottom: .1rem;
              background: linear-gradient(90deg, #a78bfa, #60a5fa, #22d3ee); -webkit-background-clip: text;
              -webkit-text-fill-color: transparent; }
.page-sub { color: #9aa6d1; margin-bottom: 1.2rem; }
.card { background: linear-gradient(160deg, #151d42, #101733); border: 1px solid #ffffff14; border-radius: 18px;
        padding: 1.1rem 1.3rem; margin-bottom: .8rem; box-shadow: 0 8px 30px #00000040; }
.card.accent { border-color: #22d3ee66; background: linear-gradient(160deg, #14274a, #101733); }
.card h3 { margin: .2rem 0 .3rem; font-size: 1.15rem; }
.card p { margin: 0; color: #b9c3e6; }
.label { color: #8fa0d6; font-size: .78rem; text-transform: uppercase; letter-spacing: .08em; font-weight: 600; }
.value { font-size: 2rem; font-weight: 800; background: linear-gradient(90deg, #c4b5fd, #67e8f9);
         -webkit-background-clip: text; -webkit-text-fill-color: transparent; line-height: 1.2; }
.sub { color: #8190c0; font-size: .8rem; }
.badge { display: inline-block; padding: .15rem .6rem; border-radius: 999px; font-size: .75rem; font-weight: 700; }
.badge.ok { background: #10b98133; color: #6ee7b7; } .badge.bad { background: #ef444433; color: #fca5a5; }
.badge.pending { background: #6366f133; color: #c7d2fe; }
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
  background: linear-gradient(90deg, #7c5cff, #2563eb); color: #fff; border: 0; border-radius: 12px;
  padding: .55rem 1.2rem; font-weight: 600; transition: transform .15s, box-shadow .15s; }
.stButton > button:hover, .stFormSubmitButton > button:hover { transform: translateY(-1px); box-shadow: 0 6px 20px #7c5cff66; color: #fff; }
.stTextInput input, .stTextArea textarea, .stNumberInput input { border-radius: 10px !important; }
[data-testid="stExpander"] { border: 1px solid #ffffff14; border-radius: 14px; background: #121a3a; }
</style>
"""


def esc(text) -> str:
    return html.escape(str(text))


def setup_page(title: str, icon: str = "🎓") -> None:
    st.set_page_config(page_title=f"{title} | AI Learning Coach", page_icon=icon, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    try:
        db.init_db()
    except db.DatabaseError as exc:
        st.error(f"Could not open the database. {exc}")
        st.stop()
    with st.sidebar:
        st.markdown("### 🎓 AI Learning Coach")
        st.caption("Gemini API: " + ("connected ✅" if ai_service.is_configured() else "key missing ⚠️ (see Settings)"))


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f"<div class='page-title'>{esc(title)}</div><div class='page-sub'>{esc(subtitle)}</div>",
                unsafe_allow_html=True)


def card(label: str, value, sub: str = "") -> str:
    return (f"<div class='card'><div class='label'>{esc(label)}</div><div class='value'>{esc(value)}</div>"
            f"<div class='sub'>{esc(sub)}</div></div>")


def require_plan() -> dict:
    """Return the active plan or guide the learner to create one."""
    try:
        plan = db.get_active_plan()
    except db.DatabaseError as exc:
        st.error(str(exc))
        st.stop()
    if not plan:
        st.info("You don't have a study plan yet. Create one first.")
        st.page_link("pages/1_Student_Setup.py", label="Go to Student Setup", icon="🧑‍🎓")
        st.stop()
    return plan


def validate_profile(name: str, subject: str, goal: str, level: str, duration: int, minutes: int) -> list[str]:
    errors = []
    if not name.strip():
        errors.append("Please enter your name.")
    if not subject.strip():
        errors.append("Please enter the subject you want to learn.")
    if not goal.strip():
        errors.append("Please describe your learning goal.")
    if level not in LEVELS:
        errors.append("Please choose your current knowledge level.")
    if not isinstance(duration, int) or not 1 <= duration <= 30:
        errors.append("Target duration must be between 1 and 30 days.")
    if not isinstance(minutes, int) or not 10 <= minutes <= 480:
        errors.append("Daily study time must be between 10 and 480 minutes.")
    return errors


def fmt_date(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y, %H:%M")
    except (TypeError, ValueError):
        return "-"


STATUS_BADGE = {"completed": ("ok", "Completed"), "needs_revision": ("bad", "Needs revision"), "pending": ("pending", "Pending")}


def badge(status: str) -> str:
    cls, label = STATUS_BADGE.get(status, ("pending", status))
    return f"<span class='badge {cls}'>{label}</span>"
