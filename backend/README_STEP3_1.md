# Phase 2 — Step 3.1: Exam database schema

This patch adds `exams` and `exam_questions`. No FastAPI routes are added yet.

## Installation
From `~/test-website` unzip the archive. From `~/test-website/backend`, activate `.venv` and run:

```bash
python apply_step3_1.py
python -m compileall -q app alembic
alembic current
alembic upgrade head
alembic current
alembic check
```

Expected Alembic head: `0003_exams`. If current is not `0002_question_bank` **before** upgrade, stop and inspect; do not stamp or downgrade. `alembic check` should report no new upgrade operations.

Inspect tables using `docker compose exec db psql -U testsite -d testsite -c "\dt"` from the project root. `exams` and `exam_questions` should appear.

Notes: `exams` stores title, description, duration, status, creator and timestamp. `exam_questions` stores exam, question, position and score. Question deletion is restricted when included in an exam. Publishing/CRUD will be implemented in Step 3.2 onward. No existing tables are altered.
