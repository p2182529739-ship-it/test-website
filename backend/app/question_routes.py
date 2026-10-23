"""Question bank API. Auth required for reading; admin required for writes and solutions."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .db import get_db
from .models import User
from .question_models import Question, QuestionTag, Tag, ProgrammingProblem, TestCase
from .question_schemas import (QuestionIn, QuestionPatch, QuestionPublic, QuestionAdmin, Page, TagIn, TagOut)
from .security import current_user, require_admin

router = APIRouter(tags=['question-bank'])

def get_question(db: Session, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail='Question not found')
    return question

def require_tags(db: Session, ids: list[int]) -> None:
    if not ids:
        return
    found = set(db.scalars(select(Tag.id).where(Tag.id.in_(ids))).all())
    if found != set(ids):
        raise HTTPException(status_code=422, detail='One or more tag_ids do not exist')

def serialize_question(db: Session, q: Question, admin: bool) -> dict:
    tags = db.scalars(select(Tag).join(QuestionTag, Tag.id == QuestionTag.tag_id).where(QuestionTag.question_id == q.id).order_by(Tag.id)).all()
    data = {'id': q.id, 'question_code': q.question_code, 'type': q.type,
            'title': q.title, 'content': q.content, 'difficulty': q.difficulty,
            'created_at': q.created_at, 'tags': tags, 'programming': None}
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
        data.update(answer=q.answer, explanation=q.explanation, created_by=q.created_by)
    return data

@router.post('/tags', response_model=TagOut, status_code=201)
def create_tag(payload: TagIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail='Tag name cannot be blank')
    tag = Tag(name=name, category=payload.category)
    db.add(tag)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Tag name already exists')
    db.refresh(tag)
    return tag

@router.get('/tags', response_model=list[TagOut])
def list_tags(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Tag).order_by(Tag.id)).all()

@router.put('/tags/{tag_id}', response_model=TagOut)
def update_tag(tag_id: int, payload: TagIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(status_code=404, detail='Tag not found')
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail='Tag name cannot be blank')
    tag.name, tag.category = payload.name.strip(), payload.category
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Tag name already exists')
    db.refresh(tag)
    return tag

@router.delete('/tags/{tag_id}', status_code=204)
def delete_tag(tag_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(status_code=404, detail='Tag not found')
    db.delete(tag)
    db.commit()

@router.post('/questions', response_model=QuestionAdmin, status_code=201)
def create_question(payload: QuestionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    require_tags(db, payload.tag_ids)
    q = Question(question_code=payload.question_code, type=payload.type, title=payload.title,
                 content=payload.content, difficulty=payload.difficulty, answer=payload.answer,
                 explanation=payload.explanation, created_by=admin.id)
    db.add(q)
    try:
        db.flush()
        db.add_all([QuestionTag(question_id=q.id, tag_id=tid) for tid in payload.tag_ids])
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
                   keyword: str | None = Query(None, max_length=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Question)
    if type:
        stmt = stmt.where(Question.type == type)
    if difficulty:
        stmt = stmt.where(Question.difficulty == difficulty)
    if keyword:
        stmt = stmt.where(or_(Question.title.ilike(f'%{keyword}%'), Question.content.ilike(f'%{keyword}%'), Question.question_code.ilike(f'%{keyword}%')))
    if tag_id:
        stmt = stmt.where(Question.id.in_(select(QuestionTag.question_id).where(QuestionTag.tag_id == tag_id)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Question.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    admin = user.role == 'admin'
    return {'items': [serialize_question(db, q, admin) for q in rows], 'total': total,
            'page': page, 'page_size': page_size}

@router.get('/questions/{question_id}', response_model=QuestionAdmin | QuestionPublic)
def question_detail(question_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return serialize_question(db, get_question(db, question_id), user.role == 'admin')

@router.put('/questions/{question_id}', response_model=QuestionAdmin)
def update_question(question_id: int, payload: QuestionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = get_question(db, question_id)
    require_tags(db, payload.tag_ids)
    for name in ('question_code', 'type', 'title', 'content', 'difficulty', 'answer', 'explanation'):
        setattr(q, name, getattr(payload, name))
    db.query(QuestionTag).filter(QuestionTag.question_id == q.id).delete(synchronize_session=False)
    db.add_all([QuestionTag(question_id=q.id, tag_id=tid) for tid in payload.tag_ids])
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
        'programming': old_programming,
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
    for name in ('question_code', 'type', 'title', 'content', 'difficulty', 'answer', 'explanation'):
        if name in provided:
            setattr(q, name, getattr(validated, name))
    if 'tag_ids' in provided:
        db.query(QuestionTag).filter(QuestionTag.question_id == q.id).delete(synchronize_session=False)
        db.add_all([QuestionTag(question_id=q.id, tag_id=tid) for tid in validated.tag_ids])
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

@router.delete('/questions/{question_id}', status_code=204)
def delete_question(question_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = get_question(db, question_id)
    db.delete(q)
    db.commit()
