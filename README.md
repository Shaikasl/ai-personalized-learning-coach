# AI Personalized Learning Coach
Xpert Champs AI Engineering Internship project - a Streamlit web app that builds a personalised study plan with Google Gemini, runs topic quizzes, scores them in Python, flags weak topics and tracks progress in SQLite.

## Objectives
Collect the learner's subject, goal, level, duration and daily time; generate a structured plan with an LLM; generate 5-question MCQ quizzes; score from the answer key in Python; give feedback; flag weak topics and recommend next steps; persist everything in SQLite; show a progress dashboard.

## Features
- Home, Student Setup, AI Study Plan, Practice Quiz, Quiz Results, Progress Dashboard, Learning History, Settings
- Day-wise plan (topic, objectives, minutes, practice activities, resources); view, mark complete, adjust and regenerate
- Quiz: 5 MCQs x 4 options; options shuffled in Python; harder quiz after a strong score
- Python scoring (the LLM never calculates scores); explanations for every question
- Weak topic = latest score below 60%; recommendations never claim mastery from one quiz
- Dashboard: plans, completed/pending topics, attempts, average score, trend and per-topic charts, weak topics, next activity
- Validation of inputs and of every LLM response (retry with feedback), friendly API/DB errors

## Tech stack
Python 3.10+, Streamlit, Gemini API (REST via `requests`), SQLite (`sqlite3`), python-dotenv, pandas, Git/GitHub.

## Folder structure
```
app.py                  Home page
ai_service.py           Gemini calls, retries, JSON parsing
learning_plan.py        Plan prompt + validation
quiz_manager.py         Quiz prompt, validation, scoring, recommendations
database.py             SQLite layer
dashboard.py            Dashboard stats + charts
utils.py                Theme, validation, helpers
pages/                  Setup, Study Plan, Quiz, Results, Dashboard, History, Settings
sample_data/            Example plan JSON (format reference only)
tests/test_core.py      Automated tests (no API key needed)
.streamlit/config.toml  Dark theme
```

## Installation
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```
Edit `.env` and set `GEMINI_API_KEY` (free key: https://aistudio.google.com/app/apikey). `GEMINI_MODEL` is optional (default `gemini-2.5-flash`).

## Run
```bash
streamlit run app.py
```
Open http://localhost:8501.

## Database
SQLite file at `data/learning_coach.db` (created automatically, git-ignored). Tables: `students`, `plans`, `topics`, `quizzes`, `quiz_questions`, `quiz_attempts`, `topic_progress`. Each attempt is its own row. Override the location with env var `LEARNING_COACH_DB`.

## Testing
```bash
python -m unittest discover -s tests -v
```
Covers: missing inputs, valid setup, plan generation, invalid LLM response (retry + clean failure), answer scoring, low/high score recommendations, persistence after restart, API failure, multiple attempts.

## Screenshots
Add your screenshots to `assets/` and reference them here (keep the submission ZIP small).

## Viva notes
- **LLM integration:** `ai_service.call_gemini` (REST, JSON mime type, retries on 429/5xx/network) and `generate_validated` (parse, validate, re-prompt with the error).
- **Prompt design:** explicit schema, exact day/question counts, level and time limits, "no mastery claims".
- **Scoring:** `quiz_manager.score_quiz` compares selections to the stored `correct_index`.
- **Error handling:** input validation, JSON validation + retry, friendly API errors, `DatabaseError` wrapper.
- **Limitations:** plan/question quality depends on the model; resources are suggestions, not verified links; single-user local app; a short quiz is only a rough signal.
