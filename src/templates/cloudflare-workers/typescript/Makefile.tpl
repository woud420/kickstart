.PHONY: install dev test typecheck check deploy lint fmt format-check

BUN ?= bun
BUN_TMPDIR ?= $(CURDIR)/.tmp
BUN_CACHE_DIR ?= $(CURDIR)/.cache/bun
BUN_ENV = TMPDIR=$(BUN_TMPDIR) XDG_CACHE_HOME=$(CURDIR)/.cache BUN_INSTALL_CACHE_DIR=$(BUN_CACHE_DIR)/install
{% include "_shared/make_logging.mk.tpl" %}

install:
	@$(call log,Installing Worker dependencies)
	@mkdir -p $(BUN_TMPDIR) $(BUN_CACHE_DIR)/install
	@$(BUN_ENV) $(BUN) install

dev:
	@$(call log,Starting Worker dev server)
	@$(BUN_ENV) $(BUN) run dev

test: install
	@$(call log,Running Worker tests)
	@$(BUN_ENV) $(BUN) run test

typecheck: install
	@$(call log,Running Worker typecheck)
	@$(BUN_ENV) $(BUN) run typecheck

lint: install
	@$(call log,Running Oxlint)
	@$(BUN_ENV) $(BUN) run lint

fmt: install
	@$(call log,Formatting TypeScript sources)
	@$(BUN_ENV) $(BUN) run format

format-check: install
	@$(call log,Checking TypeScript formatting)
	@$(BUN_ENV) $(BUN) run format:check

{% include "_shared/make_check.mk.tpl" %}

deploy:
	@$(call log,Deploying Worker)
	@$(BUN_ENV) $(BUN) run deploy
