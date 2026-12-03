---
name: online-exam-system
description: Incrementally develop and validate this existing online exam and question-bank system against the project's first optimization plan. Use when implementing features or reviewing architecture, APIs, database changes, permissions, imports, exams, attempts, or deployment for this repository.
---

# Online Exam System Development

Use this skill for implementation work in this repository. Documentation is indexed in `docs/README.md`. The source of product requirements is `docs/design/第一次优化设计方案.md`; the living product overview is `docs/系统功能与管理结构总览.md`. The requested execution constraints are captured below. Read the relevant sections of the full design before implementing a feature and reconcile them with the current code.

## Begin With Repository Review

Before changing implementation:

1. Inspect the repository tree and current git status. Assume all existing modifications and untracked files belong to the user; do not discard, overwrite, or revert unrelated work.
2. Confirm the existing frontend, backend, database, migration, and deployment stack.
3. Trace authentication, roles, question bank, tags, exams, published content, attempts, and answer records.
4. Trace API calls between frontend API modules/stores/views and backend routes/schemas/models.
5. Check which requested capabilities already exist, which need extension, and which genuinely need refactoring.
6. State the current architecture and a concrete file-level change list before broad work. Keep this concise and grounded in inspected code.

Do not rebuild the application or replace its stack without a demonstrated requirement.

## Non-Negotiable Engineering Rules

- Preserve the current stack and extend existing modules before introducing new ones.
- Do not remove existing functionality without a clear, documented reason.
- Never clear, reset, or replace an existing database. Use Alembic migrations for schema changes.
- Design migrations to preserve and support existing records. Inspect the current revision and database state before upgrade; never stamp or downgrade to force a migration through.
- Implement features end-to-end: persistent data, backend validation and authorization, API contract, frontend integration, and tests. Do not ship a static/mock-only feature.
- Enforce permissions on the server; frontend route guards are not an authorization boundary.
- Do not disclose correct answers, private test cases, or unpublished/unauthorized exam content.
- Preserve historical published exams as immutable snapshots when questions change. If the current data model cannot guarantee this, identify and implement the smallest compatible extension with a migration and tests.
- Keep frontend API calls in the established API layer and follow existing router/store/component patterns.
- Keep frontend and backend validation/grading mirrors aligned where both exist.
- Never overwrite a user-maintained file wholesale if a focused edit can preserve its contents.

## Priority Order

Deliver incrementally in this order, following the full design document for detailed acceptance criteria:

- P0: question-bank foundations, hierarchical tags, multi-tag management, and Excel bulk import.
- P1: intelligent question selection, manual paper assembly, template-based one-click assembly, and paper snapshots.
- P2: exam scheduling, assigned students, class-specific links, exam codes, and administrator data sharing.
- P3: student practice, practice history, explanations, and wrong-answer collection.
- P4: essay questions, image layout, score export, and historical exam archiving.

Excel bulk import is a highest-priority, independently accepted module. Do not treat it as complete until its template, parsing/validation, preview or actionable error reporting, transactional persistence, permission checks, and meaningful tests satisfy the full design's criteria.

## Stage Completion Gate

For each stage or independently delivered module:

1. Apply and inspect required Alembic migrations without destructive database operations.
2. Verify backend imports and startup where environment permits.
3. Verify frontend typecheck, lint, tests, build, and page integration as relevant.
4. Run the corresponding API tests, including permission and invalid-input cases.
5. Exercise key user flows, including regressions to existing authentication and exam flows.
6. Fix discovered issues before claiming completion.
7. Update the relevant technical documentation and test results.
8. Report what is complete, what remains, test outcomes, and known blockers/limitations.

Never equate code written with a feature complete. If an environment dependency blocks a required test (for example, database service credentials), run all feasible checks and explicitly identify the blocked verification rather than implying success.

## Working Method

- Start from the current repository and inspect before editing. The workspace can contain extensive uncommitted work; preserve it.
- Form a file-level plan from actual gaps, then begin implementation after the review. Avoid duplicating existing functionality.
- Keep changes scoped to the current priority, but complete a feature vertically where feasible.
- Add focused tests at the layer where risk exists: migration/model, API authorization/contract, frontend utility/store/component, and workflow integration.
- Prefer additive, backward-compatible migrations and APIs. Document any unavoidable design deviation and why it better preserves compatibility and historical data.
- Keep `PROJECT_STRUCTURE.md` and the relevant phase documentation consistent with verified reality; do not document unverified behavior as implemented.
- **Always sync** `docs/系统功能与管理结构总览.md` when features, roles/permissions, menus/routes, core tables, or main workflows change: update the affected sections and append a row to that document’s revision table (date, Alembic head, summary). Do not ship a feature with only a phase implementation note while leaving the overview stale.

## Required Final Report

For each substantial stage, summarize:

- Architecture and existing capability relevant to the work.
- Files/modules changed and why.
- Database migration/revision status; never claim applied unless actually checked.
- API and key workflow test outcomes.
- Frontend checks and build outcomes.
- Remaining work, known limitations, and any environment-blocked checks.
- Confirmation that `docs/系统功能与管理结构总览.md` was updated (or explicitly “no overview change”).
