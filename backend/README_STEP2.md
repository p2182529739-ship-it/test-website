# Test WebSite Phase 2 Step 2 — Question Bank API

## Install (existing Step 1 project)

1. Ensure Git is clean, Alembic at `0002_question_bank`, and database backed up.
2. Extract ZIP **into `~/test-website/`** (archive contains `backend/...`).
3. Run:

```bash
cd ~/test-website/backend
source .venv/bin/activate
python apply_step2.py
python -m compileall -q app
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Do not run `alembic upgrade` for Step 2. Open http://localhost:8000/docs .

## Endpoints

- `POST /api/tags` admin; `GET /api/tags` logged-in; `PUT /api/tags/{id}` admin; `DELETE /api/tags/{id}` admin.
- `POST /api/questions` admin; `GET /api/questions` logged-in, paginated; `GET /api/questions/{id}` logged-in; `PUT /api/questions/{id}` admin, full replacement; `DELETE /api/questions/{id}` admin.

**Answer protection:** Student JSON responses exclude `answer`, `explanation`, `created_by` and hidden test cases. Public programming cases may include expected outputs (by design). Do not mark private cases `is_public=true`.

**Question content:** The current database has no separate options column. Put choice options into `content`, e.g. `Which keyword?\nA. int\nB. float\nC. return`. The answer is `"C"` for single-choice, `["A", "C"]` for multiple-choice, `true`/`false` for true/false, and string or list of strings for fill-in-the-blank. For programming use `answer: null` and a `programming` object. No Judge0 calls in this step.

**PUT replaces all question fields**, including tags and test cases. Existing test-case IDs are recreated on replacement. Avoid updating questions while exam submissions are running; exam snapshots/versioning will be needed in a later phase.

## Swagger test plan

1. Log in as admin via `POST /api/auth/login`, authorize with raw JWT in Swagger.
2. `POST /api/tags` with `{ "name": "C语言", "category": "编程基础" }`; note the returned ID.
3. `POST /api/questions` with:

```json
{
  "question_code": "C-001",
  "type": "SINGLE_CHOICE",
  "title": "C语言关键字",
  "content": "哪个是C语言的关键字？\\nA. class\\nB. return\\nC. package",
  "difficulty": "EASY",
  "answer": "B",
  "explanation": "return 是 C 语言关键字。",
  "tag_ids": [1],
  "programming": null
}
```

Replace `tag_ids` with the actual ID. Expected 201. Test GET list and detail, PUT and DELETE.
4. Log in as student: `GET /api/questions` and detail should be 200 **without `answer` or `explanation`**; `POST /api/questions` and `POST /api/tags` should return 403.
5. Verify duplicate `question_code` gives 409, nonexistent `tag_ids` gives 422.

## Known scope limitations

- This phase does not implement exams, question options as structured data, or online grading.
- API is intended for trusted users with authentication; pagination capped at 100.
- Production systems should add integration tests, request rate limiting, audit history, and versioned question snapshots.
