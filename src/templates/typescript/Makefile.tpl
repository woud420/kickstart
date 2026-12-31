{% set kind_label = kind_label | default("service") %}
{% set dev_command = dev_command | default("run dev") %}
{% set package_label = "TypeScript" if kind_label == "service" else "TypeScript " ~ kind_label %}
.PHONY: install{{ " dev" if dev_command }} test typecheck check build run lint fmt format-check{% if has_docker %} docker-build{% endif %}

{% if kind_label == "CLI" %}

{% endif %}
BUN ?= bun
BUN_TMPDIR ?= $(CURDIR)/.tmp
BUN_CACHE_DIR ?= $(CURDIR)/.cache/bun
BUN_ENV = TMPDIR=$(BUN_TMPDIR) XDG_CACHE_HOME=$(CURDIR)/.cache BUN_INSTALL_CACHE_DIR=$(BUN_CACHE_DIR)/install
{% include "_shared/make_logging.mk.tpl" %}
{% if has_docker %}{% include "_shared/make_docker.mk.tpl" %}{% endif %}

install:
	@$(call log,Installing {{ package_label }} dependencies)
	@mkdir -p $(BUN_TMPDIR) $(BUN_CACHE_DIR)/install
	@$(BUN_ENV) $(BUN) install

{% if dev_command %}
dev:{{ " install" if kind_label != "service" }}
	@$(call log,{{ "Starting TypeScript dev server" if kind_label == "service" else "Running " ~ package_label }})
	@$(BUN_ENV) $(BUN) {{ dev_command }}

{% endif %}
test: install
	@$(call log,Running TypeScript tests)
	@$(BUN_ENV) $(BUN) run test

typecheck: install
	@$(call log,Running TypeScript typecheck)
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

build: install
	@$(call log,Building TypeScript {{ kind_label }})
	@$(BUN_ENV) $(BUN) run build

run: build
	@$(call log,Running {{ "built " if kind_label != "service" }}TypeScript {{ kind_label }})
	@$(BUN_ENV) $(BUN) start
{% if kind_label == "service" %}

{% endif %}
