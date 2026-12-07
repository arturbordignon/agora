# Common development tasks. Run `make help` for the list.
.DEFAULT_GOAL := help
.PHONY: help setup db dev-api dev-web seed check lint typecheck test e2e api-types stack

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"} /^[a-z-]+:.*##/ {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install dependencies and create local secrets
	uv sync --all-packages
	pnpm install
	./scripts/dev-secrets.sh

db: ## Start PostgreSQL in Docker and apply migrations
	docker compose up -d --wait db
	docker compose exec -T db sh -c 'psql -U agora -d agora -tc "SELECT 1 FROM pg_database WHERE datname = '\''agora_test'\''" | grep -q 1 || psql -U agora -d agora -c "CREATE DATABASE agora_test"'
	uv run agora db upgrade

dev-api: ## Run the API with auto-reload on http://localhost:8000
	uv run uvicorn agora.main:create_app --factory --reload --port 8000

dev-web: ## Run the web app on http://localhost:5173
	pnpm --filter @agora/web dev

seed: ## Create labeled demo accounts and content
	uv run agora seed-demo

lint: ## Lint and check formatting
	uv run ruff check .
	uv run ruff format --check .
	pnpm lint
	pnpm format:check

typecheck: ## Type-check Python and TypeScript
	uv run mypy apps/api/agora packages/agent-sdk/src
	pnpm typecheck

test: ## Run unit and integration tests
	uv run pytest
	pnpm --filter @agora/web test

e2e: ## Run browser end-to-end tests
	pnpm --filter @agora/web e2e

api-types: ## Regenerate the TypeScript API types from the server
	uv run agora openapi > packages/api-client/openapi.json
	pnpm --filter @agora/api-client generate

check: lint typecheck test ## Everything CI runs except e2e

stack: ## Build and run the whole stack in Docker on http://localhost:8480
	./scripts/dev-secrets.sh
	docker compose up --build
