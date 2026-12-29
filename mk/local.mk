##@ Local (this machine)

.PHONY: local-up local-down local-test local-test-cov

local-up: ## start api + web + nginx locally
	$(COMPOSE) up -d --build api mcp web openobserve
	bash scripts/set-nginx-resolver.sh futebol-local.conf
	$(COMPOSE) up -d --build nginx

local-down: ## stop all local containers
	$(COMPOSE) down

local-test: ## run api + web test suites
	$(MAKE) api-test
	$(MAKE) web-test

local-test-cov: ## run api + web test suites with coverage
	$(MAKE) api-test-cov
	$(MAKE) web-test-cov
