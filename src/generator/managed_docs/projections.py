"""Managed docs projections: pure renders of the scaffold contract.

Every artifact here belongs to the managed envelope (see
``docs/decisions/scaffold-metadata-architecture-review.md``): the docs
kickstart keeps aligned with the current standard. Each render is a pure
function of its explicit inputs — the scaffold contract, a projection
profile, and (for the architecture README) the recorded project name — with
no timestamps or environment reads, so the same inputs always produce the
same bytes. ``managed_docs_projections`` therefore re-renders every managed
doc from a manifest alone.

Worker projection profiles are recoverable from recorded project language;
legacy manifests without language remain ambiguous. The architecture README's
directory list is not a projection: it is seeded once below the fence and
owned by the project (``docs/decisions/architecture-map-ownership.md``).

``DocsProjection`` deliberately parallels ``ContentFile``
(``src/generator/planning/file_plan.py``, the payload writes are converted into); it
adds only the stable ``id`` tooling needs to enumerate managed docs.

Each projection's file content is the rendered body wrapped in its ownership
fence (``src/generator/managed_docs/markers.py``): kickstart owns the fenced region and
nothing else, so user content added outside the fence survives every
re-render. The body render functions stay fence-free for direct reuse.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.generator.manifest.managed_artifacts import ARCHITECTURE_ARTIFACT, MANAGED_DOCS
from src.generator.manifest.manifest_types import ProjectKind
from src.generator.managed_docs.markers import fence
from src.generator.manifest.scaffold_contract import ScaffoldContract
from src.utils.errors import MarkerError

ProjectionProfile = Literal["default", "typescript-cloudflare-worker"]

PROFILE_DEFAULT: ProjectionProfile = "default"
PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER: ProjectionProfile = "typescript-cloudflare-worker"


@dataclass(frozen=True)
class DocsProjection:
    """One managed docs artifact.

    ``content`` is the full generated file (body wrapped in its ownership
    fence); ``body`` is the fence-free render, kept so compare/replace
    consumers never have to re-parse kickstart's own output.
    """

    id: str
    target: str
    content: str
    body: str


def scaffold_docs_projections(contract: ScaffoldContract, profile: ProjectionProfile = PROFILE_DEFAULT) -> tuple[DocsProjection, ...]:
    """Render the managed docs set emitted with every scaffold contract."""
    bodies = (
        agent_map_content(contract, profile), claude_pointer_content(), agents_skills_readme_content(),
        docs_index_content(), contracts_content(contract, profile), operations_content(contract, profile),
        decisions_content(), ideas_content(), plans_content(),
    )
    return tuple(_fenced_projection(artifact.id, artifact.target, body)
                 for artifact, body in zip(MANAGED_DOCS, bodies, strict=True))


def architecture_readme_projection(contract: ScaffoldContract, project_name: str) -> DocsProjection:
    """Render the architecture README's managed fence from the manifest alone."""
    return _fenced_projection(
        ARCHITECTURE_ARTIFACT.id,
        ARCHITECTURE_ARTIFACT.target,
        architecture_readme_content(contract, project_name),
    )


def managed_docs_projections(
    contract: ScaffoldContract, project_name: str, profile: ProjectionProfile = PROFILE_DEFAULT
) -> tuple[DocsProjection, ...]:
    """Render every managed doc, in ``ALL_MANAGED_DOCS`` order, from recorded manifest data."""
    return (*scaffold_docs_projections(contract, profile), architecture_readme_projection(contract, project_name))


def _fenced_projection(artifact_id: str, target: str, body: str) -> DocsProjection:
    """Wrap a rendered body in its ownership fence as the file content.

    Generated files start as exactly one owned region (generation seeds the
    architecture README's project-owned layout list below it); content outside
    the fence is never read or rewritten by kickstart. Only
    markdown targets exist here — a non-markdown target must pick its marker
    style explicitly instead of inheriting HTML comments.
    """
    if not target.endswith(".md"):
        raise MarkerError(f"projection target '{target}' is not markdown; choose a marker style explicitly")
    return DocsProjection(id=artifact_id, target=target, content=fence(artifact_id, body), body=body)


def agent_map_content(contract: ScaffoldContract, profile: ProjectionProfile = PROFILE_DEFAULT) -> str:
    """Render ``AGENTS.md``, the repo's orientation map."""
    if profile == PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER:
        return _worker_agent_map_content(contract)
    return (
        "# Agent Map\n\n"
        "## Orientation\n"
        "- Read `README.md` when project intent or commands are unclear; otherwise use the references relevant to the task.\n"
        "- Use `docs/architecture/` for structure and boundaries.\n"
        "- Use `docs/contracts/` for public and external surfaces.\n"
        "- Use `docs/operations/` for local dev, validation, and deployment notes.\n"
        "- Use `docs/decisions/` for durable design decisions; research artifacts land "
        "there as `*-research.md`.\n"
        "- Use `docs/ideas/` for proposals, experiments, and future directions.\n"
        f"{_PLANS_LINE}"
        "- Read `docs/README.md` for category definitions and file naming rules.\n"
        f"{_ROOT_LINE}\n"
        "## Validation\n"
        f"{_validation_lines(contract)}\n"
        "## Skills\n"
        "- Repo-local agent skills live in `.agents/skills/`, one directory per skill "
        "with a `SKILL.md`; `.agents/skills/README.md` describes the format and the "
        "promotion path.\n"
        "- `.claude/skills` links to `.agents/skills` for Claude Code discovery (a "
        "symlink, or a plain pointer file where symlinks are unsupported); `CLAUDE.md` "
        "carries Claude-specific wiring only.\n\n"
        "## Change rules\n"
        "- The docs above are the orientation surface. `.kickstart/scaffold.json` is "
        "kickstart's machine-readable scaffold state, consumed by tooling such as "
        "`kickstart adopt --check` and `kickstart plan`.\n"
        "- Managed docs are wrapped in `kickstart:begin`/`kickstart:end` comment fences: "
        "do not edit inside a fence; add your content outside it.\n"
    )


_PLANS_LINE = (
    "- Use `docs/plans/` for execution plans; plans are snapshots whose durable content graduates into "
    "contracts, decisions, and architecture.\n"
)
_ROOT_LINE = (
    "- The repository root holds entry points and build files only; specifications and plans live under `docs/`.\n"
)


_LIFECYCLE_GLOSSES = (
    ("check", "the canonical verification (lint + typecheck + tests)"),
    ("install", "install dependencies"),
    ("test", "run the test suite"),
    ("build", "build the project"),
    ("dev", "run in development mode"),
    ("deploy", "deploy the project"),
)


def _validation_lines(contract: ScaffoldContract) -> str:
    """Render the lifecycle commands the scaffold contract declares."""
    lifecycle = contract.resolved_lifecycle()
    lines = [
        f"- `{command}` — {gloss}.\n"
        for verb, gloss in _LIFECYCLE_GLOSSES
        if (command := getattr(lifecycle, verb)) is not None
    ]
    return "".join(lines)


def claude_pointer_content() -> str:
    """Render the thin ``CLAUDE.md`` that defers to ``AGENTS.md``."""
    return (
        "# CLAUDE.md\n\n"
        "[AGENTS.md](AGENTS.md) is the canonical agent map for this repo — read it "
        "first. This file carries only Claude Code-specific wiring:\n\n"
        "- **Skills** — `.claude/skills` is a symlink to the agent-neutral "
        "`.agents/skills/`. Add or edit skills there, never under `.claude/`. On "
        "checkouts without symlink support the link materializes as a plain text "
        "file and discovery silently degrades — read `.agents/skills/` directly.\n"
    )


def agents_skills_readme_content() -> str:
    """Render the repo-local skills directory README."""
    return (
        "# Agent Skills\n\n"
        "Repo-local agent skills live here, one directory per skill with a "
        "`SKILL.md` carrying the portable core instructions (keep any frontmatter "
        "spec-only so every agent runtime can load it).\n\n"
        "- Add a skill: create `<skill-name>/SKILL.md` stating when to use it and "
        "the exact procedure.\n"
        "- Keep skills agent-neutral; vendor-specific wiring stays with the vendor "
        "(Claude Code discovers this directory through the `.claude/skills` "
        "symlink).\n"
        "- Promote a skill beyond this repo only on reuse evidence — a workflow "
        "recurring across repos, devices, or sessions; repo-specific workflows "
        "stay here.\n"
    )


def docs_index_content() -> str:
    """Render ``docs/README.md``, the one home of the documentation category definitions."""
    return (
        "# Documentation\n\n"
        "Durable project documentation is organized in these categories:\n\n"
        "- [Architecture](architecture/README.md) — current code-backed structure, components, boundaries, "
        "and data flow.\n"
        "- [Contracts](contracts/README.md) — current externally observable behavior and compatibility guarantees, "
        "including APIs, CLI behavior, configuration, schemas, and file formats.\n"
        "- [Operations](operations/README.md) — development, validation, packaging, deployment, recovery, release, "
        "and operational procedures.\n"
        "- [Decisions](decisions/README.md) — accepted or durably rejected choices, with context, rationale, "
        "and consequences.\n"
        "- [Ideas](ideas/README.md) — unimplemented proposals, experiments, and future directions.\n"
        "- [Plans](plans/README.md) — execution plans for accepted work; each is a snapshot whose durable content "
        "graduates into contracts, decisions, and architecture.\n\n"
        "## File names\n\n"
        "Use `docs/<category>/<descriptive-topic>.md` with a lowercase kebab-case name and one durable subject per "
        "document. Reserve `README.md` for folder orientation. Keep dates, authors, lifecycle words such as `draft`, "
        "`final` or `latest`, and version suffixes out of file names; put lifecycle status in the document. "
        "Decision numbers are optional.\n\n"
        "Specifications and plans live here, not at the repository root, which holds entry points and build files "
        "only: a specification belongs in `contracts/` or `architecture/`, a plan in `plans/`.\n"
    )


def contracts_content(contract: ScaffoldContract, profile: ProjectionProfile = PROFILE_DEFAULT) -> str:
    """Render ``docs/contracts/README.md`` for the contract's project kind."""
    if profile == PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER and contract.is_worker:
        return _worker_contracts_content(contract)
    if contract.project_kind == "cli":
        cli_framework = contract.cli_framework or "language-native CLI framework"
        command_root = contract.command_root or "src/cli"
        operation_root = contract.operation_root or "src/operations"
        entrypoint = contract.entrypoint or "the generated process entrypoint"
        return (
            "# Contracts\n\n"
            f"- Command adapters use `{cli_framework}` and live under `{command_root}`.\n"
            f"- Product behavior belongs under `{operation_root}`.\n"
            f"- The process entrypoint is `{entrypoint}`.\n"
            "- Document commands, flags, environment variables, config files, output formats, "
            "exit codes, and package metadata here.\n"
        )
    return (
        "# Contracts\n\n"
        f"Document {contract.contract_subjects} here.\n"
    )


def operations_content(contract: ScaffoldContract, profile: ProjectionProfile = PROFILE_DEFAULT) -> str:
    """Render ``docs/operations/README.md`` for the contract's project kind."""
    if profile == PROFILE_TYPESCRIPT_CLOUDFLARE_WORKER and contract.is_worker:
        return _worker_operations_content()
    member = contract.repo_layout == "system-member"
    if contract.project_kind == "cli":
        ci = (
            "the enclosing system root's CI invokes this same target"
            if member
            else "CI emits `.github/workflows/ci.yml` to invoke this same target"
        )
        return (
            "# Operations\n\n"
            "- `make install`: install package dependencies.\n"
            "- `make test`: run generated CLI smoke tests.\n"
            "- `make lint`: run the language linter (and clippy for Rust, ESLint for TypeScript).\n"
            "- `make fmt`: format sources in place.\n"
            "- `make typecheck`: run the language type checker.\n"
            f"- `make check`: run lint + typecheck + tests; {ci}.\n\n"
            "Add packaging, installation, release, signing, and operator runbooks here as the "
            "CLI matures.\n"
        )
    ci = (
        "The enclosing system root's `.github/workflows/test.yml` runs this project's `make check`"
        if member
        else "The generated `.github/workflows/ci.yml` runs `make check`"
    )
    return (
        "# Operations\n\n"
        f"Document {contract.operations_subjects} here.\n"
        "\n"
        "Canonical make targets: `install`, `test`, `lint`, `fmt`, `typecheck`, `check`, "
        f"`build`. Services with a `Dockerfile` also expose `docker-build`. {ci} "
        "on push and pull requests.\n"
    )


_ARCHITECTURE_TITLE_SUFFIXES: dict[ProjectKind, str] = {
    "service": "Architecture Notes",
    "worker": "Cloudflare Worker Architecture Notes",
    "frontend": "Frontend Docs",
    "library": "Library Docs",
    "cli": "CLI Docs",
    "system": "System Docs",
}


def architecture_title(contract: ScaffoldContract, project_name: str) -> str:
    """Return the architecture README title for the project's kind and execution profile."""
    kind: ProjectKind = "worker" if contract.is_worker else contract.project_kind
    return f"{project_name} {_ARCHITECTURE_TITLE_SUFFIXES[kind]}"


def architecture_readme_content(contract: ScaffoldContract, project_name: str) -> str:
    """Render the fenced body of ``docs/architecture/README.md``.

    Only manifest-recorded data goes inside the fence. The directory list is
    project-owned and seeded below the fence by generation
    (``layouts.render_architecture_layout``), so it never appears here.
    """
    lines = [
        f"# {architecture_title(contract, project_name)}",
        "",
        "Generated by kickstart. This map exists so humans can orient quickly in",
        "a repo where agents write most of the code; machine-readable metadata",
        "lives in `.kickstart/scaffold.json`.",
    ]
    extensions = contract.service_extensions.manifest()
    if extensions:
        lines.extend(["", "## Selected Capabilities", ""])
        for kind, value in sorted(extensions.items()):
            lines.append(f"- {kind}: `{value}` (see the matching client/handler module and its tests)")
    lines.extend(
        [
            "",
            "## Start Here",
            "",
            _entrypoint_line(contract),
            "- `make check` runs the project's full verification (lint, types, tests).",
            "- `docs/contracts/` documents the public surface; record decisions in `docs/decisions/` "
            "and proposals in `docs/ideas/`.",
        ]
    )
    return "\n".join(lines) + "\n"


def _entrypoint_line(contract: ScaffoldContract) -> str:
    if contract.entrypoint:
        return f"- Entrypoint: `{contract.entrypoint}`"
    if contract.project_kind == "system":
        return (
            "- Entrypoint: none at the system root. Each contained project has its own; "
            "`composition.component_slots` in `.kickstart/scaffold.json` lists the slots they live in."
        )
    return "- Entrypoint: see `src/`"


def decisions_content() -> str:
    """Render ``docs/decisions/README.md``."""
    return (
        "# Decisions\n\n"
        "Record architecture and implementation decisions here. Keep entries short, dated, and "
        "linked to the generated scaffold contract when relevant.\n"
        "\n"
        "Proposals, experiments, and future directions live in `docs/ideas/`; when one is resolved, "
        "move it here with `git mv` and rewrite it as the outcome. Research artifacts land here as "
        "`*-research.md` files feeding a decision.\n"
    )


def ideas_content() -> str:
    """Render ``docs/ideas/README.md``."""
    return (
        "# Ideas\n\n"
        "Record proposals, experiments, and future directions here, one subject per file, and state each "
        "one's current status in the document. An idea is not an accepted decision.\n\n"
        "When one is resolved, move it to `docs/decisions/` with `git mv` and rewrite it as the outcome; "
        "Git history keeps the exploration.\n"
    )


def plans_content() -> str:
    """Render ``docs/plans/README.md``."""
    return (
        "# Plans\n\n"
        "Record execution plans for accepted work here, one plan per file named after the effort it plans, and "
        "state each plan's date and status in the document. Proposals that are not accepted yet belong in "
        "`docs/ideas/`.\n\n"
        "A plan is a snapshot: once executed, it is not updated. Its durable content graduates into "
        "`docs/contracts/`, `docs/decisions/`, and `docs/architecture/`, and the plan stays as the record of "
        "how the work was planned.\n"
    )


def _worker_agent_map_content(contract: ScaffoldContract) -> str:
    deploy_command = contract.resolved_lifecycle().deploy or "make deploy"
    return (
        "# Agent Map\n\n"
        "## Scope\n"
        "- This scaffold is an explicit TypeScript Cloudflare Worker contract.\n"
        "- The docs below are the orientation surface; `.kickstart/scaffold.json` "
        "records the contract as machine-readable scaffold state for tooling.\n\n"
        "## Documentation\n"
        "- Read `docs/README.md` for category definitions and file naming rules.\n"
        "- Use `docs/ideas/` for proposals, experiments, and future directions.\n"
        f"{_PLANS_LINE}"
        f"{_ROOT_LINE}\n"
        "## Code, tests, and config\n"
        "- Worker code: `src/index.ts`\n"
        "- Contract tests: `tests/worker.test.ts`\n"
        "- Runtime config: `wrangler.toml`\n"
        "- Tooling config: `package.json`, `tsconfig.json`, `Makefile`\n"
        "- Local env template: `.dev.vars.example` (copy to `.dev.vars` for local secrets)\n\n"
        "## Validation\n"
        f"{_validation_lines(contract)}\n"
        "## Skills\n"
        "- Repo-local agent skills: `.agents/skills/` (Claude Code discovers them "
        "via the `.claude/skills` symlink; `CLAUDE.md` carries Claude wiring only).\n\n"
        "## Deploy assumptions\n"
        "- Wrangler is authenticated (`wrangler login` locally or `CLOUDFLARE_API_TOKEN` in CI).\n"
        f"- Cloudflare bindings and secrets are configured before `{deploy_command}`.\n"
        "- Keep `SERVICE_NAME` bindings aligned between `wrangler.toml`, `.dev.vars`, and tests.\n\n"
        "## Do not hand-edit generated contract files\n"
        "- `.kickstart/scaffold.json`\n"
        "- `AGENTS.md`\n"
        "- `docs/README.md`\n"
        "- `docs/contracts/README.md`\n"
        "- `docs/operations/README.md`\n"
        "- `docs/ideas/README.md`\n"
        "- `docs/plans/README.md`\n\n"
        "Regenerate with kickstart when scaffold conventions change.\n"
    )


def _worker_contracts_content(contract: ScaffoldContract) -> str:
    return (
        "# Contracts\n\n"
        "## Scaffold identity\n"
        f"- Kind: `{'service' if contract.schema_version == '4.0' else contract.project_kind}`\n"
        "- Execution model: `cloudflare-worker`\n"
        "- Runtime platform: `cloudflare-workers`\n"
        "- Artifact: `wrangler`\n"
        "- Provider target: `cloudflare`\n\n"
        "See `.kickstart/scaffold.json` for the machine-readable source of truth.\n\n"
        "## TypeScript Worker handler contract\n"
        "- `src/index.ts` exports `default` and satisfies `ExportedHandler<Env>`.\n"
        "- `Env` bindings in TypeScript are mirrored in `wrangler.toml` and `.dev.vars`.\n"
        "- `/healthz` returns JSON health output and stays covered by tests.\n\n"
        "## Verification contract\n"
        "- Run `make check` before handoff.\n"
        "- `make check` runs `make typecheck` and `make test`.\n"
        "- `tests/worker.test.ts` validates the generated handler behavior.\n"
    )


def _worker_operations_content() -> str:
    return (
        "# Operations\n\n"
        "## Lifecycle flow\n"
        "1. Install dependencies: `make install`\n"
        "2. Verify scaffold contract: `make check`\n"
        "3. Run local worker runtime: `make dev`\n"
        "4. Deploy to Cloudflare Workers: `make deploy`\n\n"
        "## Verification files\n"
        "- `Makefile` contains lifecycle command wrappers.\n"
        "- `docs/contracts/README.md` describes runtime and handler constraints.\n"
        "- `.kickstart/scaffold.json` records command and platform metadata.\n\n"
        "## Deploy assumptions\n"
        "- Wrangler authentication is available.\n"
        "- Required bindings and secrets are configured before deploy.\n"
        "- Deployment target details live in `wrangler.toml`.\n"
    )
