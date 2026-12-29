##@ API (dev container — attach VS Code)

.PHONY: api-build api-up api-down api-run api-shell api-logs api-test api-test-cov api-mcp

api-build: ## build development image
	$(DOCKER) build -f api/Dockerfile --target development -t $(IMG_API):dev api/

api-up: api-down ## start container (sleep, attach)
	$(DOCKER) run -d \
		--name futebol-api \
		--user $(CONTAINER_USER) \
		-p $(PORT_API):7531 \
		-p 5678:5678 \
		-e DATA_DIR=/data \
		-v $(CURDIR)/api:/app:z \
		-v $(DATA_VOLUME):/data:ro,z \
		--entrypoint /bin/sh \
		$(IMG_API):dev \
		-c "sleep infinity"
	@echo "futebol-api ready — attach VS Code"

api-down: ## stop & remove container
	$(DOCKER) stop futebol-api 2>/dev/null || true
	$(DOCKER) rm futebol-api 2>/dev/null || true

api-run: ## start server inside container
	$(DOCKER) exec -it futebol-api uv run python football_stats/server.py --host 0.0.0.0 --port 7531

api-shell: ## open shell inside container
	$(DOCKER) exec -it futebol-api /bin/sh

api-logs: ## tail container logs
	$(DOCKER) logs -f futebol-api

api-test: api-build ## run pytest (ephemeral)
	$(DOCKER) run --rm -t \
		--user $(CONTAINER_USER) \
		-e DATA_DIR=/data \
		-e FORCE_COLOR=1 \
		-v $(CURDIR)/api:/app:z \
		-v $(CURDIR)/releases:/app/releases:ro,z \
		-v $(DATA_VOLUME):/data:ro,z \
		$(IMG_API):dev \
		sh -c "uv sync && PYTHONPATH=football_stats uv run pytest tests/ -v --color=yes"

api-test-cov: api-build ## run pytest with coverage (ephemeral)
	$(DOCKER) run --rm -t \
		--user $(CONTAINER_USER) \
		-e DATA_DIR=/data \
		-e FORCE_COLOR=1 \
		-v $(CURDIR)/api:/app:z \
		-v $(CURDIR)/releases:/app/releases:ro,z \
		-v $(DATA_VOLUME):/data:ro,z \
		$(IMG_API):dev \
		sh -c "uv sync && PYTHONPATH=football_stats uv run pytest tests/ -v --color=yes --cov=football_stats --cov-report=term-missing"

api-mcp: api-build ## run MCP server via streamable HTTP (ephemeral, :7532/mcp, needs API running)
	$(DOCKER) run --rm -it \
		--user $(CONTAINER_USER) \
		-p 7532:7532 \
		$(ADD_HOST_FLAG) \
		-e API_BASE_URL=http://$(HOST_GATEWAY):7531 \
		-v $(CURDIR)/api:/app:z \
		-v $(CURDIR)/releases:/app/releases:ro,z \
		$(IMG_API):dev \
		uv run python football_stats/mcp_server.py --transport streamable-http --port 7532
