"""Create initial accounts: admin 'china' and student 'test'.

Passwords are supplied via environment variables so plaintext credentials are
never written into this source file:

    ADMIN_PASSWORD=... STUDENT_PASSWORD=... python scripts/create_initial_accounts.py

Passwords are hashed with Argon2id (pwdlib PasswordHash.recommended) before
being written to the database. Plaintext passwords never touch the database.
"""

import os
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.security import hash_password

ACCOUNTS = [
    {
        "username": "china",
        "email": "china@example.com",
        "env": "ADMIN_PASSWORD",
        "role": "admin",
    },
    {
        "username": "test",
        "email": "test@example.com",
        "env": "STUDENT_PASSWORD",
        "role": "student",
    },
]


def main() -> None:
    missing = [a["env"] for a in ACCOUNTS if not os.environ.get(a["env"])]
    if missing:
        sys.exit(f"missing environment variable(s): {', '.join(missing)}")

    with SessionLocal() as db:
        for account in ACCOUNTS:
            existing = db.scalar(
                select(User).where(
                    (User.username == account["username"])
                    | (User.email == account["email"])
                )
            )
            if existing:
                print(
                    f"skip {account['username']}: already exists "
                    f"(role={existing.role}, id={existing.id})"
                )
                continue

            db.add(
                User(
                    username=account["username"],
                    email=account["email"],
                    password_hash=hash_password(os.environ[account["env"]]),
                    role=account["role"],
                    is_active=True,
                )
            )
            db.commit()
            print(f"created {account['username']} ({account['role']})")

    print("done")


if __name__ == "__main__":
    main()
