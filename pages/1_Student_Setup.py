import streamlit as st

import ai_service
import database as db
import learning_plan
import utils

utils.setup_page("Student Setup", "🧑‍🎓")
utils.page_header("Student Setup", "Tell the coach about your goal and schedule - it builds the plan around you.")

with st.form("setup_form"):
    c1, c2 = st.columns(2)
    name = c1.text_input("Your name", placeholder="e.g. Sadika")
    subject = c2.text_input("Subject", placeholder="e.g. Python")
    goal = st.text_area("Learning goal", placeholder="e.g. Learn Python fundamentals well enough to build small programs", height=90)
    c3, c4, c5 = st.columns(3)
    level = c3.selectbox("Current knowledge level", utils.LEVELS)
    duration = c4.number_input("Target duration (days)", min_value=1, max_value=30, value=7, step=1)
    minutes = c5.number_input("Daily study time (minutes)", min_value=10, max_value=480, value=45, step=5)
    notes = st.text_input("Anything else the coach should know? (optional)", placeholder="e.g. I find loops confusing")
    submitted = st.form_submit_button("✨ Generate my study plan")

if submitted:
    errors = utils.validate_profile(name, subject, goal, level, int(duration), int(minutes))
    for e in errors:
        st.error(e)
    if not errors:
        profile = {"name": name.strip(), "subject": subject.strip(), "goal": goal.strip(), "level": level,
                   "duration_days": int(duration), "daily_minutes": int(minutes)}
        try:
            with st.spinner("Your coach is designing a plan... this can take up to a minute."):
                plan = learning_plan.generate_plan(profile, notes)
                db.save_plan_bundle(profile, plan)
        except ai_service.AIServiceError as exc:
            st.error(str(exc))
            st.caption("Nothing was lost - press the button again to retry.")
        except db.DatabaseError as exc:
            st.error(f"The plan was created but could not be saved. {exc}")
        else:
            st.success("Your personalised study plan is ready!")
            st.page_link("pages/2_AI_Study_Plan.py", label="View my study plan", icon="🗓️")
