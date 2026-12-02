{% if not local_only %}
ENV ?= dev
{% endif %}
{% if uses_kubernetes %}
KUSTOMIZE ?= kubectl kustomize
{% endif %}
{% if not local_only %}
TERRAFORM ?= terraform
{% endif %}
{% if uses_bun_turbo %}
BUN ?= bun
{% endif %}
{% include "_shared/make_logging.mk.tpl" %}

# Contained projects, found each time make runs: every directory matching the
# manifest's child_manifest_globs, minus nested systems. Name a subset with
# CHILDREN=services/api, or run only this root's own checks with CHILDREN=
CHILD_MANIFESTS = $(wildcard {{ child_manifest_globs | join(" ") }})
NESTED_SYSTEMS = $(if $(CHILD_MANIFESTS),$(shell grep -l '"kind": "system"' $(CHILD_MANIFESTS)))
CHILDREN ?= $(patsubst %/.kickstart/scaffold.json,%,$(filter-out $(NESTED_SYSTEMS),$(CHILD_MANIFESTS)))

.PHONY: install dev test typecheck check build children compose-up compose-down{% if not local_only %} tf-init tf-plan tf-validate{% endif %} docs-check{% if uses_kubernetes %} k8s-render{% endif %}{% if uses_cloudflare_workers %} cf-worker-notes{% endif %}

install:
	@$(call log,Installing contained projects: $(or $(strip $(CHILDREN)),none))
	@for child in $(CHILDREN); do $(MAKE) -C "$$child" install || exit $$?; done

dev:
	@$(call log,Showing system dev note)
	@echo "Start leaf projects from their own directories. This root does not run mixed-language services."

test: docs-check
	@$(call log,Testing contained projects: $(or $(strip $(CHILDREN)),none))
	@for child in $(CHILDREN); do $(MAKE) -C "$$child" test || exit $$?; done

typecheck: docs-check

check: docs-check
	@$(call log,Checking contained projects: $(or $(strip $(CHILDREN)),none))
	@for child in $(CHILDREN); do $(MAKE) -C "$$child" check || exit $$?; done

# Only children whose manifest lifecycle declares build have one to run.
build:
	@$(call log,Building contained projects: $(or $(strip $(CHILDREN)),none))
	@for child in $(CHILDREN); do \
		if grep -q '"build":' "$$child/.kickstart/scaffold.json"; then \
			$(MAKE) -C "$$child" build || exit $$?; \
		else \
			echo "$$child declares no build; skipping."; \
		fi; \
	done

children:
	@for child in $(CHILDREN); do echo "$$child"; done

compose-up:
	@$(call log,Starting compose stack)
	@docker compose -f infra/docker/docker-compose.yml up --build

compose-down:
	@$(call log,Stopping compose stack)
	@docker compose -f infra/docker/docker-compose.yml down

{% if not local_only %}
{% if uses_kubernetes %}
k8s-render:
	@$(call log,Rendering Kubernetes manifests)
	@$(KUSTOMIZE) infra/k8s/overlays/$(ENV)
{% endif %}

{% if uses_cloudflare_workers %}
cf-worker-notes:
	@$(call log,Checking Cloudflare Worker notes)
	@test -f infra/cloudflare/workers/README.md
	@test -f infra/cloudflare/workers/wrangler.example.toml
{% endif %}

tf-init:
	@$(call log,Initializing Terraform)
	@cd infra/terraform/env/$(ENV) && $(TERRAFORM) init

tf-plan:
	@$(call log,Planning Terraform)
	@cd infra/terraform/env/$(ENV) && $(TERRAFORM) plan -var-file=terraform.tfvars.example

tf-validate:
	@$(call log,Validating Terraform)
	@cd infra/terraform/env/$(ENV) && $(TERRAFORM) validate

{% endif %}
docs-check:
	@$(call log,Checking system docs)
	@test -f AGENTS.md
	@test -f .kickstart/scaffold.json
	@test -f docs/architecture/README.md
	@test -f docs/contracts/README.md
	@test -f docs/operations/README.md
	@test -f docs/decisions/0001-stack-profile.md
	@test -f docs/agents/recommended-agents.md
	@test -f docs/knowledge/README.md
{% if uses_cloudflare_workers %}
	@test -f infra/cloudflare/workers/README.md
{% endif %}
	@test -f knowledge/README.md
{% if uses_bun_turbo %}
	@test -f package.json
	@test -f turbo.json
{% endif %}
