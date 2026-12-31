{% set kind_label = kind_label | default("service") %}
{% set dev_command = dev_command | default("python -m src.main") %}
{% set package_label = "Python" if kind_label == "service" else "Python " ~ kind_label %}
.PHONY: install{{ " dev" if dev_command }} test lint fmt format-check typecheck check build clean{% if has_docker %} docker-build{% endif %}

{% if kind_label == "CLI" %}

{% endif %}
POETRY ?= poetry
PY_CACHE_DIR ?= $(CURDIR)/.cache
POETRY_ENV = env -u VIRTUAL_ENV POETRY_VIRTUALENVS_IN_PROJECT=true POETRY_CACHE_DIR=$(PY_CACHE_DIR)/pypoetry PIP_CACHE_DIR=$(PY_CACHE_DIR)/pip $(POETRY)
POETRY_RUN = env -u VIRTUAL_ENV POETRY_VIRTUALENVS_IN_PROJECT=true POETRY_CACHE_DIR=$(PY_CACHE_DIR)/pypoetry PIP_CACHE_DIR=$(PY_CACHE_DIR)/pip $(POETRY) run
{% include "_shared/make_logging.mk.tpl" %}
{% if has_docker %}{% include "_shared/make_docker.mk.tpl" %}{% endif %}

install:
	@$(call log,Installing {{ package_label }} dependencies)
	@mkdir -p $(PY_CACHE_DIR)/pypoetry $(PY_CACHE_DIR)/pip
	@$(POETRY_ENV) install

{% if dev_command %}
dev: install
	@$(call log,Running Python {{ kind_label }})
	@$(POETRY_RUN) {{ dev_command }}

{% endif %}
test: install
	@$(call log,Running Python tests)
	@$(POETRY_RUN) python -m pytest

lint: install
	@$(call log,Running Ruff lint)
	@$(POETRY_RUN) ruff check .

fmt: install
	@$(call log,Formatting Python sources)
	@$(POETRY_RUN) ruff format .
	@$(POETRY_RUN) ruff check --fix .

format-check: install
	@$(call log,Checking Python formatting)
	@$(POETRY_RUN) ruff format --check .

typecheck: install
	@$(call log,Running mypy)
	@$(POETRY_RUN) mypy src

{% include "_shared/make_check.mk.tpl" %}

build: install
	@$(call log,Building {{ package_label }} package)
	@$(POETRY_ENV) build

clean:
	@$(call log,Cleaning Python build artifacts)
	@rm -rf build dist *.egg-info .pytest_cache .ruff_cache .mypy_cache
	@find . -type d -name __pycache__ -exec rm -rf {} +
