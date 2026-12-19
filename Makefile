.PHONY: install lint typecheck test check

install:
	python -m pip install -e ".[dev]"

lint:
	ruff check . && ruff format --check .

typecheck:
	mypy src

test:
	pytest

check: lint typecheck test

.PHONY: db-up db-down test-integration
db-up:
	docker compose up -d --wait db

db-down:
	docker compose down

test-integration:
	@docker compose exec -T db psql -U pgswarm -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='pgswarm_test'" | grep -q 1 \
		|| docker compose exec -T db createdb -U pgswarm pgswarm_test
	PGSWARM_TEST_DATABASE_URL=postgresql://pgswarm:pgswarm@localhost:5433/pgswarm_test pytest

.PHONY: readme-results
readme-results:
	python scripts/update_readme_results.py
