"""Typed stack profile models."""

from dataclasses import dataclass, field
from typing import Mapping

from src.utils.types import TemplateVars


@dataclass(frozen=True)
class TemplateConfig:
    """Template target and source path with optional context-specific vars."""

    target: str
    template: str
    vars: TemplateVars = field(default_factory=dict)


@dataclass(frozen=True)
class LanguageProfile:
    """Language support metadata."""

    id: str
    display_name: str
    aliases: tuple[str, ...] = ()
    service_runtimes: tuple[str, ...] = ("container",)
    library: bool = False
    cli: bool = False
    smoke_commands: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class RuntimeProfile:
    """Runtime target metadata."""

    id: str
    display_name: str
    aliases: tuple[str, ...] = ()
    service_languages: tuple[str, ...] = ()
    artifact_tools: tuple[str, ...] = ()
    smoke_commands: tuple[str, ...] = ()
    uses_kubernetes: bool = False
    uses_cloudflare_workers: bool = False
    local_only: bool = False


@dataclass(frozen=True)
class CloudProfile:
    """Cloud provider selection metadata."""

    id: str
    display_name: str
    providers: tuple[str, ...]
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class KnowledgeProfile:
    """Knowledge-base scaffold metadata."""

    id: str
    display_name: str
    include_obsidian: bool
    include_backstage: bool
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class ArtifactToolProfile:
    """Generated artifact tool metadata."""

    id: str
    display_name: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkspaceToolingProfile:
    """System workspace tooling metadata."""

    id: str
    display_name: str
    aliases: tuple[str, ...] = ()
    uses_bun_turbo: bool = False


@dataclass(frozen=True)
class ServiceSelection:
    """Validated service scaffold selection."""

    language: str
    runtime: str
    artifact_tool: str
    templates: tuple[TemplateConfig, ...]
    smoke_commands: tuple[str, ...]


@dataclass(frozen=True)
class SystemSelection:
    """Validated system scaffold selection."""

    cloud: str
    clouds: tuple[str, ...]
    knowledge: str
    runtime: str
    artifact_tool: str
    artifact_label: str
    runtime_label: str
    workspace_tooling: str
    workspace_tooling_label: str
    uses_bun_turbo: bool
    include_obsidian: bool
    include_backstage: bool
    uses_kubernetes: bool
    uses_cloudflare_workers: bool
    local_only: bool
    templates: tuple[TemplateConfig, ...]
    smoke_commands: tuple[str, ...]

    @property
    def cloud_label(self) -> str:
        """Human-readable cloud provider label."""
        return ", ".join(self.clouds).upper() if self.clouds else "local-only"


Profile = LanguageProfile | RuntimeProfile | CloudProfile | KnowledgeProfile | ArtifactToolProfile | WorkspaceToolingProfile
