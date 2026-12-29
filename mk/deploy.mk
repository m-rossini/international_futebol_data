# Remote runtime selection is delegated to scripts/container-runtime.sh, which
# auto-detects docker (WSL, Debian) or podman (Fedora) on the target host.
# Set DOCKER_CMD / COMPOSE_CMD (or the DEV_* / PROD_* variables) to override.
REMOTE_RUNTIME = CONTAINER_RUNTIME='$(DOCKER_CMD)' bash scripts/container-runtime.sh
REMOTE_COMPOSE = CONTAINER_COMPOSE='$(COMPOSE_CMD)' bash scripts/container-runtime.sh compose

##@ Shared (env-agnostic, always local)

.PHONY: build save publish-images release-images deploy-stack stop-stack

build: ## build production images (slim, no dev tools)
	@echo "Building production images…"
	$(DOCKER) build -f api/Dockerfile --build-context releases=./releases --build-context infra=./infra --target production -t $(IMG_API_PROD) api/
	$(DOCKER) build -f web/Dockerfile --target production -t $(IMG_WEB_PROD) web/ \
		--build-arg NEXT_PUBLIC_OBS_PROVIDER=openobserve \
		--build-arg NEXT_PUBLIC_OBS_ENDPOINT= \
		--build-arg NEXT_PUBLIC_OBS_ORG=default \
		--build-arg NEXT_PUBLIC_OBS_STREAM=web_events \
		--build-arg OBS_BASIC_AUTH=$${OBS_BASIC_AUTH:-YWRtaW5AZnV0ZWJvbC5sb2NhbDpGdXRlYm9sQDEyMw==}
	@echo "Production images built:"
	@$(DOCKER) images --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}" | grep -E "$(IMG_API_PROD)|$(IMG_WEB_PROD)"

save: ## save images to tarballs in /tmp/futebol-vps/
	@echo "Saving images to $(STAGING)/…"
	@mkdir -p $(STAGING)
	$(DOCKER) save $(IMG_API_PROD) -o $(STAGING)/api.tar
	$(DOCKER) save $(IMG_WEB_PROD) -o $(STAGING)/web.tar
	@echo "Saved:"
	@ls -lh $(STAGING)/*.tar

publish-images: ## publish images, compose, nginx and data to HOST
	@test -n "$(HOST)" || (echo "ERROR: HOST is not set." && exit 1)
	@test -f "$(STAGING)/api.tar" || ($(MAKE) save)
	@echo "Publishing to $(HOST):$(DEPLOY_DIR)…"
	$(PRE_MKDIR)
	cat $(STAGING)/api.tar | ssh $(HOST) "cat > $(DEPLOY_DIR)/tmp/api.tar"
	cat $(STAGING)/web.tar | ssh $(HOST) "cat > $(DEPLOY_DIR)/tmp/web.tar"
	cat $(COMPOSE_FILE) | ssh $(HOST) "cat > $(DEPLOY_DIR)/docker-compose.yml"
	cat $(ENV_FILE) | ssh $(HOST) "cat > $(DEPLOY_DIR)/.env"
	cat $(NGINX_SRC) | ssh $(HOST) "cat > $(DEPLOY_DIR)/nginx/conf.d/$(NGINX_DST)"
	ssh $(HOST) "mkdir -p $(DEPLOY_DIR)/compose"
	cat compose/shared.yml | ssh $(HOST) "cat > $(DEPLOY_DIR)/compose/shared.yml"
	@echo "Publishing scripts and dashboards…"
	tar czf - scripts dashboards | ssh $(HOST) "cd $(DEPLOY_DIR) && tar xzf -"
	$(POST_PUBLISH)
	@echo "Compressing data…"
	@tar czf $(STAGING)/data.tar.gz -C "$(DATA_VOLUME)" .
	cat $(STAGING)/data.tar.gz | ssh $(HOST) "cat > $(DEPLOY_DIR)/tmp/data.tar.gz"
	@echo "Published images, compose, nginx, env, scripts, dashboards, and data to $(HOST)"

release-images: ## load published images on HOST via SSH
	@test -n "$(HOST)" || (echo "ERROR: HOST is not set." && exit 1)
	@echo "Loading images on $(HOST)…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && $(REMOTE_RUNTIME) load tmp/api.tar tmp/web.tar"
	@echo "Images loaded"

deploy-stack: ## rolling restart on HOST
	@test -n "$(HOST)" || (echo "ERROR: HOST is not set." && exit 1)
	@echo "Deploying on $(HOST)…"
	@echo "  1/5 Stopping old containers…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && $(REMOTE_COMPOSE) stop api mcp web openobserve 2>/dev/null || true"
	@echo "  2/5 Decompressing data…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && mkdir -p data && tar xzf tmp/data.tar.gz -C data/ 2>/dev/null || true"
	@echo "  3/5 Starting containers…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && $(REMOTE_COMPOSE) up -d --no-deps --force-recreate api mcp web openobserve"
	@echo "  4/5 Substituting nginx DNS resolver…"
	@# The compose network now exists, so the container DNS server can be read
	@# from the running containers. Podman's resolver is the network gateway,
	@# which differs from Docker's 127.0.0.11 and is not stable enough to
	@# hardcode, so it is discovered here rather than baked into the config.
	ssh $(HOST) "cd $(DEPLOY_DIR) && bash scripts/set-nginx-resolver.sh $(NGINX_DST)"
	@echo "  5/5 Starting nginx…"
	@# Started last so it resolves the freshly assigned upstream addresses.
	ssh $(HOST) "cd $(DEPLOY_DIR) && $(REMOTE_COMPOSE) up -d --no-deps --force-recreate nginx"
	$(POST_DEPLOY)
	@echo "  Initializing observability…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && bash scripts/init-observability.sh 2>&1 || true"
	@echo "  Verifying…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && $(REMOTE_COMPOSE) ps"
	ssh $(HOST) "rm -rf $(DEPLOY_DIR)/tmp"
	@echo "Deploy complete"

stop-stack: ## stop all services and remove volumes on HOST
	@test -n "$(HOST)" || (echo "ERROR: HOST is not set." && exit 1)
	@echo "Bringing down all services on $(HOST)…"
	ssh $(HOST) "cd $(DEPLOY_DIR) && $(REMOTE_COMPOSE) down -v 2>/dev/null || true"
	@echo "Services stopped"
