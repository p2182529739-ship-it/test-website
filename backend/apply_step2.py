"""Install Phase 2 Step 2 routes into existing FastAPI app; idempotent."""
from pathlib import Path
import shutil
root = Path(__file__).resolve().parent
main = root / 'app' / 'main.py'
if not main.exists():
    raise SystemExit('Missing backend/app/main.py')
source = main.read_text(encoding='utf-8')
if 'from .question_routes import router as question_router' in source:
    print('Step 2 already installed; no changes')
else:
    old = 'from .routes import router'
    marker = 'app.include_router(router, prefix="/api")'
    if old not in source or marker not in source:
        raise SystemExit('Unexpected main.py layout; no changes made. Please share main.py.')
    shutil.copy2(main, main.with_name('main.py.step2.bak'))
    source = source.replace(old, old + '\nfrom .question_routes import router as question_router', 1)
    source = source.replace(marker, marker + '\napp.include_router(question_router, prefix="/api")', 1)
    main.write_text(source, encoding='utf-8')
    print('Step 2 router registered; original main.py backed up')
