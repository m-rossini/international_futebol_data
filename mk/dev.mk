##@ Dev (local network)
# Defaults come from mk/vars.mk (DEV_HOST); override with DEV_HOST=user@host.

.PHONY: dev-build dev-save dev-publish dev-release dev-deploy dev-down dev-provision

dev-build: build ## alias: build production images
dev-save: save ## alias: save images

dev-publish: HOST = $(DEV_HOST)
dev-publish: DEPLOY_DIR = $(DEV_DEPLOY_DIR)
dev-publish: COMPOSE_FILE = $(DEV_COMPOSE_FILE)
dev-publish: NGINX_SRC = nginx/conf.d/futebol-dev.conf
dev-publish: NGINX_DST = futebol-dev.conf
dev-publish: DOCKER_CMD = $(DEV_DOCKER)
dev-publish: COMPOSE_CMD = $(DEV_COMPOSE)
dev-publish: ENV_FILE = .env.dev
dev-publish: PRE_MKDIR = @ssh -t $(DEV_HOST) "sudo mkdir -p $(DEV_DEPLOY_DIR)/data $(DEV_DEPLOY_DIR)/nginx/conf.d $(DEV_DEPLOY_DIR)/tmp && sudo chown -R $(DEV_USER):$(DEV_USER) $(DEV_DEPLOY_DIR)"
dev-publish: POST_PUBLISH =
dev-publish: POST_DEPLOY =
dev-publish: publish-images ## publish images + compose + nginx + data to DEV_HOST

# Release/redeploy/down target-specific variables are set below.
dev-release: HOST = $(DEV_HOST)
dev-release: DEPLOY_DIR = $(DEV_DEPLOY_DIR)
dev-release: DOCKER_CMD = $(DEV_DOCKER)
dev-release: release-images ## load images on dev host via SSH

dev-deploy: HOST = $(DEV_HOST)
dev-deploy: DEPLOY_DIR = $(DEV_DEPLOY_DIR)
dev-deploy: COMPOSE_CMD = $(DEV_COMPOSE)
dev-deploy: POST_DEPLOY =
# Must match dev-publish: deploy-stack substitutes @RESOLVER@ in this file.
dev-deploy: NGINX_DST = futebol-dev.conf
dev-deploy: deploy-stack ## rolling restart on dev host

dev-down: HOST = $(DEV_HOST)
dev-down: DEPLOY_DIR = $(DEV_DEPLOY_DIR)
dev-down: COMPOSE_CMD = $(DEV_COMPOSE)
dev-down: stop-stack ## stop all services and remove volumes on dev host

dev-provision: build save dev-publish dev-release dev-deploy ## full pipeline: build → save → publish → release → deploy
	@echo "Dev provision complete"
