import streamlit as st

import ai_service
import database as db
import quiz_manager as qm
import utils

utils.setup_page("Practice Quiz", "📝")
plan = utils.require_plan()
utils.page_header("Practice Quiz", "Pick a topic and answer five multiple-choice questions.")

topics = db.get_topics(plan["id"])
ids = [t["id"] for t in topics]
labels = {t["id"]: f"Day {t['day_number']}: {t['topic']}" for t in topics}
current = st.session_state.get("quiz_topic_id", ids[0])
topic_id = st.selectbox("Choose a topic", ids, index=ids.index(current) if current in ids else 0, format_func=labels.get)
st.session_state["quiz_topic_id"] = topic_id
topic = next(t for t in topics if t["id"] == topic_id)

harder = False
if topic["attempts"] and (topic["last_percentage"] or 0) >= qm.STRONG_PCT:
    harder = st.toggle("You scored well here - make the next quiz harder")

if st.button("⚡ Generate quiz"):
    try:
        with st.spinner("Writing your quiz..."):
            questions = qm.generate_quiz(plan["subject"], topic["topic"], plan["level"], topic["objectives"], harder)
            st.session_state["quiz_id"] = db.save_quiz(topic_id, topic["topic"], plan["level"],
                                                       "harder" if harder else "standard", questions)
            st.session_state["quiz_nonce"] = st.session_state.get("quiz_nonce", 0) + 1
    except (ai_service.AIServiceError, db.DatabaseError) as exc:
        st.error(str(exc))
        st.caption("Press **Generate quiz** to retry.")

quiz = db.get_quiz(st.session_state["quiz_id"]) if st.session_state.get("quiz_id") else None
if quiz and quiz["topic_id"] != topic_id:
    quiz = None  # learner switched topic

if quiz:
    nonce = st.session_state.get("quiz_nonce", 0)
    st.markdown(f"#### {utils.esc(quiz['topic'])} · {quiz['difficulty']} quiz")
    with st.form("quiz_form"):
        picks = []
        for i, q in enumerate(quiz["questions"]):
            st.markdown(f"<div class='card'><div class='label'>Question {i + 1} of {len(quiz['questions'])}</div>"
                        f"<h3>{utils.esc(q['question'])}</h3></div>", unsafe_allow_html=True)
            picks.append(st.radio("Choose one answer", range(4), index=None, key=f"q{quiz['id']}_{i}_{nonce}",
                                  format_func=lambda j, opts=q["options"]: opts[j], label_visibility="collapsed"))
        submitted = st.form_submit_button("Submit answers")
    if submitted:
        if any(p is None for p in picks):
            st.error("Please answer every question before submitting.")
        else:
            try:
                attempt_id, _ = qm.submit_quiz(quiz["id"], picks)
            except db.DatabaseError as exc:
                st.error(str(exc))
            else:
                st.session_state["last_attempt_id"] = attempt_id
                st.session_state.pop("quiz_id", None)
                st.switch_page("pages/4_Quiz_Results.py")
else:
    st.info("Select a topic and press **Generate quiz** to begin.")
