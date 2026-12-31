.PHONY: setup start demo test lint eval skills

setup:        ## install, start the database, create the tables
	uv sync --all-extras
	test -f .env || cp .env.example .env
	docker compose up -d --wait db
	uv run ragbase init

demo: setup   ## load the sample documents and ask one question
	uv run ragbase sync
	uv run ragbase search "how many days of leave do I get"

start:        ## API and MCP on http://localhost:8000
	uv run ragbase serve

test:
	uv run pytest -q

lint:
	uv run ruff check . && uv run ruff format --check . && uv run mypy src

eval:
	uv run ragbase eval samples/questions.yaml

skills:       ## after changing .agents/skills: copy them for Claude Code
	uv run python scripts/skills.py
