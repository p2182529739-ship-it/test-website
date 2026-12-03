"""Auditable paper generation, templates, preview and history."""
from __future__ import annotations

import random
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .db import get_db
from .exam_models import Exam, ExamQuestion, PaperGeneration, PaperTemplate
from .models import User
from .question_models import Question, QuestionTag
from .security import require_admin

router = APIRouter(tags=["paper-generation"])
QUESTION_TYPES = (
    "SINGLE_CHOICE",
    "MULTIPLE_CHOICE",
    "TRUE_FALSE",
    "FILL_BLANK",
    "PROGRAMMING",
    "SHORT_ANSWER",
)
DIFFICULTIES = ("EASY", "MEDIUM", "HARD")


class DifficultyRatio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    easy: int = Field(default=0, ge=0, le=100)
    medium: int = Field(default=0, ge=0, le=100)
    hard: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def check_sum(self):
        total = self.easy + self.medium + self.hard
        if total not in {0, 100}:
            raise ValueError("difficulty_ratio must sum to 100, or all zeros to disable")
        return self


class GenerationRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(
        pattern="^(SINGLE_CHOICE|MULTIPLE_CHOICE|TRUE_FALSE|FILL_BLANK|PROGRAMMING|SHORT_ANSWER)$"
    )
    difficulty: str | None = Field(default=None, pattern="^(EASY|MEDIUM|HARD)$")
    count: int = Field(ge=1, le=500)
    score: int = Field(default=5, ge=1, le=1000)
    difficulty_ratio: DifficultyRatio | None = None

    @model_validator(mode="after")
    def check_ratio_vs_difficulty(self):
        if self.difficulty is not None and self.difficulty_ratio is not None:
            ratio = self.difficulty_ratio
            if ratio.easy + ratio.medium + ratio.hard > 0:
                raise ValueError("difficulty and difficulty_ratio cannot both be set")
        return self


class GeneratePaperIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rules: list[GenerationRule] = Field(default_factory=list, max_length=20)
    tag_ids: list[int] = Field(default_factory=list)
    tag_match: str = Field(default="any", pattern="^(any|all)$")
    stage_ids: list[int] = Field(default_factory=list)
    category_ids: list[int] = Field(default_factory=list)
    # Must fit PostgreSQL INTEGER (signed 32-bit); randbits(63) overflows and 500s.
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    template_id: int | None = Field(default=None, ge=1)
    preview: bool = False
    difficulty_ratio: DifficultyRatio | None = None


class PaperTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    rules: list[GenerationRule] = Field(min_length=1, max_length=20)
    tag_ids: list[int] = Field(default_factory=list)
    tag_match: str = Field(default="any", pattern="^(any|all)$")
    difficulty_ratio: DifficultyRatio | None = None
    is_default: bool = False


class PaperTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None
    rules: list
    tag_ids: list
    tag_match: str
    difficulty_ratio: dict | None
    is_default: bool
    created_by: int
    created_at: datetime
    updated_at: datetime


def allocate_ratio_counts(total: int, ratio: DifficultyRatio) -> dict[str, int]:
    weights = {"EASY": ratio.easy, "MEDIUM": ratio.medium, "HARD": ratio.hard}
    active = {key: value for key, value in weights.items() if value > 0}
    if not active:
        return {}
    raw = {key: total * value / 100 for key, value in active.items()}
    counts = {key: int(value) for key, value in raw.items()}
    remain = total - sum(counts.values())
    order = sorted(active.keys(), key=lambda key: (raw[key] - counts[key], active[key]), reverse=True)
    for key in order[:remain]:
        counts[key] += 1
    return counts


def expand_rules(rules: list[GenerationRule], global_ratio: DifficultyRatio | None) -> list[GenerationRule]:
    expanded: list[GenerationRule] = []
    for rule in rules:
        ratio = rule.difficulty_ratio
        if ratio is None or ratio.easy + ratio.medium + ratio.hard == 0:
            ratio = global_ratio
        if rule.difficulty is None and ratio is not None and ratio.easy + ratio.medium + ratio.hard == 100:
            counts = allocate_ratio_counts(rule.count, ratio)
            for difficulty, count in counts.items():
                if count <= 0:
                    continue
                expanded.append(GenerationRule(type=rule.type, difficulty=difficulty, count=count, score=rule.score))
        else:
            expanded.append(GenerationRule(type=rule.type, difficulty=rule.difficulty, count=rule.count, score=rule.score))
    return expanded


def validate_rules(rules: list[GenerationRule]) -> None:
    if not rules:
        raise HTTPException(status_code=422, detail="至少需要一条抽题规则")
    rule_keys = [(rule.type, rule.difficulty) for rule in rules]
    if len(set(rule_keys)) != len(rule_keys):
        raise HTTPException(status_code=422, detail="同一题型和难度组合只能配置一条规则，请合并数量或删除重复行")
    for question_type in {rule.type for rule in rules}:
        type_rules = [rule for rule in rules if rule.type == question_type]
        if len(type_rules) > 1 and any(rule.difficulty is None for rule in type_rules):
            raise HTTPException(
                status_code=422,
                detail="同一题型不能同时配置“不限难度”和具体难度规则",
            )


def select_questions(
    db: Session,
    *,
    exam_id: int,
    rules: list[GenerationRule],
    tag_ids: list[int],
    tag_match: str,
    seed: int,
    stage_ids: list[int] | None = None,
    category_ids: list[int] | None = None,
) -> tuple[list[tuple[Question, GenerationRule]], list[dict]]:
    from .category_routes import collect_descendant_category_ids
    from .question_models import QuestionCategory, QuestionStage
    from .stage_routes import collect_descendant_stage_ids

    rng = random.Random(seed)
    existing_ids = set(db.scalars(select(ExamQuestion.question_id).where(ExamQuestion.exam_id == exam_id)).all())
    selected: list[tuple[Question, GenerationRule]] = []
    shortages: list[dict] = []
    expanded_stages: set[int] = set()
    if stage_ids:
        for sid in stage_ids:
            expanded_stages.update(collect_descendant_stage_ids(db, sid))
    expanded_categories: set[int] = set()
    if category_ids:
        for cid in category_ids:
            expanded_categories.update(collect_descendant_category_ids(db, cid))

    for rule in rules:
        stmt = select(Question).where(Question.type == rule.type, Question.deleted_at.is_(None))
        if rule.difficulty:
            stmt = stmt.where(Question.difficulty == rule.difficulty)
        if tag_ids:
            selected_tags = set(tag_ids)
            tag_query = select(QuestionTag.question_id).where(QuestionTag.tag_id.in_(selected_tags))
            if tag_match == "all":
                tag_query = tag_query.group_by(QuestionTag.question_id).having(
                    func.count(QuestionTag.tag_id) == len(selected_tags)
                )
            stmt = stmt.where(Question.id.in_(tag_query))
        if expanded_stages:
            stage_query = select(QuestionStage.question_id).where(
                QuestionStage.stage_id.in_(expanded_stages)
            )
            stmt = stmt.where(Question.id.in_(stage_query))
        if expanded_categories:
            category_query = select(QuestionCategory.question_id).where(
                QuestionCategory.category_id.in_(expanded_categories)
            )
            stmt = stmt.where(Question.id.in_(category_query))
        candidates = [q for q in db.scalars(stmt.order_by(Question.id)).all() if q.id not in existing_ids]
        if len(candidates) < rule.count:
            shortages.append(
                {
                    "type": rule.type,
                    "difficulty": rule.difficulty,
                    "requested": rule.count,
                    "available": len(candidates),
                }
            )
            continue
        chosen = rng.sample(candidates, rule.count)
        selected.extend((question, rule) for question in chosen)
        existing_ids.update(question.id for question in chosen)
    return selected, shortages


def serialize_template(template: PaperTemplate) -> dict:
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "rules": template.rules,
        "tag_ids": template.tag_ids,
        "tag_match": template.tag_match,
        "difficulty_ratio": template.difficulty_ratio,
        "is_default": template.is_default,
        "created_by": template.created_by,
        "created_at": template.created_at,
        "updated_at": template.updated_at,
    }


def clear_default_templates(db: Session, exclude_id: int | None = None) -> None:
    stmt = update(PaperTemplate).where(PaperTemplate.is_default.is_(True))
    if exclude_id is not None:
        stmt = stmt.where(PaperTemplate.id != exclude_id)
    db.execute(stmt.values(is_default=False))


def resolve_generation_payload(db: Session, payload: GeneratePaperIn) -> tuple[list[GenerationRule], list[int], str, DifficultyRatio | None, int | None]:
    template = None
    if payload.template_id is not None:
        template = db.get(PaperTemplate, payload.template_id)
        if template is None:
            raise HTTPException(status_code=404, detail="Paper template not found")
    use_template_body = template is not None and not payload.rules
    rules = payload.rules
    tag_ids = payload.tag_ids
    tag_match = payload.tag_match
    ratio = payload.difficulty_ratio
    if template is not None:
        if use_template_body:
            rules = [GenerationRule.model_validate(item) for item in template.rules]
            tag_ids = list(template.tag_ids or [])
            tag_match = template.tag_match
            if ratio is None and template.difficulty_ratio:
                ratio = DifficultyRatio.model_validate(template.difficulty_ratio)
        elif ratio is None and template.difficulty_ratio:
            ratio = DifficultyRatio.model_validate(template.difficulty_ratio)
    expanded = expand_rules(rules, ratio)
    validate_rules(expanded)
    return expanded, tag_ids, tag_match, ratio, template.id if template else None


@router.get("/paper-templates", response_model=list[PaperTemplateOut])
def list_paper_templates(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rows = db.scalars(
        select(PaperTemplate).order_by(PaperTemplate.is_default.desc(), PaperTemplate.id.desc())
    ).all()
    return [serialize_template(row) for row in rows]


@router.post("/paper-templates", response_model=PaperTemplateOut, status_code=201)
def create_paper_template(
    payload: PaperTemplateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    validate_rules(expand_rules(payload.rules, payload.difficulty_ratio))
    if payload.is_default:
        clear_default_templates(db)
    now = datetime.now(timezone.utc)
    template = PaperTemplate(
        name=payload.name.strip(),
        description=payload.description,
        rules=[rule.model_dump() for rule in payload.rules],
        tag_ids=sorted(set(payload.tag_ids)),
        tag_match=payload.tag_match,
        difficulty_ratio=payload.difficulty_ratio.model_dump() if payload.difficulty_ratio else None,
        is_default=payload.is_default,
        created_by=admin.id,
        created_at=now,
        updated_at=now,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return serialize_template(template)


@router.put("/paper-templates/{template_id}", response_model=PaperTemplateOut)
def update_paper_template(
    template_id: int,
    payload: PaperTemplateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    template = db.get(PaperTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Paper template not found")
    validate_rules(expand_rules(payload.rules, payload.difficulty_ratio))
    if payload.is_default:
        clear_default_templates(db, exclude_id=template.id)
    template.name = payload.name.strip()
    template.description = payload.description
    template.rules = [rule.model_dump() for rule in payload.rules]
    template.tag_ids = sorted(set(payload.tag_ids))
    template.tag_match = payload.tag_match
    template.difficulty_ratio = payload.difficulty_ratio.model_dump() if payload.difficulty_ratio else None
    template.is_default = payload.is_default
    template.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(template)
    return serialize_template(template)


@router.post("/paper-templates/{template_id}/copy", response_model=PaperTemplateOut, status_code=201)
def copy_paper_template(
    template_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    template = db.get(PaperTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Paper template not found")
    now = datetime.now(timezone.utc)
    clone = PaperTemplate(
        name=f"{template.name}（副本）",
        description=template.description,
        rules=list(template.rules or []),
        tag_ids=list(template.tag_ids or []),
        tag_match=template.tag_match,
        difficulty_ratio=dict(template.difficulty_ratio) if template.difficulty_ratio else None,
        is_default=False,
        created_by=admin.id,
        created_at=now,
        updated_at=now,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return serialize_template(clone)


@router.delete("/paper-templates/{template_id}", status_code=204)
def delete_paper_template(
    template_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    template = db.get(PaperTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Paper template not found")
    db.delete(template)
    db.commit()


@router.get("/exams/{exam_id}/generations")
def list_paper_generations(
    exam_id: int,
    preview_only: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    stmt = select(PaperGeneration).where(PaperGeneration.exam_id == exam_id).order_by(PaperGeneration.id.desc())
    if preview_only is not None:
        stmt = stmt.where(PaperGeneration.preview_only.is_(preview_only))
    rows = db.scalars(stmt.limit(100)).all()
    return [
        {
            "id": row.id,
            "exam_id": row.exam_id,
            "created_by": row.created_by,
            "seed": row.seed,
            "rules": row.rules,
            "tag_ids": row.tag_ids,
            "tag_match": row.tag_match,
            "generated_question_ids": row.generated_question_ids,
            "template_id": row.template_id,
            "preview_only": row.preview_only,
            "created_at": row.created_at,
            "generated_count": len(row.generated_question_ids or []),
        }
        for row in rows
    ]


@router.post("/exams/{exam_id}/generate")
def generate_paper(
    exam_id: int,
    payload: GeneratePaperIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft exams can be generated")

    rules, tag_ids, tag_match, _ratio, template_id = resolve_generation_payload(db, payload)
    seed = payload.seed if payload.seed is not None else secrets.randbelow(2**31)
    selected, shortages = select_questions(
        db,
        exam_id=exam_id,
        rules=rules,
        tag_ids=tag_ids,
        tag_match=tag_match,
        seed=seed,
        stage_ids=list(payload.stage_ids or []),
        category_ids=list(payload.category_ids or []),
    )
    if shortages:
        raise HTTPException(status_code=409, detail={"message": "题库数量不足，未生成试卷", "shortages": shortages})

    preview_items = [
        {
            "question_id": question.id,
            "question_code": question.question_code,
            "type": question.type,
            "title": question.title,
            "difficulty": question.difficulty,
            "score": rule.score,
        }
        for question, rule in selected
    ]
    total_score = sum(rule.score for _, rule in selected)

    if payload.preview:
        db.add(
            PaperGeneration(
                exam_id=exam_id,
                created_by=admin.id,
                seed=seed,
                rules=[rule.model_dump() for rule in rules],
                tag_ids=sorted(set(tag_ids)),
                tag_match=tag_match,
                generated_question_ids=[question.id for question, _ in selected],
                template_id=template_id,
                preview_only=True,
            )
        )
        db.commit()
        return {
            "exam_id": exam_id,
            "seed": seed,
            "preview": True,
            "generated_count": len(selected),
            "question_ids": [question.id for question, _ in selected],
            "items": preview_items,
            "total_score": total_score,
            "expanded_rules": [rule.model_dump() for rule in rules],
            "template_id": template_id,
        }

    start_position = (
        db.scalar(select(func.coalesce(func.max(ExamQuestion.position), 0)).where(ExamQuestion.exam_id == exam_id)) or 0
    )
    try:
        for position, (question, rule) in enumerate(selected, start=start_position + 1):
            db.add(ExamQuestion(exam_id=exam_id, question_id=question.id, position=position, score=rule.score))
        db.add(
            PaperGeneration(
                exam_id=exam_id,
                created_by=admin.id,
                seed=seed,
                rules=[rule.model_dump() for rule in rules],
                tag_ids=sorted(set(tag_ids)),
                tag_match=tag_match,
                generated_question_ids=[question.id for question, _ in selected],
                template_id=template_id,
                preview_only=False,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "exam_id": exam_id,
        "seed": seed,
        "preview": False,
        "generated_count": len(selected),
        "question_ids": [question.id for question, _ in selected],
        "items": preview_items,
        "total_score": total_score,
        "expanded_rules": [rule.model_dump() for rule in rules],
        "template_id": template_id,
    }
