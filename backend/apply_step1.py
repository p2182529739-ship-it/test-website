"""Safe local installer: run from backend with python apply_step1.py."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parent
req = root / "requirements.txt"
main = root / "app/main.py"
if not req.exists() or not main.exists():
    raise SystemExit("Run in existing Phase 1 backend directory")
original = main.read_text()
if "Base.metadata.create_all(bind=engine)" not in original and "# Database schema is managed by Alembic" not in original:
    raise SystemExit("Unexpected main.py layout; aborting without modifications")
if "alembic>=1.13,<2" not in req.read_text():
    with req.open("a") as f:
        f.write("\nalembic>=1.13,<2\n")
if "Base.metadata.create_all(bind=engine)" in original:
    shutil.copy2(main, main.with_suffix(".py.phase1.bak"))
    main.write_text(original.replace("Base.metadata.create_all(bind=engine)  # development only; use Alembic in production", "# Database schema is managed by Alembic; do not create tables on startup"))
print("Step 1 files installed. Inspect README_STEP1.md before stamping/migrating.")
