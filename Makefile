.PHONY: test check api web

test:
	cd backend && python -m pytest -q -x --tb=short

check:
	python scripts/check_data.py

api:
	cd backend && uvicorn app.main:app --reload --workers 1

web:
	cd frontend && npm run dev
