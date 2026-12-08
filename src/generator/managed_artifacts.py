"""Approved managed markdown targets shared by generation and read-only checks."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ManagedArtifact:
    id: str
    target: str


MANAGED_DOCS = (
    ManagedArtifact("agent-map", "AGENTS.md"),
    ManagedArtifact("claude-pointer", "CLAUDE.md"),
    ManagedArtifact("agents-skills-readme", ".agents/skills/README.md"),
    ManagedArtifact("docs-index", "docs/README.md"),
    ManagedArtifact("contracts-readme", "docs/contracts/README.md"),
    ManagedArtifact("operations-readme", "docs/operations/README.md"),
    ManagedArtifact("decisions-readme", "docs/decisions/README.md"),
    ManagedArtifact("ideas-readme", "docs/ideas/README.md"),
    ManagedArtifact("plans-readme", "docs/plans/README.md"),
)
ARCHITECTURE_ARTIFACT = ManagedArtifact("architecture-readme", "docs/architecture/README.md")
ALL_MANAGED_DOCS = (*MANAGED_DOCS, ARCHITECTURE_ARTIFACT)
# Ownership was recorded before these docs were first generated, so a manifest without it never had them.
DOCS_ADDED_AFTER_OWNERSHIP = frozenset({"docs-index", "ideas-readme", "plans-readme"})
UNRECORDED_OWNERSHIP_SCOPE = frozenset(artifact.id for artifact in ALL_MANAGED_DOCS) - DOCS_ADDED_AFTER_OWNERSHIP
WORKFLOW_PATTERN = r"^\.github/workflows/[A-Za-z0-9_.-]+\.(?:yml|yaml)$"
OWNERSHIP_PATH_PATTERN = r"^(?!\.{1,2}(?:/|$))(?!.*\/\.{1,2}(?:/|$))[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$"
