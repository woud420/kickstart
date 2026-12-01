"""Custom exception hierarchy for kickstart.

Every kickstart-specific error derives from `KickstartError`. Keeping the
models in their own module (separate from `error_handling.py`'s decorators
and context managers) lets call sites depend on the error types without
pulling in the handling machinery.
"""

from src.utils.types import ErrorContext, MutableErrorContext


class KickstartError(Exception):
    """Base exception for all kickstart-related errors."""

    def __init__(self, message: str, context: ErrorContext | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.context: MutableErrorContext = dict(context or {})

    def __str__(self) -> str:
        if not self.context:
            return self.message
        context_str = ", ".join(f"{k}={v}" for k, v in self.context.items())
        return f"{self.message} (context: {context_str})"


class ProjectCreationError(KickstartError):
    """Raised when project creation fails."""
    pass


class TemplateError(KickstartError):
    """Raised when template operations fail."""
    pass


class DirectoryCreationError(KickstartError):
    """Raised when directory creation fails."""
    pass


class FileOperationError(KickstartError):
    """Raised when file operations fail."""
    pass


class LanguageNotSupportedError(KickstartError):
    """Raised when an unsupported language is specified."""
    pass


class InvalidProjectNameError(KickstartError):
    """Raised when a project name fails validation."""
    pass


class UnsupportedProjectTypeError(KickstartError):
    """Raised when a project type has no creator."""
    pass


class MarkerError(KickstartError):
    """Raised when ownership fence markers are missing or malformed."""
    pass


class ManifestShapeError(KickstartError):
    """Raised when a scaffold manifest cannot be interpreted as a contract."""
    pass


class UnsupportedOptionError(KickstartError):
    """Raised when an option does not apply to the selected project type."""
    pass


class MissingCreateArgumentsError(KickstartError):
    """Raised when required create arguments are absent after prompting."""
    pass


class ExtensionError(KickstartError):
    """Raised when extension setup fails."""
    pass


class TelemetryStateError(KickstartError):
    """Raised when explicit telemetry state management cannot complete safely."""
    pass


class SelfContainedInstallError(KickstartError):
    """Raised when an install would replace the payload the running process executes from."""
    pass


class HandoffError(KickstartError):
    """Raised when a staged upgrade or layout repair cannot continue safely."""
    pass


class ManifestMigrationError(KickstartError):
    """Raised when manifest migration cannot inspect or apply safely."""


class GuardedWriteError(KickstartError):
    """Raised when a planned file snapshot cannot be read or replaced safely."""


class ManifestAmendError(KickstartError):
    """Raised when a recorded scaffold fact cannot be amended or its amendment cannot be applied."""


class RegionRerenderError(KickstartError):
    """Raised when managed regions cannot be planned from the manifest or their re-render cannot be written."""


class OwnershipPlanTargetError(KickstartError):
    """Raised when persisted ownership cannot be inspected safely."""


class DriftTargetError(KickstartError):
    """Raised when a repository cannot supply a bounded scaffold drift report."""


class OwnershipLookupError(KickstartError):
    """Raised when a per-path ownership lookup cannot be answered."""
