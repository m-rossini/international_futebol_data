# Run inside the API container (VS Code attach, or docker exec)
.DEFAULT_GOAL := help

.PHONY: help serve dev test test-cov mcp

##@ Help

help: ## list targets
	@awk 'BEGIN{FS=":.*?## "} /^##@ /{printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} /^[a-z][a-z-]*:.*?## /{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

##@ API (inside container)

serve: ## run API server
	uv run python football_stats/server.py --host 0.0.0.0 --port 7531

dev: ## run API server with reload
	uv run uvicorn football_stats.server:app --host 0.0.0.0 --port 7531 --reload

test: ## run pytest
	uv sync && PYTHONPATH=football_stats uv run pytest tests/ -v --color=yes

test-cov: ## run pytest with coverage
	uv sync && PYTHONPATH=football_stats uv run pytest tests/ -v --color=yes --cov=football_stats --cov-report=term-missing

mcp: ## run MCP server (stdio)
	uv run python football_stats/mcp_server.py --transport stdio
