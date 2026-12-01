import streamlit as st

import ai_service
import database as db
import learning_plan
import utils

utils.setup_page("AI Study Plan", "🗓️")
plan = utils.require_plan()
utils.page_header(plan["title"], f"{plan['subject']} · {plan['level']} · {plan['duration_days']} days · {plan['daily_minutes']} min/day")
if plan.get("summary"):
    st.markdown(f"<div class='card'><p>{utils.esc(plan['summary'])}</p></div>", unsafe_allow_html=True)

topics = db.get_topics(plan["id"])
done = sum(t["status"] == "completed" for t in topics)
st.progress(done / len(topics) if topics else 0, text=f"{done} of {len(topics)} topics completed")

for t in topics:
    with st.expander(f"Day {t['day_number']} · {t['topic']} · {t['estimated_minutes']} min", expanded=t["status"] != "completed" and t["day_number"] == min((x["day_number"] for x in topics if x["status"] != "completed"), default=0)):
        st.markdown(utils.badge(t["status"]), unsafe_allow_html=True)
        if t["attempts"]:
            st.caption(f"Latest quiz: {t['last_percentage']:.0f}% · best {t['best_percentage']:.0f}% · {t['attempts']} attempt(s)")
        st.markdown("**Learning objectives**\n" + "\n".join(f"- {o}" for o in t["objectives"]))
        st.markdown("**Practice activities**\n" + "\n".join(f"- {a}" for a in t["activities"]))
        if t["resources"]:
            st.markdown("**Resources & suggestions**\n" + "\n".join(f"- {r}" for r in t["resources"]))
        b1, b2, _ = st.columns([1, 1, 3])
        if b1.button("📝 Practice quiz", key=f"q{t['id']}"):
            st.session_state["quiz_topic_id"] = t["id"]
            st.switch_page("pages/3_Practice_Quiz.py")
        if t["status"] != "completed" and b2.button("✅ Mark complete", key=f"c{t['id']}"):
            try:
                db.set_topic_status(t["id"], "completed")
            except db.DatabaseError as exc:
                st.error(str(exc))
            else:
                st.rerun()

st.divider()
with st.expander("🔁 Adjust or regenerate my plan"):
    st.caption("Change your goal or schedule and the coach will build a new plan. Your old plan and quiz history stay saved.")
    with st.form("regen"):
        c1, c2 = st.columns(2)
        subject = c1.text_input("Subject", value=plan["subject"])
        name = c2.text_input("Your name", value=plan["name"])
        goal = st.text_area("Learning goal", value=plan["goal"], height=80)
        c3, c4, c5 = st.columns(3)
        level = c3.selectbox("Level", utils.LEVELS, index=utils.LEVELS.index(plan["level"]))
        duration = c4.number_input("Days", 1, 30, int(plan["duration_days"]))
        minutes = c5.number_input("Minutes per day", 10, 480, int(plan["daily_minutes"]), step=5)
        notes = st.text_input("What should change? (optional)", placeholder="e.g. spend more time on loops")
        go = st.form_submit_button("Regenerate plan")
    if go:
        errors = utils.validate_profile(name, subject, goal, level, int(duration), int(minutes))
        for e in errors:
            st.error(e)
        if not errors:
            profile = {"name": name.strip(), "subject": subject.strip(), "goal": goal.strip(), "level": level,
                       "duration_days": int(duration), "daily_minutes": int(minutes)}
            try:
                with st.spinner("Rebuilding your plan..."):
                    new_plan = learning_plan.generate_plan(profile, notes)
                    db.save_plan_bundle(profile, new_plan)
            except (ai_service.AIServiceError, db.DatabaseError) as exc:
                st.error(str(exc))
                st.caption("Your current plan is unchanged. Press the button to retry.")
            else:
                st.rerun()
