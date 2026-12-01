"""Study-plan prompt design, validation and generation."""
from __future__ import annotations

import ai_service
from ai_service import as_text, as_text_list

SYSTEM = ("You are an expert tutor who designs realistic, personalised study plans. "
          "You reply with valid JSON only. You never claim a learner has mastered a topic.")


def build_prompt(profile: dict, notes: str = "") -> str:
    days, mins = profile["duration_days"], profile["daily_minutes"]
    extra = f"\nExtra learner notes: {notes}" if notes.strip() else ""
    return f"""Create a {days}-day study plan.
Subject: {profile['subject']}
Learner goal: {profile['goal']}
Current level: {profile['level']}
Daily study time: {mins} minutes{extra}

Rules:
- Return EXACTLY {days} items in "days", numbered 1..{days} in a sensible learning order.
- Every day's estimated_minutes must be <= {mins}.
- Match the difficulty to a {profile['level']} learner. Build from fundamentals towards the goal.
- If there are 5+ days, make the last day(s) revision and a final review quiz.
- Each day needs 2-4 concrete objectives, 2-3 practice activities and 1-3 resource suggestions (types of resources or search topics, not made-up URLs).

JSON schema:
{{"title": "string", "summary": "1-2 sentences",
  "days": [{{"day": 1, "topic": "string", "objectives": ["string"], "estimated_minutes": 30,
            "practice_activities": ["string"], "resources": ["string"]}}]}}"""


def validate_plan(data, profile: dict) -> dict:
    """Check model output and normalise it. Raises ValueError with a reason if unusable."""
    if not isinstance(data, dict):
        raise ValueError("top-level JSON must be an object")
    days = data.get("days")
    expected = int(profile["duration_days"])
    if not isinstance(days, list) or len(days) != expected:
        raise ValueError(f"'days' must be a list of exactly {expected} items")
    out = []
    for i, d in enumerate(days, 1):
        if not isinstance(d, dict):
            raise ValueError(f"day {i} must be an object")
        topic = as_text(d.get("topic"))
        objectives = as_text_list(d.get("objectives"))
        activities = as_text_list(d.get("practice_activities"))
        if not topic:
            raise ValueError(f"day {i} has no topic")
        if not objectives:
            raise ValueError(f"day {i} has no objectives")
        if not activities:
            raise ValueError(f"day {i} has no practice_activities")
        try:
            minutes = int(float(d.get("estimated_minutes")))
        except (TypeError, ValueError):
            raise ValueError(f"day {i}: estimated_minutes must be a number")
        minutes = max(5, min(minutes, int(profile["daily_minutes"])))
        out.append({"day": i, "topic": topic, "objectives": objectives, "estimated_minutes": minutes,
                    "practice_activities": activities, "resources": as_text_list(d.get("resources"))})
    return {"title": as_text(data.get("title")) or f"{profile['subject']} study plan",
            "summary": as_text(data.get("summary")), "days": out}


def generate_plan(profile: dict, notes: str = "") -> dict:
    return ai_service.generate_validated(build_prompt(profile, notes), lambda d: validate_plan(d, profile),
                                         system=SYSTEM)
