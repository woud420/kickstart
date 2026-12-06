# ADR 0001: Application Workspace Stack

## Status

Accepted for initial scaffold.

## Context

This workspace starts from a polyglot application shape: Python, Rust, TypeScript, C++, and Go for services, Python and Rust for package/CLI tooling, {% if local_only %}and Docker for local parity{% else %}Docker for local parity, and Terraform for provider resources{% endif %}.

Generated directories separate deployable `apps/`, service runtimes, automation `tools/`, durable `knowledge/`, and shared infrastructure.
{% if uses_bun_turbo %}
The selected workspace tooling uses Bun for package/runtime workflow and Turbo for task orchestration. TypeScript packages live under `packages/` with shared config in `config/`.
{% endif %}

{% if uses_kubernetes and uses_cloudflare_workers -%}
The scaffold targets {{ cloud_label }} with Kubernetes manifests for long-running services and Cloudflare Workers for edge runtime paths. Runtime artifact commands use {{ artifact_label }}.
{% elif uses_kubernetes -%}
The scaffold targets {{ cloud_label }} and uses {{ artifact_label }} for Kubernetes packaging.
{% elif local_only -%}
The scaffold runs on the local machine with Docker Compose only. Choosing where the system runs beyond that, and adding the infrastructure it needs, is left to the project.
{% else -%}
The scaffold targets {{ cloud_label }} and uses {{ artifact_label }} for Cloudflare Worker runtime notes and deploy intent.
{% endif -%}
{% if include_cloudflare or uses_cloudflare_workers %}
Cloudflare support covers DNS, Workers, routes, tunnels, and access-policy scaffolding when those resources are part of the selected profile.
{% endif %}

## Decision

- Use Docker Compose to run contained projects together locally; each project adds its own service to it.
- Leave data stores and caches to the contained projects that need them.
{% if not local_only -%}
- Use Terraform environment folders for provider-specific infrastructure.
{% endif -%}
{% if uses_kubernetes -%}
- Use Kubernetes manifests for runtime deployment.
{% endif -%}
{% if uses_cloudflare_workers -%}
- Use Cloudflare Worker notes and Wrangler examples for edge runtime deployment.
{% endif %}

Knowledge artifacts live in Markdown-first docs so they can be read directly, opened as an Obsidian vault{% if include_obsidian %}, and linked into Obsidian{% endif %}{% if include_backstage %}, while `catalog-info.yaml` makes the workspace discoverable in Backstage{% endif %}.

## Consequences

{% if local_only -%}
- Service teams get a Compose file to add their services to; it declares none until they do.
- Generated projects start with review paths for data modeling, security, architecture, and external interface mapping.
- Choosing where the system runs beyond the local machine is a later, explicit decision.
{% else -%}
- Service teams get a Compose file to add their services to before provider resources exist; it declares none until they do.
- Infrastructure code has clear dev, staging, and prod entrypoints.
- Generated projects start with review paths for data modeling, security, architecture, and external interface mapping.
- Provider resources are intentionally stubs until application-specific requirements are known.
{% endif -%}
