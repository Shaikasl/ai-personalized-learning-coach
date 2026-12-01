import pandas as pd
import streamlit as st

import database as db
import utils

utils.setup_page("Learning History", "🕘")
utils.page_header("Learning History", "Every study plan and every quiz attempt, saved in SQLite.")

try:
    plans, attempts = db.list_plans(), db.list_attempts()
except db.DatabaseError as exc:
    st.error(str(exc))
    st.stop()

tab1, tab2 = st.tabs(["Quiz attempts", "Study plans"])
with tab1:
    if not attempts:
        st.info("No quiz attempts yet.")
    else:
        topics = sorted({a["topic"] for a in attempts})
        pick = st.multiselect("Filter by topic", topics)
        rows = [a for a in attempts if not pick or a["topic"] in pick]
        st.dataframe(pd.DataFrame([{"Date": utils.fmt_date(a["taken_at"]), "Topic": a["topic"],
                                    "Score": f"{a['score']}/{a['total']}", "Percentage": a["percentage"]} for a in rows]),
                     width="stretch", hide_index=True)
        if rows:
            sel = st.selectbox("Open an attempt", [a["id"] for a in rows],
                               format_func=lambda i: next(f"{a['topic']} · {a['percentage']:.0f}% · {utils.fmt_date(a['taken_at'])}" for a in rows if a["id"] == i))
            if st.button("View details"):
                st.session_state["last_attempt_id"] = sel
                st.switch_page("pages/4_Quiz_Results.py")
with tab2:
    if not plans:
        st.info("No study plans yet.")
    for p in plans:
        st.markdown(f"<div class='card'><div class='label'>{utils.fmt_date(p['created_at'])}"
                    f"{' · ACTIVE' if p['is_active'] else ''}</div><h3>{utils.esc(p['title'])}</h3>"
                    f"<p>{utils.esc(p['subject'])} · {p['level']} · {p['duration_days']} days · {p['daily_minutes']} min/day · "
                    f"{p['done_topics']}/{p['total_topics']} topics completed</p></div>", unsafe_allow_html=True)
        if not p["is_active"] and st.button("Make this my active plan", key=f"act{p['id']}"):
            db.activate_plan(p["id"])
            st.rerun()
