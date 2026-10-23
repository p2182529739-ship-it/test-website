import getpass
from sqlalchemy import select
from app.db import SessionLocal, Base, engine
from app.models import User
from app.security import hash_password

Base.metadata.create_all(bind=engine)
username = input("Admin username: ").strip()
email = input("Admin email: ").strip()
password = getpass.getpass("Admin password (at least 8 characters): ")
if len(password) < 8 or not username or not email:
    raise SystemExit("Invalid username, email or password")
with SessionLocal() as db:
    if db.scalar(select(User).where((User.username == username) | (User.email == email))):
        raise SystemExit("Username or email already exists")
    db.add(User(username=username, email=email, password_hash=hash_password(password), role="admin"))
    db.commit()
print("Admin created")
