# Phase 2 Step 2.1 — Partial question updates

Only replaces `backend/app/question_routes.py` and `backend/app/question_schemas.py`.
No migration or database reset needed. Requires Step 2 commit `8dadf74`.

## Install (from project root)

```bash
cd ~/test-website
git status --short
cp backend/app/question_routes.py backend/app/question_routes.py.before_step21
cp backend/app/question_schemas.py backend/app/question_schemas.py.before_step21
unzip -o ~/Test_WebSite_Phase2_Step2_1_patch.zip
cd backend
source .venv/bin/activate
python -m compileall -q app
```

Restart uvicorn (or let --reload reload). Test Swagger PATCH /api/questions/1:

1. Admin: `{ "difficulty": "HARD" }` => 200, existing tags and answer remain.
2. Admin: `{ "tag_ids": [] }` => 200, tags empty.
3. Admin: `{ "tag_ids": [1] }` => 200, tag restored.
4. Student: same PATCH => 403.
5. Admin: `{ "difficulty": "INVALID" }` => 422.
6. GET /api/questions/5 as student => hidden cases still hidden.

PATCH validates the *merged* question using existing QuestionIn validation.
Omitted fields stay unchanged. Explicit `null` is allowed only for nullable fields.
Programming config is retained unless explicitly changed or type is updated.
`PUT` continues to be full replacement and may clear tags if `tag_ids` is omitted.

After tests, from project root:

```bash
git add backend/app/question_routes.py backend/app/question_schemas.py backend/README_STEP2_1.md
git commit -m "feat: add safe partial question updates"
```
