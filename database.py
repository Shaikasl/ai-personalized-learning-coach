"""SQLite persistence layer. All data survives app restarts."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DEFAULT_DB = Path(__file__).parent / "data" / "learning_coach.db"


class DatabaseError(Exception):
    pass


def db_path() -> Path:
    return Path(os.environ.get("LEARNING_COACH_DB", DEFAULT_DB))


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def get_conn():
    try:
        db_path().parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path())
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        raise DatabaseError(f"Database problem: {exc}") from exc


SCHEMA = """
CREATE TABLE IF NOT EXISTS students(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, subject TEXT NOT NULL, goal TEXT NOT NULL,
  level TEXT NOT NULL, duration_days INTEGER NOT NULL, daily_minutes INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plans(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES students(id),
  title TEXT NOT NULL, summary TEXT, is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS topics(
  id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  day_number INTEGER NOT NULL, topic TEXT NOT NULL, objectives TEXT NOT NULL, estimated_minutes INTEGER NOT NULL,
  activities TEXT NOT NULL, resources TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', completed_at TEXT);
CREATE TABLE IF NOT EXISTS quizzes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
  topic TEXT NOT NULL, level TEXT NOT NULL, difficulty TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quiz_questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, question TEXT NOT NULL, options TEXT NOT NULL, correct_index INTEGER NOT NULL,
  explanation TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quiz_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
  topic_id INTEGER NOT NULL, plan_id INTEGER NOT NULL, topic TEXT NOT NULL, score INTEGER NOT NULL,
  total INTEGER NOT NULL, percentage REAL NOT NULL, answers TEXT NOT NULL, taken_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS topic_progress(
  topic_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE, attempts INTEGER NOT NULL DEFAULT 0,
  best_percentage REAL, last_percentage REAL, last_attempt_at TEXT);
"""


def init_db() -> None:
    with get_conn() as c:
        c.executescript(SCHEMA)


def _topic_row(r) -> dict:
    d = dict(r)
    for k in ("objectives", "activities", "resources"):
        d[k] = json.loads(d[k])
    d["attempts"] = d.get("attempts") or 0
    return d


# ---------- plans ----------
def save_plan_bundle(profile: dict, plan: dict) -> int:
    """Store student profile + plan + all day topics in one transaction. New plan becomes active."""
    with get_conn() as c:
        sid = c.execute(
            "INSERT INTO students(name,subject,goal,level,duration_days,daily_minutes,created_at) VALUES(?,?,?,?,?,?,?)",
            (profile["name"], profile["subject"], profile["goal"], profile["level"],
             profile["duration_days"], profile["daily_minutes"], now())).lastrowid
        c.execute("UPDATE plans SET is_active=0")
        pid = c.execute("INSERT INTO plans(student_id,title,summary,is_active,created_at) VALUES(?,?,?,1,?)",
                        (sid, plan["title"], plan.get("summary", ""), now())).lastrowid
        for d in plan["days"]:
            c.execute("INSERT INTO topics(plan_id,day_number,topic,objectives,estimated_minutes,activities,resources) "
                      "VALUES(?,?,?,?,?,?,?)",
                      (pid, d["day"], d["topic"], json.dumps(d["objectives"]), d["estimated_minutes"],
                       json.dumps(d["practice_activities"]), json.dumps(d["resources"])))
        return pid


def get_active_plan() -> dict | None:
    with get_conn() as c:
        r = c.execute("SELECT p.*, s.name, s.subject, s.goal, s.level, s.duration_days, s.daily_minutes "
                      "FROM plans p JOIN students s ON s.id=p.student_id WHERE p.is_active=1 "
                      "ORDER BY p.id DESC LIMIT 1").fetchone()
        return dict(r) if r else None


def list_plans() -> list[dict]:
    with get_conn() as c:
        rows = c.execute(
            "SELECT p.id,p.title,p.is_active,p.created_at,s.subject,s.level,s.duration_days,s.daily_minutes,"
            "(SELECT COUNT(*) FROM topics t WHERE t.plan_id=p.id) AS total_topics,"
            "(SELECT COUNT(*) FROM topics t WHERE t.plan_id=p.id AND t.status='completed') AS done_topics "
            "FROM plans p JOIN students s ON s.id=p.student_id ORDER BY p.id DESC").fetchall()
        return [dict(r) for r in rows]


def activate_plan(plan_id: int) -> None:
    with get_conn() as c:
        c.execute("UPDATE plans SET is_active=0")
        c.execute("UPDATE plans SET is_active=1 WHERE id=?", (plan_id,))


# ---------- topics ----------
def get_topics(plan_id: int) -> list[dict]:
    with get_conn() as c:
        rows = c.execute("SELECT t.*, p.attempts, p.best_percentage, p.last_percentage, p.last_attempt_at "
                         "FROM topics t LEFT JOIN topic_progress p ON p.topic_id=t.id "
                         "WHERE t.plan_id=? ORDER BY t.day_number", (plan_id,)).fetchall()
        return [_topic_row(r) for r in rows]


def set_topic_status(topic_id: int, status: str) -> None:
    with get_conn() as c:
        c.execute("UPDATE topics SET status=?, completed_at=? WHERE id=?",
                  (status, now() if status == "completed" else None, topic_id))


# ---------- quizzes ----------
def save_quiz(topic_id: int, topic: str, level: str, difficulty: str, questions: list[dict]) -> int:
    with get_conn() as c:
        qid = c.execute("INSERT INTO quizzes(topic_id,topic,level,difficulty,created_at) VALUES(?,?,?,?,?)",
                        (topic_id, topic, level, difficulty, now())).lastrowid
        for i, q in enumerate(questions, 1):
            c.execute("INSERT INTO quiz_questions(quiz_id,position,question,options,correct_index,explanation) "
                      "VALUES(?,?,?,?,?,?)",
                      (qid, i, q["question"], json.dumps(q["options"]), q["correct_index"], q["explanation"]))
        return qid


def get_quiz(quiz_id: int) -> dict | None:
    with get_conn() as c:
        q = c.execute("SELECT * FROM quizzes WHERE id=?", (quiz_id,)).fetchone()
        if not q:
            return None
        rows = c.execute("SELECT * FROM quiz_questions WHERE quiz_id=? ORDER BY position", (quiz_id,)).fetchall()
        quiz = dict(q)
        quiz["questions"] = [{**dict(r), "options": json.loads(r["options"])} for r in rows]
        return quiz


def save_attempt(quiz_id: int, answers: list, score: int, total: int, new_status: str) -> int:
    """Store one attempt (every attempt is its own row), update topic progress and status."""
    pct = round(100 * score / total, 1) if total else 0.0
    with get_conn() as c:
        q = c.execute("SELECT q.topic_id, q.topic, t.plan_id FROM quizzes q JOIN topics t ON t.id=q.topic_id "
                      "WHERE q.id=?", (quiz_id,)).fetchone()
        if not q:
            raise DatabaseError("Quiz not found.")
        aid = c.execute("INSERT INTO quiz_attempts(quiz_id,topic_id,plan_id,topic,score,total,percentage,answers,taken_at)"
                        " VALUES(?,?,?,?,?,?,?,?,?)",
                        (quiz_id, q["topic_id"], q["plan_id"], q["topic"], score, total, pct,
                         json.dumps(answers), now())).lastrowid
        c.execute("INSERT INTO topic_progress(topic_id,attempts,best_percentage,last_percentage,last_attempt_at) "
                  "VALUES(?,1,?,?,?) ON CONFLICT(topic_id) DO UPDATE SET attempts=attempts+1, "
                  "best_percentage=MAX(best_percentage,excluded.best_percentage), "
                  "last_percentage=excluded.last_percentage, last_attempt_at=excluded.last_attempt_at",
                  (q["topic_id"], pct, pct, now()))
        c.execute("UPDATE topics SET status=?, completed_at=? WHERE id=?",
                  (new_status, now() if new_status == "completed" else None, q["topic_id"]))
        return aid


def list_attempts(plan_id: int | None = None) -> list[dict]:
    with get_conn() as c:
        sql = "SELECT * FROM quiz_attempts"
        args: tuple = ()
        if plan_id is not None:
            sql += " WHERE plan_id=?"
            args = (plan_id,)
        rows = c.execute(sql + " ORDER BY id DESC", args).fetchall()
        return [{**dict(r), "answers": json.loads(r["answers"])} for r in rows]


def get_attempt(attempt_id: int) -> dict | None:
    with get_conn() as c:
        r = c.execute("SELECT * FROM quiz_attempts WHERE id=?", (attempt_id,)).fetchone()
        return {**dict(r), "answers": json.loads(r["answers"])} if r else None


# ---------- maintenance ----------
def export_all() -> dict:
    with get_conn() as c:
        return {t: [dict(r) for r in c.execute(f"SELECT * FROM {t}").fetchall()]
                for t in ("students", "plans", "topics", "quizzes", "quiz_questions", "quiz_attempts", "topic_progress")}


def reset_database() -> None:
    with get_conn() as c:
        for t in ("quiz_attempts", "topic_progress", "quiz_questions", "quizzes", "topics", "plans", "students"):
            c.execute(f"DELETE FROM {t}")
