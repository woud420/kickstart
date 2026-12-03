"""Compatibility exports for stack profile registry APIs."""

from src.stack.registry import StackProfileRegistry, stack_registry
from src.stack.types import (
    CloudProfile,
    KnowledgeProfile,
    LanguageProfile,
    RuntimeProfile,
    ServiceSelection,
    SystemSelection,
    TemplateConfig,
    WorkspaceToolingProfile,
)

__all__ = [
    "CloudProfile",
    "KnowledgeProfile",
    "LanguageProfile",
    "RuntimeProfile",
    "ServiceSelection",
    "StackProfileRegistry",
    "SystemSelection",
    "TemplateConfig",
    "WorkspaceToolingProfile",
    "stack_registry",
]
