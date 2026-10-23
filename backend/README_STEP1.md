# Phase 2 Step 1 — database migration

This patch is for the original Phase 1 backend. It does **not** contain your `.env` or existing database.

## Install

1. Commit your current work. Back up your DB before migration:

   ```bash
   cd ~/test-website
   docker compose exec -T db pg_dump -U testsite -d testsite -Fc > phase1_before_step1.dump
   ```

   Keep this dump private and out of Git.

2. Extract the patch zip into `~/test-website/` (it contains `backend/`), then:

   ```bash
   cd ~/test-website/backend
   source .venv/bin/activate
   python apply_step1.py
   python -m pip install -r requirements.txt
   ```

3. Confirm existing schema and data:

   ```bash
   cd ~/test-website
   docker compose exec db psql -U testsite -d testsite -c '\d users'
   docker compose exec db psql -U testsite -d testsite -c 'SELECT COUNT(*) FROM users;'
   docker compose exec db psql -U testsite -d testsite -c 'SELECT version_num FROM alembic_version;'
   ```

   The last command should say `relation ... does not exist` **on an unmigrated Phase 1 database**. If the table already exists, STOP and inspect the current revision. Also STOP if your users schema differs from the Phase 1 SQLAlchemy model, or if any of the new tables already exist.

4. From backend, mark the existing Phase 1 schema as the baseline, then apply only the new tables:

   ```bash
   cd ~/test-website/backend
   python -m alembic stamp 0001_existing_users
   python -m alembic upgrade head
   python -m alembic current
   python -m alembic check
   ```

   `stamp` is safe **only** if your existing database already contains the Phase 1 users table with matching structure. It does not create tables.

5. Verify:

   ```bash
   cd ~/test-website
   docker compose exec db psql -U testsite -d testsite -c '\dt'
   docker compose exec db psql -U testsite -d testsite -c 'SELECT COUNT(*) FROM users;'
   ```

   You should see users, questions, tags, question_tags, programming_problems, test_cases, alembic_version. The users count must be unchanged.

## Notes

- The patch intentionally does not implement CRUD APIs or Judge0 integration.
- Do not run `alembic upgrade head` on an empty database: this baseline intentionally does not create users.
- Future new installations need a separate full initial-schema migration.
- Never store real Judge0 secret test data in frontend responses.
- Backups and `.env` should not be committed.
