from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .db import get_db
from .models import User
from .schemas import RegisterRequest, LoginRequest, UserOut, TokenOut
from .security import hash_password, verify_password, create_access_token, current_user, require_admin

router = APIRouter()

@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(or_(User.username == data.username, User.email == data.email))):
        raise HTTPException(status_code=409, detail="Username or email already exists")
    user = User(username=data.username, email=data.email, password_hash=hash_password(data.password), role="student")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email already exists")
    db.refresh(user)
    return user

@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == data.username))
    if not user or not verify_password(data.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return TokenOut(access_token=create_access_token(user))

@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user

@router.get("/admin/overview")
def admin_overview(admin: User = Depends(require_admin)):
    return {"message": "Admin access granted", "username": admin.username}
