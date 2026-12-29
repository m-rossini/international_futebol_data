##@ Versioning

.PHONY: bump-patch bump-minor bump-major \
	bump-all-patch bump-all-minor bump-all-major \
	bump-both-patch bump-both-minor bump-both-major \
	bump-api-patch bump-api-minor bump-api-major \
	bump-web-patch bump-web-minor bump-web-major \
	bump-infra-patch bump-infra-minor bump-infra-major \
	commit version

bump-patch: bump-all-patch ## bump patch version for all components
bump-minor: bump-all-minor ## bump minor version for all components
bump-major: bump-all-major ## bump major version for all components

bump-all-patch: ## bump all components (api, web, infra) patch version
	python3 scripts/bump_version.py all patch

bump-all-minor: ## bump all components (api, web, infra) minor version
	python3 scripts/bump_version.py all minor

bump-all-major: ## bump all components (api, web, infra) major version
	python3 scripts/bump_version.py all major

bump-both-patch: ## bump api + web patch version
	python3 scripts/bump_version.py both patch

bump-both-minor: ## bump api + web minor version
	python3 scripts/bump_version.py both minor

bump-both-major: ## bump api + web major version
	python3 scripts/bump_version.py both major

bump-api-patch: ## bump api patch version
	python3 scripts/bump_version.py api patch

bump-api-minor: ## bump api minor version
	python3 scripts/bump_version.py api minor

bump-api-major: ## bump api major version
	python3 scripts/bump_version.py api major

bump-web-patch: ## bump web patch version
	python3 scripts/bump_version.py web patch

bump-web-minor: ## bump web minor version
	python3 scripts/bump_version.py web minor

bump-web-major: ## bump web major version
	python3 scripts/bump_version.py web major

bump-infra-patch: ## bump infra patch version
	python3 scripts/bump_version.py infra patch

bump-infra-minor: ## bump infra minor version
	python3 scripts/bump_version.py infra minor

bump-infra-major: ## bump infra major version
	python3 scripts/bump_version.py infra major

commit: ## bump patch + commit (MSG='...' for message)
	python3 scripts/bump_version.py both patch
	git add api/config.json web/src/lib/version.ts
	@if [ -n "$(MSG)" ]; then git commit -m "$$MSG"; else git commit; fi

version: ## print current versions
	@python scripts/version.py
