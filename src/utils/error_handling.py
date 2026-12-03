"""Centralized error handling utilities for kickstart generators.

This module provides standardized error handling decorators, context
managers, and utilities to eliminate duplication across the codebase. The
exception types themselves live in `src.utils.errors`.
"""

import logging
import functools
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import ParamSpec, TypeVar
from src.utils.errors import DirectoryCreationError
from src.utils.logger import warn

logger = logging.getLogger(__name__)

# Error classes are deliberately absent: import them from `src.utils.errors` (the import hygiene audit enforces it).
__all__ = [
    "handle_file_operations",
    "handle_template_operations",
    "handle_http_operations",
    "safe_operation_context",
    "ErrorCollector",
    "batch_operation_wrapper",
    "ensure_directory_exists",
]

P = ParamSpec("P")
R = TypeVar("R")
T = TypeVar("T")


def handle_file_operations(
    default_return: R,
    log_errors: bool = True
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator for standardizing file operation error handling.

    Args:
        default_return: Value to return on error
        log_errors: Whether to log errors

    Returns:
        Decorated function
    """
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            try:
                return func(*args, **kwargs)
            except (OSError, FileNotFoundError, PermissionError) as e:
                if log_errors:
                    logger.error(f"File operation failed in {func.__name__}: {e}", exc_info=True)
                return default_return
        return wrapper
    return decorator


def handle_template_operations(
    default_return: R,
    log_errors: bool = True
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator for standardizing template operation error handling.

    Catches any `Exception`, warns the user, and returns `default_return`.

    Args:
        default_return: Value to return on error
        log_errors: Whether to log errors

    Returns:
        Decorated function
    """
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                if log_errors:
                    logger.error(f"Template operation failed in {func.__name__}: {e}", exc_info=True)
                warn(f"Template operation failed: {e}")
                return default_return
        return wrapper
    return decorator


def handle_http_operations(
    operation_name: str,
    default_return: R,
    log_errors: bool = True
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator for standardizing HTTP operation error handling.

    Handles common HTTP exceptions including requests.RequestException,
    connection errors, timeouts, and HTTP status errors.

    Args:
        operation_name: Name of the operation for logging
        default_return: Value to return on error
        log_errors: Whether to log errors

    Returns:
        Decorated function
    """
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                import requests

                error_msg = f"{operation_name} failed: {e}"

                if isinstance(e, requests.RequestException):
                    if hasattr(e, 'response') and e.response is not None:
                        error_msg = f"{operation_name} failed with HTTP {e.response.status_code}: {e}"
                    else:
                        error_msg = f"{operation_name} failed with network error: {e}"

                if log_errors:
                    logger.error(f"HTTP operation failed in {func.__name__}: {error_msg}", exc_info=True)

                return default_return
        return wrapper
    return decorator


@contextmanager
def safe_operation_context(
    operation_name: str,
    log_errors: bool = True
) -> Generator[None, None, None]:
    """Context manager for safe operation execution.

    Args:
        operation_name: Name of the operation for logging
        log_errors: Whether to log errors

    Yields:
        None
    """
    try:
        logger.debug(f"Starting safe operation: {operation_name}")
        yield
        logger.debug(f"Completed safe operation: {operation_name}")
    except Exception as e:
        if log_errors:
            logger.error(f"Safe operation '{operation_name}' failed: {e}", exc_info=True)


class ErrorCollector:
    """Collects and manages errors during batch operations."""

    def __init__(self, operation_name: str) -> None:
        self.operation_name = operation_name
        self.errors: list[str] = []
        self.success_count = 0
        self.total_count = 0

    def add_error(self, error: str) -> None:
        """Add an error to the collection."""
        self.errors.append(error)
        logger.error(f"[{self.operation_name}] Error: {error}")

    def increment_success(self) -> None:
        """Increment success counter."""
        self.success_count += 1

    def increment_total(self) -> None:
        """Increment total counter."""
        self.total_count += 1

    def has_errors(self) -> bool:
        """Check if any errors were collected."""
        return len(self.errors) > 0

    def get_summary(self) -> str:
        """Get a summary of the operation results."""
        summary_parts = [f"{self.success_count}/{self.total_count} operations successful"]

        if self.errors:
            summary_parts.append(f"{len(self.errors)} errors")

        return f"[{self.operation_name}] " + ", ".join(summary_parts)

    def log_summary(self) -> None:
        """Log the operation summary."""
        summary = self.get_summary()

        if self.has_errors():
            logger.error(summary)
            warn(f"{self.operation_name} completed with errors")
        else:
            logger.info(summary)

    def report_failures(self) -> None:
        """Report all collected failures to the user."""
        if self.errors:
            error_list = '; '.join(self.errors)
            warn(f"{self.operation_name} errors: {error_list}")


def batch_operation_wrapper(
    items: Sequence[T],
    operation_func: Callable[[T], bool],
    operation_name: str,
    item_name_func: Callable[[T], str] | None = None
) -> ErrorCollector:
    """Execute a batch operation with standardized error collection.

    Args:
        items: List of items to process
        operation_func: Function to apply to each item (should return bool for success)
        operation_name: Name of the operation for logging
        item_name_func: Function to get string representation of item (optional)

    Returns:
        ErrorCollector with results
    """
    collector = ErrorCollector(operation_name)

    for item in items:
        collector.increment_total()
        item_name = item_name_func(item) if item_name_func else str(item)

        try:
            if operation_func(item):
                collector.increment_success()
                logger.debug(f"[{operation_name}] Success: {item_name}")
            else:
                collector.add_error(f"Operation failed for {item_name}")
        except Exception as e:
            collector.add_error(f"Exception processing {item_name}: {e}")

    collector.log_summary()
    return collector


def ensure_directory_exists(directory: Path) -> bool:
    """Ensure a directory exists, creating it when missing.

    Args:
        directory: The directory path

    Returns:
        True if directory exists or was created successfully

    Raises:
        DirectoryCreationError: If directory creation fails
    """
    try:
        if directory.is_dir():
            return True
        if directory.exists():
            raise DirectoryCreationError(f"Path '{directory}' is not a directory")

        directory.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Created directory: {directory}")
        return True
    except OSError as e:
        raise DirectoryCreationError(f"Failed to create directory '{directory}': {e}") from e
