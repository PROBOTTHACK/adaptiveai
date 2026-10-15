.PHONY: test check verify api web

# Backend + frontend unit tests (quiet). Windows without Make: .venv\Scripts\python scripts\test_all.py --quick
test:
	python scripts/test_all.py --quick

check:
	python scripts/check_data.py

# Everything: backend tests, data check, frontend tests, production build.
verify:
	python scripts/test_all.py

api:
	cd backend && uvicorn app.main:app --reload --workers 1

web:
	cd frontend && npm run dev
