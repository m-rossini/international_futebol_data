##@ Web (dev container — attach VS Code)

.PHONY: web-flags web-build web-up web-down web-run web-shell web-logs web-test web-test-cov

web-flags: ## download flag SVGs
	cd web && pnpm exec node bin/download-flags.mjs

web-build: ## build development image
	$(DOCKER) build --target development -t $(IMG_WEB):dev web/

web-up: web-down ## start container (sleep, attach)
	$(DOCKER) run -d \
		--name futebol-web \
		--user $(CONTAINER_USER) \
		-p $(PORT_WEB):3000 \
		-v $(CURDIR)/web:/app:z \
		-v /app/node_modules \
		--entrypoint /bin/sh \
		$(IMG_WEB):dev \
		-c "sleep infinity"
	@echo "futebol-web ready — attach VS Code"

web-down: ## stop & remove container
	$(DOCKER) stop futebol-web 2>/dev/null || true
	$(DOCKER) rm futebol-web 2>/dev/null || true

web-run: ## start dev server inside container
	$(DOCKER) exec -it futebol-web pnpm dev --port 3000 --hostname 0.0.0.0

web-shell: ## open shell inside container
	$(DOCKER) exec -it futebol-web /bin/sh

web-logs: ## tail container logs
	$(DOCKER) logs -f futebol-web

web-test: web-build ## run vitest + lint (ephemeral)
	$(DOCKER) run --rm -t \
		--user $(CONTAINER_USER) \
		-v $(CURDIR)/web:/app:z \
		-v /app/node_modules \
		$(IMG_WEB):dev \
		sh -c "pnpm test && pnpm lint"

web-test-cov: web-build ## run vitest with coverage (ephemeral)
	$(DOCKER) run --rm -t \
		--user $(CONTAINER_USER) \
		-v $(CURDIR)/web:/app:z \
		-v /app/node_modules \
		$(IMG_WEB):dev \
		sh -c "pnpm vitest run --coverage"
