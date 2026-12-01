"""Progress dashboard computations and rendering."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import database as db
import quiz_manager as qm
import utils


def compute_stats(plan_id: int) -> dict:
    topics = db.get_topics(plan_id)
    attempts = db.list_attempts(plan_id)
    done = sum(t["status"] == "completed" for t in topics)
    return {
        "topics": topics, "attempts": attempts, "total_plans": len(db.list_plans()),
        "completed": done, "pending": len(topics) - done, "total_topics": len(topics),
        "attempt_count": len(attempts),
        "avg_score": round(sum(a["percentage"] for a in attempts) / len(attempts), 1) if attempts else None,
        "weak": qm.weak_topics(topics), "next": qm.recommend_next(topics),
    }


def render(plan: dict) -> None:
    s = compute_stats(plan["id"])
    cols = st.columns(5)
    cards = [("Study plans", s["total_plans"], "all time"), ("Completed topics", s["completed"], f"of {s['total_topics']}"),
             ("Pending topics", s["pending"], "to go"), ("Quiz attempts", s["attempt_count"], "this plan"),
             ("Average score", f"{s['avg_score']:.0f}%" if s["avg_score"] is not None else "-", "this plan")]
    for col, (label, value, sub) in zip(cols, cards):
        col.markdown(utils.card(label, value, sub), unsafe_allow_html=True)

    st.write("")
    pct = s["completed"] / s["total_topics"] if s["total_topics"] else 0
    st.markdown("**Plan progress**")
    st.progress(pct, text=f"{s['completed']} of {s['total_topics']} topics completed ({pct:.0%})")

    nxt = s["next"]
    st.markdown(f"<div class='card accent'><div class='label'>Recommended next activity</div>"
                f"<h3>{utils.esc(nxt['title'])}</h3><p>{utils.esc(nxt['message'])}</p></div>", unsafe_allow_html=True)
    if nxt["topic_id"]:
        if st.button("Start recommended quiz", key="dash_next"):
            st.session_state["quiz_topic_id"] = nxt["topic_id"]
            st.switch_page("pages/3_Practice_Quiz.py")

    left, right = st.columns(2)
    with left:
        st.subheader("Recent performance")
        if s["attempts"]:
            recent = list(reversed(s["attempts"][:10]))
            df = pd.DataFrame({"Score (%)": [a["percentage"] for a in recent]},
                              index=[f"#{i}" for i in range(1, len(recent) + 1)])
            st.line_chart(df, color="#22d3ee", height=260)
        else:
            st.info("Take a quiz to see your score trend here.")
    with right:
        st.subheader("Latest score by topic")
        scored = [t for t in s["topics"] if t["attempts"]]
        if scored:
            df = pd.DataFrame({"Latest score (%)": [t["last_percentage"] for t in scored]},
                              index=[f"D{t['day_number']} {t['topic'][:18]}" for t in scored])
            st.bar_chart(df, color="#7c5cff", height=260)
        else:
            st.info("Topic scores will appear after your first quiz.")

    st.subheader("Weak topics")
    if s["weak"]:
        for t in s["weak"]:
            st.markdown(f"<span class='badge bad'>Revise</span> **Day {t['day_number']}: {utils.esc(t['topic'])}** "
                        f"- latest score {t['last_percentage']:.0f}% after {t['attempts']} attempt(s)", unsafe_allow_html=True)
    else:
        st.success("No weak topics flagged right now. Keep practising - a few quizzes don't prove mastery.")
