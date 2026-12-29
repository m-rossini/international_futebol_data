.DEFAULT_GOAL := help

.PHONY: help serve dev build lint test flags

##@ Help

help: ## list targets
	@awk 'BEGIN{FS=":.*?## "} /^##@ /{printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} /^[a-z][a-z-]*:.*?## /{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

##@ Web (inside container)

serve: ## run Next.js dev server
	pnpm next dev --port 3000 --hostname 0.0.0.0

dev: serve ## alias: serve

build: flags ## build production bundle
	pnpm next build

flags: ## download flag SVGs
	node bin/download-flags.mjs

lint: ## run eslint
	pnpm eslint .

test: ## run vitest
	pnpm vitest run
