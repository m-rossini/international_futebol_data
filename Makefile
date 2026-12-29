.DEFAULT_GOAL := help

# ── Modules ───────────────────────────────────────────
include mk/vars.mk
include mk/local.mk
include mk/hooks.mk
include mk/api.mk
include mk/web.mk
include mk/deploy.mk
include mk/dev.mk
include mk/prod.mk
include mk/version.mk

# ═══════════════════════════════════════════════════════
#  Help
# ═══════════════════════════════════════════════════════
##@ Help

.PHONY: help

help: ## list targets and current settings
	@awk 'BEGIN{FS=":.*?## "} /^##@ /{printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} /^[a-z][a-z-]*:.*?## /{printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "  DOCKER=$(DOCKER)  COMPOSE=$(COMPOSE)"
	@echo "  DEV_HOST=$(DEV_HOST)  PROD_HOST=$(PROD_HOST)  PART=$(PART)"
