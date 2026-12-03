"""Register exam models for Alembic autogeneration, without modifying app startup."""
from pathlib import Path
path = Path(__file__).resolve().parent / "alembic" / "env.py"
source = path.read_text(encoding="utf-8")
old = "from app import models, question_models"
new = "from app import models, question_models, exam_models"
if new in source:
    print("Exam models already registered in alembic/env.py")
elif old in source:
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print("Exam models registered in alembic/env.py")
else:
    raise SystemExit("Unexpected alembic/env.py; please inspect manually. No changes made.")
