import pytest

from src.utils.errors import (
    DirectoryCreationError,
    ExtensionError,
    InvalidProjectNameError,
    KickstartError,
    LanguageNotSupportedError,
    MissingCreateArgumentsError,
    ProjectCreationError,
    TemplateError,
    UnsupportedOptionError,
    UnsupportedProjectTypeError,
)

SUBCLASSES = (
    ProjectCreationError,
    TemplateError,
    DirectoryCreationError,
    LanguageNotSupportedError,
    InvalidProjectNameError,
    UnsupportedProjectTypeError,
    UnsupportedOptionError,
    MissingCreateArgumentsError,
    ExtensionError,
)


def test_kickstart_error_str_is_message():
    error = KickstartError("something failed")
    assert str(error) == "something failed"
    assert error.message == "something failed"


@pytest.mark.parametrize("error_cls", SUBCLASSES)
def test_subclasses_are_kickstart_errors(error_cls):
    error = error_cls("boom")
    assert isinstance(error, KickstartError)
    assert str(error) == "boom"
