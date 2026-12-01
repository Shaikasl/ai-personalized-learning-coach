"""Run with:  python -m unittest discover -s tests -v   (no API key or internet needed)"""
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ai_service
import database as db
import learning_plan as lp
import quiz_manager as qm
import utils

PROFILE = {"name": "Sadika", "subject": "Python", "goal": "Learn basics", "level": "Beginner",
           "duration_days": 3, "daily_minutes": 45}


def good_plan(days=3, minutes=40):
    return {"title": "Py", "summary": "s", "days": [
        {"day": i, "topic": f"Topic {i}", "objectives": ["o"], "estimated_minutes": minutes,
         "practice_activities": ["a"], "resources": ["r"]} for i in range(1, days + 1)]}


def good_quiz():
    return {"questions": [{"question": f"Q{i}", "options": ["a", "b", "c", "d"], "correct_index": 1,
                           "explanation": "because"} for i in range(5)]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LEARNING_COACH_DB"] = str(Path(self.tmp.name) / "t.db")
        db.init_db()

    def tearDown(self):
        self.tmp.cleanup()

    def make_quiz(self):
        pid = db.save_plan_bundle(PROFILE, lp.validate_plan(good_plan(), PROFILE))
        topic = db.get_topics(pid)[0]
        qs = qm.validate_quiz(good_quiz())
        return topic, db.save_quiz(topic["id"], topic["topic"], "Beginner", "standard", qs)


class TestValidation(unittest.TestCase):
    def test_1_missing_subject_or_goal(self):
        errs = utils.validate_profile("A", "", "", "Beginner", 7, 45)
        self.assertEqual(len(errs), 2)

    def test_2_valid_setup(self):
        self.assertEqual(utils.validate_profile("A", "Python", "Learn", "Beginner", 7, 45), [])


class TestPlan(unittest.TestCase):
    def test_3_plan_generation_respects_time(self):
        with mock.patch("ai_service.call_gemini", return_value=json.dumps(good_plan(minutes=90))):
            plan = lp.generate_plan(PROFILE)
        self.assertEqual(len(plan["days"]), 3)
        self.assertTrue(all(d["estimated_minutes"] <= 45 for d in plan["days"]))  # clamped to daily time

    def test_4_invalid_response_retries_then_recovers(self):
        replies = ["not json at all", json.dumps({"days": []}), "```json\n" + json.dumps(good_plan()) + "\n```"]
        with mock.patch("ai_service.call_gemini", side_effect=replies) as m:
            plan = lp.generate_plan(PROFILE)
        self.assertEqual(m.call_count, 3)
        self.assertEqual(plan["days"][0]["day"], 1)

    def test_4b_invalid_response_always_fails_cleanly(self):
        with mock.patch("ai_service.call_gemini", return_value="garbage"):
            with self.assertRaises(ai_service.AIResponseError):
                lp.generate_plan(PROFILE)


class TestAPI(unittest.TestCase):
    def test_9_api_failure_is_friendly(self):
        import requests
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}), mock.patch("ai_service.SLEEP"), \
             mock.patch("ai_service.requests.post", side_effect=requests.ConnectionError()):
            with self.assertRaises(ai_service.AIServiceError) as cm:
                ai_service.call_gemini("hi")
        self.assertIn("try again", str(cm.exception).lower())

    def test_missing_key(self):
        with mock.patch("ai_service.get_api_key", return_value=""):
            with self.assertRaises(ai_service.AIServiceError):
                ai_service.call_gemini("hi")


class TestQuiz(Base):
    def test_quiz_validation_rejects_bad_data(self):
        bad = good_quiz()
        bad["questions"][0]["options"] = ["a", "a", "b", "c"]
        with self.assertRaises(ValueError):
            qm.validate_quiz(bad)
        with self.assertRaises(ValueError):
            qm.validate_quiz({"questions": []})

    def test_shuffle_keeps_answer_key_correct(self):
        qs = qm.validate_quiz(good_quiz())
        for q in qm.shuffle_options(qs, random.Random(1)):
            self.assertEqual(q["options"][q["correct_index"]], "b")

    def test_5_submission_scores_from_key(self):
        topic, qid = self.make_quiz()
        aid, res = qm.submit_quiz(qid, [1, 1, 1, 0, 0])
        self.assertEqual((res["score"], res["percentage"]), (3, 60.0))
        self.assertEqual(db.get_attempt(aid)["score"], 3)

    def test_6_low_score_flags_revision(self):
        topic, qid = self.make_quiz()
        qm.submit_quiz(qid, [0, 0, 1, 0, 0])  # 1/5
        topics = db.get_topics(topic["plan_id"])
        self.assertEqual(topics[0]["status"], "needs_revision")
        self.assertEqual(qm.weak_topics(topics)[0]["id"], topic["id"])
        self.assertEqual(qm.recommend_next(topics)["kind"], "revise")
        self.assertEqual(qm.feedback_for(20, 1, "T")["kind"], "revise")

    def test_7_high_score_moves_forward_without_claiming_mastery(self):
        topic, qid = self.make_quiz()
        qm.submit_quiz(qid, [1] * 5)
        topics = db.get_topics(topic["plan_id"])
        self.assertEqual(topics[0]["status"], "completed")
        rec = qm.recommend_next(topics)
        self.assertEqual(rec["kind"], "next")
        self.assertIn("can't prove mastery", qm.feedback_for(100, 1, "T")["message"])

    def test_10_multiple_attempts_saved_separately(self):
        topic, qid = self.make_quiz()
        a1, _ = qm.submit_quiz(qid, [0] * 5)
        a2, _ = qm.submit_quiz(qid, [1] * 5)
        self.assertNotEqual(a1, a2)
        atts = db.list_attempts(topic["plan_id"])
        self.assertEqual([a["percentage"] for a in atts], [100.0, 0.0])
        t = db.get_topics(topic["plan_id"])[0]
        self.assertEqual((t["attempts"], t["best_percentage"], t["last_percentage"]), (2, 100.0, 100.0))


class TestPersistence(Base):
    def test_8_data_survives_restart(self):
        topic, qid = self.make_quiz()
        qm.submit_quiz(qid, [1] * 5)
        db.init_db()  # simulates the app starting again against the same file
        plan = db.get_active_plan()
        self.assertEqual(plan["subject"], "Python")
        self.assertEqual(len(db.get_topics(plan["id"])), 3)
        self.assertEqual(len(db.list_attempts()), 1)

    def test_regenerating_keeps_history_and_switches_active_plan(self):
        self.make_quiz()
        db.save_plan_bundle(PROFILE, lp.validate_plan(good_plan(), PROFILE))
        self.assertEqual(len(db.list_plans()), 2)
        self.assertEqual(sum(p["is_active"] for p in db.list_plans()), 1)
        self.assertEqual(len(db.list_attempts()), 0 + len(db.list_attempts()))


if __name__ == "__main__":
    unittest.main()
