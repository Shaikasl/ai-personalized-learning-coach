"""Quiz generation, Python-side scoring, weak-topic detection and recommendations."""
from __future__ import annotations

import random

import ai_service
import database as db
from ai_service import as_text

QUESTION_COUNT = 5
PASS_PCT = 60     # below this a topic is flagged for revision
STRONG_PCT = 80   # at or above this performance is considered strong

SYSTEM = ("You write clear multiple-choice quiz questions for learners. Reply with valid JSON only. "
          "Exactly one option is correct. Explanations must suit the learner's level.")


def build_prompt(subject: str, topic: str, level: str, objectives: list[str] | None = None, harder: bool = False) -> str:
    obj = ("\nTopic objectives: " + "; ".join(objectives)) if objectives else ""
    diff = "challenging (apply and analyse, include tricky edge cases)" if harder else f"appropriate for a {level} learner"
    return f"""Write a {QUESTION_COUNT}-question multiple-choice quiz.
Subject: {subject}
Topic: {topic}{obj}
Difficulty: {diff}

Rules: exactly {QUESTION_COUNT} questions, exactly 4 distinct options each, exactly one correct option.
"correct_index" is the 0-based index (0-3) of the correct option. Give a short explanation for each question.

JSON schema:
{{"questions": [{{"question": "string", "options": ["A","B","C","D"], "correct_index": 0, "explanation": "string"}}]}}"""


def validate_quiz(data) -> list[dict]:
    qs = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(qs, list) or len(qs) != QUESTION_COUNT:
        raise ValueError(f"'questions' must be a list of exactly {QUESTION_COUNT} items")
    out = []
    for i, q in enumerate(qs, 1):
        if not isinstance(q, dict):
            raise ValueError(f"question {i} must be an object")
        text = as_text(q.get("question"))
        opts = q.get("options")
        if not text:
            raise ValueError(f"question {i} has no text")
        if not isinstance(opts, list) or len(opts) != 4:
            raise ValueError(f"question {i} must have exactly 4 options")
        opts = [as_text(o) if isinstance(o, str) else as_text(str(o)) for o in opts]
        if any(not o for o in opts) or len({o.lower() for o in opts}) != 4:
            raise ValueError(f"question {i} needs 4 non-empty, distinct options")
        ci = q.get("correct_index")
        if isinstance(ci, str):
            s = ci.strip().upper()
            ci = "ABCD".index(s) if len(s) == 1 and s in "ABCD" else (int(s) if s.isdigit() else None)
        if isinstance(ci, bool) or not isinstance(ci, int) or not 0 <= ci <= 3:
            raise ValueError(f"question {i} has an invalid correct_index")
        expl = as_text(q.get("explanation"))
        if not expl:
            raise ValueError(f"question {i} has no explanation")
        out.append({"question": text, "options": opts, "correct_index": ci, "explanation": expl})
    return out


def shuffle_options(questions: list[dict], rng: random.Random | None = None) -> list[dict]:
    """LLMs favour certain answer positions; shuffle options and remap the answer key."""
    rng = rng or random.Random()
    result = []
    for q in questions:
        order = list(range(4))
        rng.shuffle(order)
        result.append({**q, "options": [q["options"][j] for j in order], "correct_index": order.index(q["correct_index"])})
    return result


def generate_quiz(subject: str, topic: str, level: str, objectives=None, harder: bool = False) -> list[dict]:
    qs = ai_service.generate_validated(build_prompt(subject, topic, level, objectives, harder), validate_quiz,
                                       system=SYSTEM, temperature=0.7)
    return shuffle_options(qs)


def score_quiz(questions: list[dict], selected: list) -> dict:
    """Score purely in Python from the stored answer key (never by the LLM)."""
    results, score = [], 0
    for q, sel in zip(questions, selected):
        ok = sel == q["correct_index"]
        score += ok
        results.append({"selected": sel, "correct_index": q["correct_index"], "is_correct": ok})
    total = len(questions)
    return {"score": score, "total": total, "percentage": round(100 * score / total, 1) if total else 0.0,
            "results": results}


def status_for(pct: float) -> str:
    return "completed" if pct >= PASS_PCT else "needs_revision"


def submit_quiz(quiz_id: int, selected: list) -> tuple[int, dict]:
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise db.DatabaseError("Quiz not found.")
    res = score_quiz(quiz["questions"], selected)
    aid = db.save_attempt(quiz_id, selected, res["score"], res["total"], status_for(res["percentage"]))
    return aid, res


def feedback_for(pct: float, topic_attempts: int, topic: str) -> dict:
    """Result-level feedback. Deliberately avoids claiming mastery from a single quiz."""
    if pct < PASS_PCT:
        return {"kind": "revise", "title": "Revision recommended",
                "message": f"This score suggests **{topic}** needs more practice. Re-read the explanations for the questions you missed, "
                           "revise the topic, then try another quiz."}
    if pct < STRONG_PCT:
        return {"kind": "ok", "title": "Good progress",
                "message": f"You're getting there on **{topic}**. Review the questions you missed, then retake a quiz to firm things up."}
    if topic_attempts < 2:
        return {"kind": "strong", "title": "Strong result",
                "message": f"Great score on **{topic}**! A single short quiz can't prove mastery though - try a harder quiz, "
                           "or move to the next topic and revisit this one later."}
    return {"kind": "strong", "title": "Consistently strong",
            "message": f"You've scored well on **{topic}** across several attempts. It's a good time to move on or try harder practice."}


def weak_topics(topics: list[dict]) -> list[dict]:
    weak = [t for t in topics if t["attempts"] and t["last_percentage"] is not None and t["last_percentage"] < PASS_PCT]
    return sorted(weak, key=lambda t: t["last_percentage"])


def recommend_next(topics: list[dict]) -> dict:
    weak = weak_topics(topics)
    if weak:
        t = weak[0]
        return {"kind": "revise", "topic_id": t["id"], "title": f"Revise: {t['topic']}",
                "message": f"Your last quiz on this topic scored {t['last_percentage']:.0f}%. Revise it, then take another practice quiz."}
    pending = [t for t in topics if t["status"] == "pending"]
    if pending:
        t = pending[0]
        return {"kind": "next", "topic_id": t["id"], "title": f"Next up: Day {t['day_number']} - {t['topic']}",
                "message": "Study this topic, then take its quiz to check your understanding."}
    unverified = [t for t in topics if not t["attempts"]]
    if unverified:
        t = unverified[0]
        return {"kind": "verify", "topic_id": t["id"], "title": f"Check yourself: {t['topic']}",
                "message": "You marked this topic complete but haven't taken a quiz on it yet."}
    if topics:
        t = min(topics, key=lambda x: x["last_percentage"] or 0)
        return {"kind": "challenge", "topic_id": t["id"], "title": "Level up with harder practice",
                "message": f"All topics are done. Since a few quizzes don't prove mastery, try a harder quiz on {t['topic']} and revisit older topics."}
    return {"kind": "none", "topic_id": None, "title": "No plan yet", "message": "Create a study plan to get started."}
