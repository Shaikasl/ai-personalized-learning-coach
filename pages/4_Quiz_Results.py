import streamlit as st

import database as db
import quiz_manager as qm
import utils

utils.setup_page("Quiz Results", "🏁")
plan = utils.require_plan()
utils.page_header("Quiz Results", "Score, explanations and what to do next.")

attempts = db.list_attempts(plan["id"])
if not attempts:
    st.info("No quiz attempts yet. Take a quiz first.")
    st.page_link("pages/3_Practice_Quiz.py", label="Go to Practice Quiz", icon="📝")
    st.stop()

ids = [a["id"] for a in attempts]
chosen = st.session_state.get("last_attempt_id", ids[0])
attempt_id = st.selectbox("Attempt", ids, index=ids.index(chosen) if chosen in ids else 0,
                          format_func=lambda i: next(f"{a['topic']} · {a['percentage']:.0f}% · {utils.fmt_date(a['taken_at'])}" for a in attempts if a["id"] == i))
attempt = db.get_attempt(attempt_id)
quiz = db.get_quiz(attempt["quiz_id"])
res = qm.score_quiz(quiz["questions"], attempt["answers"])  # recomputed in Python from the stored key
topic_attempts = sum(a["topic_id"] == attempt["topic_id"] for a in attempts)
fb = qm.feedback_for(res["percentage"], topic_attempts, attempt["topic"])

c1, c2, c3 = st.columns(3)
c1.markdown(utils.card("Score", f"{res['score']} / {res['total']}", attempt["topic"]), unsafe_allow_html=True)
c2.markdown(utils.card("Percentage", f"{res['percentage']:.0f}%", "calculated by Python"), unsafe_allow_html=True)
c3.markdown(utils.card("Attempts on topic", topic_attempts, utils.fmt_date(attempt["taken_at"])), unsafe_allow_html=True)

box = {"revise": st.warning, "ok": st.info, "strong": st.success}[fb["kind"]]
box(f"**{fb['title']}** - {fb['message']}")

for i, (q, r) in enumerate(zip(quiz["questions"], res["results"]), 1):
    mark = "✅" if r["is_correct"] else "❌"
    with st.expander(f"{mark} Question {i}: {q['question']}", expanded=not r["is_correct"]):
        st.markdown(f"**Your answer:** {q['options'][r['selected']]}")
        if not r["is_correct"]:
            st.markdown(f"**Correct answer:** {q['options'][r['correct_index']]}")
        st.markdown(f"**Explanation:** {q['explanation']}")

b1, b2, b3 = st.columns(3)
if b1.button("🔁 Take another quiz on this topic"):
    st.session_state["quiz_topic_id"] = attempt["topic_id"]
    st.switch_page("pages/3_Practice_Quiz.py")
if b2.button("🎯 Retake this exact quiz"):
    st.session_state.update(quiz_id=quiz["id"], quiz_topic_id=quiz["topic_id"],
                            quiz_nonce=st.session_state.get("quiz_nonce", 0) + 1)
    st.switch_page("pages/3_Practice_Quiz.py")
if b3.button("📊 Progress dashboard"):
    st.switch_page("pages/5_Progress_Dashboard.py")
