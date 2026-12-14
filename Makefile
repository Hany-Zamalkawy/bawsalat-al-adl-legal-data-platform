.PHONY: help lint test profile migrate seed dbt-build up down reset frontend-build

help:
	@echo "Mizan / Bawsalat Al-Adl — Engineering Commands"
	@echo "  make lint            Run Ruff static analysis on Python packages"
	@echo "  make test            Run full Pytest suite (Data + SCD2 + API)"
	@echo "  make profile         Print offline Datasets & SCD2 corpus summary"
	@echo "  make migrate         Apply additive PostgreSQL schema migrations"
	@echo "  make seed            Idempotently load JSONL seeds, Manshurat corpus & SCD2 chains"
	@echo "  make dbt-build       Run dbt build (staging -> intermediate -> marts + 25+ tests) in Docker"
	@echo "  make frontend-build  Build React Stitch RTL frontend production bundle"
	@echo "  make up              Start PostgreSQL/pgvector + FastAPI + React Nginx stack"
	@echo "  make down            Stop containers (keep database volume)"
	@echo "  make reset           Stop containers and wipe database volume"

lint:
	ruff check config.py models.py text_utils.py law_data_quality.py db_loader.py main.py pipeline api tests

test:
	pytest -v

profile:
	python -c "import json; from pipeline.corpus_analytics import profile_local_datasets; print(json.dumps(profile_local_datasets(), ensure_ascii=False, indent=2))"

migrate:
	python -m api.migrate

seed:
	python -m api.import_seed

dbt-build:
	docker compose --profile warehouse run --rm dbt

frontend-build:
	cd frontend && npm install && npm run build

up:
	docker compose up -d --build

down:
	docker compose down

reset:
	docker compose down -v
