"""Question bank API. Auth required for reading; admin required for writes and solutions."""
import random

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .db import get_db
from .models import User
from .question_import_parse import content_fingerprint
from .category_routes import collect_descendant_category_ids, require_categories
from .question_models import (
    ExamCategory,
    LearningStage,
    ProgrammingProblem,
    Question,
    QuestionCategory,
    QuestionStage,
    QuestionTag,
    Tag,
    TestCase,
)
from .question_schemas import (QuestionIn, QuestionPatch, QuestionPublic, QuestionAdmin, Page, TagIn, TagOut)
from .recycle_routes import BatchFailure, BatchIdsIn, BatchResult, soft_delete_question
from .security import current_user, require_admin
from .stage_routes import collect_descendant_stage_ids, require_stages

router = APIRouter(tags=['question-bank'])

def get_question(db: Session, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None or question.deleted_at is not None:
        raise HTTPException(status_code=404, detail='Question not found')
    return question

def require_tags(db: Session, ids: list[int]) -> None:
    if not ids:
        return
    tags = db.scalars(select(Tag).where(Tag.id.in_(ids))).all()
    found = {tag.id for tag in tags}
    if found != set(ids):
        raise HTTPException(status_code=422, detail='One or more tag_ids do not exist')
    inactive = [tag.full_path or tag.name for tag in tags if not tag.is_active]
    if inactive:
        raise HTTPException(status_code=422, detail=f'One or more tags are inactive: {", ".join(inactive)}')


def ensure_sibling_name_available(db: Session, name: str, parent_id: int | None, exclude_id: int | None = None) -> None:
    stmt = select(Tag.id).where(Tag.name == name)
    stmt = stmt.where(Tag.parent_id.is_(None) if parent_id is None else Tag.parent_id == parent_id)
    if exclude_id is not None:
        stmt = stmt.where(Tag.id != exclude_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise HTTPException(status_code=409, detail='A sibling tag with this name already exists')


def set_tag_path(tag: Tag, parent: Tag | None) -> None:
    tag.parent_id = parent.id if parent else None
    tag.depth = (parent.depth + 1) if parent else 0
    tag.full_path = f'{parent.full_path or parent.name} / {tag.name.strip()}' if parent else tag.name.strip()


def sync_descendant_paths(db: Session, tag_id: int) -> None:
    descendants = db.scalars(select(Tag).where(Tag.parent_id == tag_id).order_by(Tag.id)).all()
    parent = db.get(Tag, tag_id)
    if not parent:
        return
    for child in descendants:
        child.depth = parent.depth + 1
        child.full_path = f'{parent.full_path or parent.name} / {child.name}'
        db.flush()
        sync_descendant_paths(db, child.id)

def serialize_question(db: Session, q: Question, admin: bool) -> dict:
    tags = db.scalars(select(Tag).join(QuestionTag, Tag.id == QuestionTag.tag_id).where(QuestionTag.question_id == q.id).order_by(Tag.id)).all()
    stages = db.scalars(
        select(LearningStage)
        .join(QuestionStage, LearningStage.id == QuestionStage.stage_id)
        .where(QuestionStage.question_id == q.id)
        .order_by(LearningStage.sort_order, LearningStage.id)
    ).all()
    categories = db.scalars(
        select(ExamCategory)
        .join(QuestionCategory, ExamCategory.id == QuestionCategory.category_id)
        .where(QuestionCategory.question_id == q.id)
        .order_by(ExamCategory.sort_order, ExamCategory.id)
    ).all()
    data = {'id': q.id, 'question_code': q.question_code, 'type': q.type,
            'title': q.title, 'content': q.content, 'difficulty': q.difficulty,
            'created_at': q.created_at, 'tags': tags, 'stages': stages,
            'categories': categories, 'programming': None}
    if q.type == 'PROGRAMMING':
        p = db.scalar(select(ProgrammingProblem).where(ProgrammingProblem.question_id == q.id))
        if p:
            config = {'id': p.id, 'allowed_languages': p.allowed_languages,
                      'time_limit_ms': p.time_limit_ms, 'memory_limit_kb': p.memory_limit_kb}
            cases = db.scalars(select(TestCase).where(TestCase.programming_problem_id == p.id).order_by(TestCase.id)).all()
            config['test_cases'] = [{'id': c.id, 'input_data': c.input_data,
                                     'expected_output': c.expected_output, 'is_public': c.is_public,
                                     'score': c.score} for c in cases if admin or c.is_public]
            data['programming'] = config
    if admin:
        data.update(
            answer=q.answer,
            explanation=q.explanation,
            created_by=q.created_by,
            qa_rubrics=q.qa_rubrics,
        )
    return data

@router.post('/tags', response_model=TagOut, status_code=201)
def create_tag(payload: TagIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail='Tag name cannot be blank')
    parent = db.get(Tag, payload.parent_id) if payload.parent_id else None
    if payload.parent_id and parent is None:
        raise HTTPException(status_code=422, detail='Parent tag does not exist')
    ensure_sibling_name_available(db, name, payload.parent_id)
    tag = Tag(name=name, category=payload.category, sort_order=payload.sort_order, is_active=payload.is_active)
    set_tag_path(tag, parent)
    db.add(tag)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='A sibling tag with this name already exists')
    db.refresh(tag)
    return tag

@router.get('/tags', response_model=list[TagOut])
def list_tags(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Tag).order_by(Tag.sort_order, Tag.id)).all()

@router.put('/tags/{tag_id}', response_model=TagOut)
def update_tag(tag_id: int, payload: TagIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(status_code=404, detail='Tag not found')
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail='Tag name cannot be blank')
    parent = db.get(Tag, payload.parent_id) if payload.parent_id else None
    if payload.parent_id and parent is None:
        raise HTTPException(status_code=422, detail='Parent tag does not exist')
    if parent and parent.id == tag.id:
        raise HTTPException(status_code=422, detail='A tag cannot be its own parent')
    ancestor = parent
    while ancestor:
        if ancestor.id == tag.id:
            raise HTTPException(status_code=422, detail='Moving the tag would create a hierarchy cycle')
        ancestor = db.get(Tag, ancestor.parent_id) if ancestor.parent_id else None
    name = payload.name.strip()
    ensure_sibling_name_available(db, name, payload.parent_id, exclude_id=tag.id)
    tag.name, tag.category = name, payload.category
    tag.sort_order, tag.is_active = payload.sort_order, payload.is_active
    set_tag_path(tag, parent)
    db.flush()
    sync_descendant_paths(db, tag.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='A sibling tag with this name already exists')
    db.refresh(tag)
    return tag

@router.delete('/tags/{tag_id}', status_code=204)
def delete_tag(tag_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(status_code=404, detail='Tag not found')
    child_count = db.scalar(select(func.count()).select_from(Tag).where(Tag.parent_id == tag_id)) or 0
    question_count = db.scalar(select(func.count()).select_from(QuestionTag).where(QuestionTag.tag_id == tag_id)) or 0
    if child_count or question_count:
        raise HTTPException(
            status_code=409,
            detail=f'Tag is in use by {question_count} question(s) and {child_count} child tag(s)',
        )
    db.delete(tag)
    db.commit()

@router.post('/questions', response_model=QuestionAdmin, status_code=201)
def create_question(payload: QuestionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    require_tags(db, payload.tag_ids)
    require_stages(db, payload.stage_ids)
    require_categories(db, payload.category_ids)
    q = Question(
        question_code=payload.question_code,
        type=payload.type,
        title=payload.title,
        content=payload.content,
        difficulty=payload.difficulty,
        answer=payload.answer,
        explanation=payload.explanation,
        qa_rubrics=(
            [item.model_dump() for item in payload.qa_rubrics]
            if payload.qa_rubrics
            else None
        ),
        content_hash=content_fingerprint(
            question_type=payload.type,
            title=payload.title,
            content=payload.content,
            answer=payload.answer,
        ),
        created_by=admin.id,
    )
    db.add(q)
    try:
        db.flush()
        db.add_all([QuestionTag(question_id=q.id, tag_id=tid) for tid in payload.tag_ids])
        db.add_all([QuestionStage(question_id=q.id, stage_id=sid) for sid in payload.stage_ids])
        db.add_all(
            [QuestionCategory(question_id=q.id, category_id=cid) for cid in payload.category_ids]
        )
        if payload.programming:
            p = ProgrammingProblem(question_id=q.id, allowed_languages=payload.programming.allowed_languages,
                                   time_limit_ms=payload.programming.time_limit_ms,
                                   memory_limit_kb=payload.programming.memory_limit_kb)
            db.add(p)
            db.flush()
            db.add_all([TestCase(programming_problem_id=p.id, **tc.model_dump()) for tc in payload.programming.test_cases])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Question code already exists or invalid reference')
    db.refresh(q)
    return serialize_question(db, q, True)

@router.get('/questions', response_model=Page)
def list_questions(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                   type: str | None = None, difficulty: str | None = None, tag_id: int | None = Query(None, ge=1),
                   tag_ids: str | None = Query(default=None), tag_match: str = Query("any", pattern="^(any|all)$"),
                   stage_id: int | None = Query(None, ge=1),
                   stage_ids: str | None = Query(default=None),
                   category_id: int | None = Query(None, ge=1),
                   category_ids: str | None = Query(default=None),
                   keyword: str | None = Query(None, max_length=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Question).where(Question.deleted_at.is_(None))
    if type:
        stmt = stmt.where(Question.type == type)
    if difficulty:
        stmt = stmt.where(Question.difficulty == difficulty)
    if keyword:
        stmt = stmt.where(or_(Question.title.ilike(f'%{keyword}%'), Question.content.ilike(f'%{keyword}%'), Question.question_code.ilike(f'%{keyword}%')))
    try:
        selected_tags = {int(value) for value in (tag_ids or "").split(",") if value.strip()}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="tag_ids must be comma-separated integers") from exc
    if tag_id:
        selected_tags.add(tag_id)
    if selected_tags:
        tag_query = select(QuestionTag.question_id).where(QuestionTag.tag_id.in_(selected_tags))
        if tag_match == "all":
            tag_query = tag_query.group_by(QuestionTag.question_id).having(func.count(QuestionTag.tag_id) == len(selected_tags))
        stmt = stmt.where(Question.id.in_(tag_query))
    try:
        selected_stages = {int(value) for value in (stage_ids or "").split(",") if value.strip()}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="stage_ids must be comma-separated integers") from exc
    if stage_id:
        selected_stages.add(stage_id)
    if selected_stages:
        expanded: set[int] = set()
        for sid in selected_stages:
            expanded.update(collect_descendant_stage_ids(db, sid))
        stage_query = select(QuestionStage.question_id).where(QuestionStage.stage_id.in_(expanded))
        stmt = stmt.where(Question.id.in_(stage_query))
    try:
        selected_categories = {int(value) for value in (category_ids or "").split(",") if value.strip()}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="category_ids must be comma-separated integers") from exc
    if category_id:
        selected_categories.add(category_id)
    if selected_categories:
        expanded_cats: set[int] = set()
        for cid in selected_categories:
            expanded_cats.update(collect_descendant_category_ids(db, cid))
        category_query = select(QuestionCategory.question_id).where(
            QuestionCategory.category_id.in_(expanded_cats)
        )
        stmt = stmt.where(Question.id.in_(category_query))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    admin = user.role == 'admin'
    if admin:
        rows = db.scalars(
            stmt.order_by(Question.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
    else:
        # Student bank: shuffle deterministically by user so order is not id-sorted,
        # while pagination remains stable across pages for the same filter set.
        all_ids = list(db.scalars(stmt.with_only_columns(Question.id).order_by(Question.id)).all())
        random.Random(user.id).shuffle(all_ids)
        start = (page - 1) * page_size
        page_ids = all_ids[start : start + page_size]
        if not page_ids:
            rows = []
        else:
            fetched = {
                q.id: q
                for q in db.scalars(select(Question).where(Question.id.in_(page_ids))).all()
            }
            rows = [fetched[qid] for qid in page_ids if qid in fetched]
    return {'items': [serialize_question(db, q, admin) for q in rows], 'total': total,
            'page': page, 'page_size': page_size}

@router.get('/questions/{question_id}', response_model=QuestionAdmin | QuestionPublic)
def question_detail(question_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return serialize_question(db, get_question(db, question_id), user.role == 'admin')

@router.put('/questions/{question_id}', response_model=QuestionAdmin)
def update_question(question_id: int, payload: QuestionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = get_question(db, question_id)
    require_tags(db, payload.tag_ids)
    require_stages(db, payload.stage_ids)
    require_categories(db, payload.category_ids)
    for name in ('question_code', 'type', 'title', 'content', 'difficulty', 'answer', 'explanation'):
        setattr(q, name, getattr(payload, name))
    q.qa_rubrics = (
        [item.model_dump() for item in payload.qa_rubrics] if payload.qa_rubrics else None
    )
    q.content_hash = content_fingerprint(
        question_type=q.type,
        title=q.title,
        content=q.content,
        answer=q.answer,
    )
    db.query(QuestionTag).filter(QuestionTag.question_id == q.id).delete(synchronize_session=False)
    db.add_all([QuestionTag(question_id=q.id, tag_id=tid) for tid in payload.tag_ids])
    db.query(QuestionStage).filter(QuestionStage.question_id == q.id).delete(synchronize_session=False)
    db.add_all([QuestionStage(question_id=q.id, stage_id=sid) for sid in payload.stage_ids])
    db.query(QuestionCategory).filter(QuestionCategory.question_id == q.id).delete(
        synchronize_session=False
    )
    db.add_all(
        [QuestionCategory(question_id=q.id, category_id=cid) for cid in payload.category_ids]
    )
    p = db.scalar(select(ProgrammingProblem).where(ProgrammingProblem.question_id == q.id))
    if p:
        db.delete(p)
        db.flush()
    try:
        if payload.programming:
            p = ProgrammingProblem(question_id=q.id, allowed_languages=payload.programming.allowed_languages,
                                   time_limit_ms=payload.programming.time_limit_ms,
                                   memory_limit_kb=payload.programming.memory_limit_kb)
            db.add(p)
            db.flush()
            db.add_all([TestCase(programming_problem_id=p.id, **tc.model_dump()) for tc in payload.programming.test_cases])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Question code already exists or invalid reference')
    db.refresh(q)
    return serialize_question(db, q, True)

@router.patch('/questions/{question_id}', response_model=QuestionAdmin)
def patch_question(question_id: int, payload: QuestionPatch, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    q = get_question(db, question_id)
    provided = payload.model_fields_set
    # Validate the resulting full question, not only the submitted fragment.
    current_tag_ids = list(db.scalars(select(QuestionTag.tag_id).where(QuestionTag.question_id == q.id)).all())
    current_stage_ids = list(
        db.scalars(select(QuestionStage.stage_id).where(QuestionStage.question_id == q.id)).all()
    )
    current_category_ids = list(
        db.scalars(
            select(QuestionCategory.category_id).where(QuestionCategory.question_id == q.id)
        ).all()
    )
    old_programming = None
    p = db.scalar(select(ProgrammingProblem).where(ProgrammingProblem.question_id == q.id))
    if p:
        cases = db.scalars(select(TestCase).where(TestCase.programming_problem_id == p.id).order_by(TestCase.id)).all()
        old_programming = {
            'allowed_languages': p.allowed_languages,
            'time_limit_ms': p.time_limit_ms,
            'memory_limit_kb': p.memory_limit_kb,
            'test_cases': [{'input_data': c.input_data, 'expected_output': c.expected_output,
                            'is_public': c.is_public, 'score': c.score} for c in cases],
        }
    merged = {
        'question_code': q.question_code, 'type': q.type, 'title': q.title,
        'content': q.content, 'difficulty': q.difficulty, 'answer': q.answer,
        'explanation': q.explanation, 'tag_ids': current_tag_ids,
        'stage_ids': current_stage_ids,
        'category_ids': current_category_ids,
        'programming': old_programming,
        'qa_rubrics': q.qa_rubrics,
    }
    merged.update(payload.model_dump(exclude_unset=True))
    # Pydantic raises 422 via FastAPI only for input parsing; validate merged state explicitly.
    from pydantic import ValidationError
    try:
        validated = QuestionIn.model_validate(merged)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_context=False, include_input=False))
    if 'tag_ids' in provided:
        require_tags(db, validated.tag_ids)
    if 'stage_ids' in provided:
        require_stages(db, validated.stage_ids)
    if 'category_ids' in provided:
        require_categories(db, validated.category_ids)
    for name in ('question_code', 'type', 'title', 'content', 'difficulty', 'answer', 'explanation'):
        if name in provided:
            setattr(q, name, getattr(validated, name))
    if 'qa_rubrics' in provided or 'type' in provided:
        q.qa_rubrics = (
            [item.model_dump() for item in validated.qa_rubrics]
            if validated.qa_rubrics
            else None
        )
    q.content_hash = content_fingerprint(
        question_type=q.type,
        title=q.title,
        content=q.content,
        answer=q.answer,
    )
    if 'tag_ids' in provided:
        db.query(QuestionTag).filter(QuestionTag.question_id == q.id).delete(synchronize_session=False)
        db.add_all([QuestionTag(question_id=q.id, tag_id=tid) for tid in validated.tag_ids])
    if 'stage_ids' in provided:
        db.query(QuestionStage).filter(QuestionStage.question_id == q.id).delete(synchronize_session=False)
        db.add_all([QuestionStage(question_id=q.id, stage_id=sid) for sid in validated.stage_ids])
    if 'category_ids' in provided:
        db.query(QuestionCategory).filter(QuestionCategory.question_id == q.id).delete(
            synchronize_session=False
        )
        db.add_all(
            [QuestionCategory(question_id=q.id, category_id=cid) for cid in validated.category_ids]
        )
    if 'programming' in provided or 'type' in provided:
        # Preserve programming configuration unless explicitly changed or type changed.
        if p:
            db.delete(p)
            db.flush()
        if validated.programming:
            config = validated.programming
            replacement = ProgrammingProblem(question_id=q.id, allowed_languages=config.allowed_languages,
                                             time_limit_ms=config.time_limit_ms,
                                             memory_limit_kb=config.memory_limit_kb)
            db.add(replacement)
            db.flush()
            db.add_all([TestCase(programming_problem_id=replacement.id, **tc.model_dump()) for tc in config.test_cases])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Question code already exists or invalid reference')
    db.refresh(q)
    return serialize_question(db, q, True)

@router.post('/questions/batch-delete', response_model=BatchResult)
def batch_delete_questions(
    payload: BatchIdsIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Soft-delete many questions; referenced ones are skipped with failure details."""
    if not payload.ids:
        raise HTTPException(status_code=422, detail='ids required')
    if len(payload.ids) > 100:
        raise HTTPException(status_code=422, detail='At most 100 items per batch')

    succeeded: list[int] = []
    failed: list[BatchFailure] = []
    for question_id in payload.ids:
        try:
            with db.begin_nested():
                q = get_question(db, question_id)
                soft_delete_question(db, q, admin, commit=False)
            succeeded.append(question_id)
        except HTTPException as exc:
            failed.append(BatchFailure(id=question_id, item_type='question', detail=str(exc.detail)))
    db.commit()
    return BatchResult(succeeded=succeeded, failed=failed)


@router.delete('/questions/{question_id}', status_code=204)
def delete_question(question_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Soft-delete: move the question into the recycle bin (blocked when referenced)."""
    q = get_question(db, question_id)
    soft_delete_question(db, q, admin)
