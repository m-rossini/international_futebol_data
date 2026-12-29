##@ Prod (remote VPS — requires PROD_HOST=user@host)

.PHONY: prod-build prod-save prod-publish prod-release prod-deploy prod-down prod-provision prod-certbot-init prod-certbot-renew

prod-build: build ## alias: build production images
prod-save: save ## alias: save images

prod-publish: HOST = $(PROD_HOST)
prod-publish: DEPLOY_DIR = $(PROD_DEPLOY_DIR)
prod-publish: COMPOSE_FILE = $(PROD_COMPOSE_FILE)
prod-publish: NGINX_SRC = nginx/conf.d/futebol-prod.conf
prod-publish: NGINX_DST = futebol-prod.conf
prod-publish: DOCKER_CMD = $(PROD_DOCKER)
prod-publish: COMPOSE_CMD = $(PROD_COMPOSE)
prod-publish: ENV_FILE = .env.prod
prod-publish: PRE_MKDIR = @ssh $(PROD_HOST) "mkdir -p $(PROD_DEPLOY_DIR)/data $(PROD_DEPLOY_DIR)/nginx/conf.d $(PROD_DEPLOY_DIR)/tmp"
prod-publish: POST_PUBLISH = @ssh $(PROD_HOST) "test -f $(PROD_DEPLOY_DIR)/nginx/conf.d/futebol-prod-init.conf || echo 'server { listen 80; server_name _; location /.well-known/acme-challenge/ { root /var/www/certbot; } location / { return 200 \"ok\"; } }' > $(PROD_DEPLOY_DIR)/nginx/conf.d/futebol-prod-init.conf"
prod-publish: POST_DEPLOY = @ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && test -f nginx/conf.d/futebol-prod.conf && $(REMOTE_RUNTIME) exec futebol-nginx test -f /etc/letsencrypt/live/futebol.$(DOMAIN)/fullchain.pem && cp nginx/conf.d/futebol-prod.conf nginx/conf.d/futebol-prod-init.conf && $(REMOTE_RUNTIME) exec futebol-nginx nginx -s reload" || true
prod-publish: publish-images ## publish images + compose + nginx + data to PROD_HOST

# Release/redeploy/down target-specific variables are set below.
prod-release: HOST = $(PROD_HOST)
prod-release: DEPLOY_DIR = $(PROD_DEPLOY_DIR)
prod-release: DOCKER_CMD = $(PROD_DOCKER)
prod-release: release-images ## load images on prod host via SSH

prod-deploy: HOST = $(PROD_HOST)
prod-deploy: DEPLOY_DIR = $(PROD_DEPLOY_DIR)
prod-deploy: COMPOSE_CMD = $(PROD_COMPOSE)
prod-deploy: POST_DEPLOY = @ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && test -f nginx/conf.d/futebol-prod.conf && $(REMOTE_RUNTIME) exec futebol-nginx test -f /etc/letsencrypt/live/futebol.$(DOMAIN)/fullchain.pem && cp nginx/conf.d/futebol-prod.conf nginx/conf.d/futebol-prod-init.conf && $(REMOTE_RUNTIME) exec futebol-nginx nginx -s reload" || true
# Must match prod-publish: deploy-stack substitutes @RESOLVER@ in this file.
prod-deploy: NGINX_DST = futebol-prod.conf
prod-deploy: deploy-stack ## rolling restart on prod host

prod-down: HOST = $(PROD_HOST)
prod-down: DEPLOY_DIR = $(PROD_DEPLOY_DIR)
prod-down: COMPOSE_CMD = $(PROD_COMPOSE)
prod-down: stop-stack ## stop all services and remove volumes on prod host

prod-provision: build save prod-publish prod-release prod-deploy ## full pipeline: build → save → publish → release → deploy
	@echo "Full prod provision complete (run: make prod-certbot-init for SSL)"

prod-certbot-init: ## generate initial SSL certificates (first time only)
	@test -n "$(PROD_HOST)" || (echo "ERROR: PROD_HOST is not set." && exit 1)
	@test -f "$(STAGING)/api.tar" || ($(MAKE) save)
	@echo "=== Step 1: Starting nginx with HTTP-only config ==="
	ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && $(REMOTE_COMPOSE) up -d --no-deps nginx"
	@echo "=== Step 2: Generating SSL certificates ==="
	ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && $(REMOTE_COMPOSE) --profile renewal run --rm --entrypoint certbot certbot certonly --webroot -w /var/www/certbot \
		-d futebol.$(DOMAIN) \
		-d futebol-observe.$(DOMAIN) \
		-d futebol-mcp.$(DOMAIN) \
		--email admin@$(DOMAIN) \
		--agree-tos \
		--no-eff-email"
	@echo "=== Step 3: Switching to HTTPS config ==="
	ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && cp nginx/conf.d/futebol-prod.conf nginx/conf.d/futebol-prod-init.conf"
	ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && $(REMOTE_COMPOSE) restart nginx"
	@echo "=== SSL setup complete ==="

prod-certbot-renew: ## force SSL certificate renewal
	@test -n "$(PROD_HOST)" || (echo "ERROR: PROD_HOST is not set." && exit 1)
	@echo "Renewing SSL certificates on $(PROD_HOST)…"
	ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && $(REMOTE_COMPOSE) --profile renewal run --rm --entrypoint certbot certbot renew"
	ssh $(PROD_HOST) "cd $(PROD_DEPLOY_DIR) && $(REMOTE_COMPOSE) restart nginx"
	@echo "SSL certificates renewed"
