"""Validate and persist unified ParsedQuestion / ParsedDocument payloads."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .exam_models import Exam, ExamQuestion
from .models import User
from .paper_import_dto import (
    BankCommitIn,
    BankCommitResult,
    ExamCommitIn,
    ExamCommitResult,
    ImportFailureItem,
    ParsedDocument,
    ParsedQuestion,
)
from .question_import import annotate_duplicates, persist_question
from .question_import_parse import TITLE_PLACEHOLDER, content_fingerprint
from .question_models import Question, QuestionImportReview
from .question_routes import require_tags
from .question_schemas import QuestionIn


def annotate_document_duplicates(db: Session, document: ParsedDocument) -> ParsedDocument:
    payload = [q.model_dump() for q in document.questions]
    annotated = annotate_duplicates(db, payload)
    questions = [ParsedQuestion.model_validate(item) for item in annotated["questions"]]
    document.questions = questions
    document.duplicate_count = annotated["duplicate_count"]
    document.importable_count = annotated["importable_count"]
    return document


def _to_question_in(item: ParsedQuestion) -> QuestionIn:
    return QuestionIn.model_validate(
        {
            "question_code": item.question_code,
            "type": item.type,
            "title": item.title,
            "content": item.content,
            "difficulty": item.difficulty,
            "answer": item.answer,
            "explanation": item.explanation,
            "tag_ids": item.tag_ids,
            "programming": item.programming.model_dump() if item.programming else None,
        }
    )


def _ensure_unique_code(db: Session, code: str, suffix: str) -> str:
    if not db.scalars(select(Question.id).where(Question.question_code == code)).first():
        return code
    base = code[: max(1, 40 - len(suffix) - 1)]
    candidate = f"{base}-{suffix}"[:40]
    if db.scalars(select(Question.id).where(Question.question_code == candidate)).first():
        candidate = f"{base}-{suffix}{secrets_hex()}"[:40]
    return candidate


def secrets_hex() -> str:
    import secrets

    return secrets.token_hex(2).upper()


def commit_bank(db: Session, payload: BankCommitIn, admin: User) -> BankCommitResult:
    selected = [q for q in payload.questions if q.selected]
    if not selected:
        raise HTTPException(status_code=422, detail="请至少选择一道题目导入")

    created = 0
    skipped = 0
    failed = 0
    queued = 0
    failures: list[ImportFailureItem] = []

    try:
        for item in selected:
            digest = item.content_hash or content_fingerprint(
                question_type=item.type,
                title=item.title,
                content=item.content,
                answer=item.answer,
            )
            is_dup = item.is_duplicate and not item.force_import
            if payload.duplicate_strategy == "skip_duplicates" and is_dup:
                skipped += 1
                continue
            if payload.duplicate_strategy == "manual" and is_dup:
                db.add(
                    QuestionImportReview(
                        status="PENDING",
                        source_name=payload.source_name,
                        content_hash=digest,
                        duplicate_of_id=item.duplicate_of_id,
                        payload={
                            **item.model_dump(exclude={"warnings", "raw_text", "selected", "tag_hints"}),
                            "content_hash": digest,
                        },
                        created_by=admin.id,
                        created_at=datetime.now(timezone.utc),
                    )
                )
                queued += 1
                continue
            try:
                if not item.title.strip() or item.title.strip() == TITLE_PLACEHOLDER:
                    raise HTTPException(status_code=422, detail="标题待补充，请填写后再入库")
                validated = _to_question_in(item)
                require_tags(db, validated.tag_ids)
                clean = validated.model_dump()
                clean["question_code"] = _ensure_unique_code(db, clean["question_code"], "N")
                clean["content_hash"] = digest
                persist_question(db, clean, admin)
                created += 1
            except (ValidationError, HTTPException) as exc:
                failed += 1
                reason = (
                    "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
                    if isinstance(exc, ValidationError)
                    else str(getattr(exc, "detail", exc))
                )
                failures.append(
                    ImportFailureItem(
                        source_number=item.source_number,
                        question_code=item.question_code,
                        title=item.title[:80],
                        reason=reason,
                    )
                )
        if failed and created == 0 and queued == 0 and skipped == 0:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"message": "导入校验失败，未写入任何数据", "errors": [f.reason for f in failures]},
            )
        db.commit()
    except HTTPException:
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="题号冲突，整批导入已取消") from exc
    except Exception:
        db.rollback()
        raise

    return BankCommitResult(
        total=len(selected),
        created=created,
        skipped=skipped,
        failed=failed,
        queued_for_review=queued,
        failures=failures,
    )


def commit_exam(db: Session, payload: ExamCommitIn, admin: User) -> ExamCommitResult:
    """Create a DRAFT exam and link questions.

    Existing schema requires exam_questions.question_id → questions.id, so
    questions are always created or reused in the bank (sync_to_bank is
    informational / always-on for compatibility).
    """
    _ = payload.sync_to_bank  # documented always-on due to FK constraint
    selected = [q for q in payload.questions if q.selected]
    if not selected:
        raise HTTPException(status_code=422, detail="请至少选择一道题目导入试卷")

    title = (payload.paper.title or "导入试卷").strip()[:255]
    duration = payload.paper.duration_minutes or 60
    description = payload.paper.description
    if payload.paper.course:
        description = f"课程：{payload.paper.course}\n{description or ''}".strip()

    created_q = 0
    reused_q = 0
    linked = 0
    skipped = 0
    failed = 0
    failures: list[ImportFailureItem] = []
    links: list[tuple[int, int]] = []  # question_id, score

    try:
        exam = Exam(
            title=title,
            description=description,
            duration_minutes=duration,
            status="DRAFT",
            org_id=admin.org_id,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()

        for item in selected:
            digest = item.content_hash or content_fingerprint(
                question_type=item.type,
                title=item.title,
                content=item.content,
                answer=item.answer,
            )
            is_dup = bool(item.is_duplicate and item.duplicate_of_id and not item.force_import)

            if payload.duplicate_strategy == "skip_duplicates" and is_dup:
                skipped += 1
                continue

            question_id: int | None = None
            if payload.duplicate_strategy in {"skip_duplicates", "manual"} and is_dup and item.duplicate_of_id:
                # Reuse existing bank question for the paper link.
                question_id = item.duplicate_of_id
                reused_q += 1
            else:
                try:
                    if not item.title.strip() or item.title.strip() == TITLE_PLACEHOLDER:
                        raise HTTPException(status_code=422, detail="标题待补充，请填写后再入库")
                    validated = _to_question_in(item)
                    require_tags(db, validated.tag_ids)
                    clean = validated.model_dump()
                    clean["question_code"] = _ensure_unique_code(db, clean["question_code"], f"E{exam.id}")
                    clean["content_hash"] = digest
                    question = persist_question(db, clean, admin)
                    question_id = question.id
                    created_q += 1
                except (ValidationError, HTTPException) as exc:
                    failed += 1
                    reason = (
                        "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
                        if isinstance(exc, ValidationError)
                        else str(getattr(exc, "detail", exc))
                    )
                    failures.append(
                        ImportFailureItem(
                            source_number=item.source_number,
                            question_code=item.question_code,
                            title=item.title[:80],
                            reason=reason,
                        )
                    )
                    continue

            if question_id is None:
                continue
            links.append((question_id, max(1, int(item.score or 5))))

        if not links:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "没有可挂接到试卷的题目",
                    "errors": [f.reason for f in failures] or ["全部题目被跳过或校验失败"],
                },
            )

        # Deduplicate question_ids while preserving order (unique constraint).
        seen: set[int] = set()
        position = 0
        for question_id, score in links:
            if question_id in seen:
                skipped += 1
                continue
            seen.add(question_id)
            position += 1
            db.add(
                ExamQuestion(
                    exam_id=exam.id,
                    question_id=question_id,
                    position=position,
                    score=score,
                )
            )
            linked += 1

        db.commit()
        db.refresh(exam)
    except HTTPException:
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="试卷或题号冲突，整批已取消") from exc
    except Exception:
        db.rollback()
        raise

    return ExamCommitResult(
        exam_id=exam.id,
        exam_title=exam.title,
        total=len(selected),
        created_questions=created_q,
        reused_questions=reused_q,
        linked=linked,
        skipped=skipped,
        failed=failed,
        failures=failures,
    )
