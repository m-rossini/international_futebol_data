##@ Setup

.PHONY: install-hooks

install-hooks: ## install commit-time git hooks
	@echo "Installing git hooks…"
	@command -v pre-commit >/dev/null 2>&1 || (echo "Installing pre-commit…" && pip install pre-commit 2>/dev/null || uv tool install pre-commit 2>/dev/null || true)
	@if command -v pre-commit >/dev/null 2>&1; then \
		pre-commit install --hook-type pre-commit 2>/dev/null; \
		echo "  ✓ pre-commit hooks installed"; \
	else \
		echo "  ! pre-commit not available — install manually:"; \
		echo "    pip install pre-commit && pre-commit install"; \
	fi
	@echo "  (no pre-push hook — run 'make local-test' before pushing when you want it)"
