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

.PHONY: db-up db-down
db-up:
	docker compose up -d --wait db

db-down:
	docker compose down
