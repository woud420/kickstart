import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from src.utils.errors import DirectoryCreationError
from src.utils.error_handling import (
    ErrorCollector,
    batch_operation_wrapper,
    ensure_directory_exists,
    handle_file_operations,
    handle_http_operations,
    handle_template_operations,
    safe_operation_context,
)


def test_handle_file_operations_returns_value_on_success():
    @handle_file_operations(default_return="default")
    def op():
        return "ok"

    assert op() == "ok"


def test_handle_file_operations_returns_default_on_error():
    @handle_file_operations(default_return="default", log_errors=False)
    def op():
        raise FileNotFoundError("missing")

    assert op() == "default"


def test_handle_file_operations_ignores_other_exceptions():
    @handle_file_operations(default_return=None)
    def op():
        raise ValueError("not a file error")

    with pytest.raises(ValueError):
        op()


def test_handle_template_operations_returns_value_on_success():
    @handle_template_operations(default_return="default")
    def op():
        return "ok"

    assert op() == "ok"


def test_handle_template_operations_returns_default_and_warns_on_error():
    @handle_template_operations(default_return="default")
    def op():
        raise RuntimeError("template broke")

    with patch("src.utils.error_handling.warn") as mock_warn:
        assert op() == "default"
        mock_warn.assert_called_once()


def test_handle_http_operations_returns_value_on_success():
    @handle_http_operations("fetch", default_return=None)
    def op():
        return {"ok": True}

    assert op() == {"ok": True}


def test_handle_http_operations_returns_default_on_generic_exception():
    @handle_http_operations("fetch", default_return="default")
    def op():
        raise RuntimeError("network is down")

    assert op() == "default"


def test_handle_http_operations_reports_http_status_from_response(caplog):
    import requests

    response = requests.Response()
    response.status_code = 503

    @handle_http_operations("fetch", default_return="default")
    def op():
        raise requests.RequestException("service unavailable", response=response)

    with caplog.at_level(logging.ERROR, logger="src.utils.error_handling"):
        assert op() == "default"
    assert any("HTTP 503" in message for message in caplog.messages)


def test_handle_http_operations_reports_network_error_without_response(caplog):
    import requests

    @handle_http_operations("fetch", default_return="default")
    def op():
        raise requests.ConnectionError("connection refused")

    with caplog.at_level(logging.ERROR, logger="src.utils.error_handling"):
        assert op() == "default"
    assert any("network error" in message for message in caplog.messages)


def test_safe_operation_context_suppresses_exceptions():
    with safe_operation_context("do thing"):
        raise RuntimeError("boom")


def test_error_collector_tracks_success_and_totals():
    collector = ErrorCollector("batch")
    collector.increment_total()
    collector.increment_success()
    assert collector.success_count == 1
    assert collector.total_count == 1
    assert not collector.has_errors()


def test_error_collector_add_error():
    collector = ErrorCollector("batch")
    collector.add_error("bad thing")
    assert collector.has_errors()
    assert collector.errors == ["bad thing"]


def test_error_collector_get_summary_reports_counts():
    collector = ErrorCollector("batch")
    collector.increment_total()
    collector.increment_total()
    collector.increment_success()
    collector.add_error("bad")
    summary = collector.get_summary()
    assert "1/2 operations successful" in summary
    assert "1 errors" in summary


def test_log_summary_identifies_the_failed_batch(capsys, caplog):
    collector = ErrorCollector("copy-assets")
    collector.increment_total()
    collector.add_error("asset missing")
    caplog.clear()

    collector.log_summary()

    assert "copy-assets" in capsys.readouterr().out
    assert any(
        record.levelno == logging.ERROR
        and "copy-assets" in record.getMessage()
        and "0/1" in record.getMessage()
        for record in caplog.records
    )


def test_error_collector_log_summary_clean_when_no_issues(caplog):
    collector = ErrorCollector("batch")
    collector.increment_total()
    collector.increment_success()
    with caplog.at_level(logging.INFO, logger="src.utils.error_handling"):
        collector.log_summary()
    assert any("1/1 operations successful" in message for message in caplog.messages)


def test_error_collector_report_failures_reports_errors():
    collector = ErrorCollector("batch")
    collector.add_error("bad")
    with patch("src.utils.error_handling.warn") as mock_warn:
        collector.report_failures()
        mock_warn.assert_called_once()
        assert "bad" in mock_warn.call_args[0][0]


def test_error_collector_report_failures_noop_when_clean():
    collector = ErrorCollector("batch")
    with patch("src.utils.error_handling.warn") as mock_warn:
        collector.report_failures()
        mock_warn.assert_not_called()


def test_batch_operation_wrapper_all_succeed():
    collector = batch_operation_wrapper([1, 2, 3], lambda item: True, "batch")
    assert collector.success_count == 3
    assert collector.total_count == 3
    assert not collector.has_errors()


def test_batch_operation_wrapper_records_failures():
    collector = batch_operation_wrapper(
        [1, 2], lambda item: item != 2, "batch", item_name_func=lambda item: f"item-{item}"
    )
    assert collector.success_count == 1
    assert collector.errors == ["Operation failed for item-2"]


def test_batch_operation_wrapper_records_exceptions():
    def blow_up(item):
        raise RuntimeError("kaboom")

    collector = batch_operation_wrapper([1], blow_up, "batch")
    assert collector.total_count == 1
    assert collector.success_count == 0
    assert "Exception processing 1: kaboom" in collector.errors[0]


def test_ensure_directory_exists_true_when_already_present(tmp_path: Path):
    assert ensure_directory_exists(tmp_path) is True


def test_ensure_directory_exists_creates_directory(tmp_path: Path):
    target = tmp_path / "nested" / "dir"
    assert ensure_directory_exists(target) is True
    assert target.is_dir()


def test_ensure_directory_exists_raises_on_oserror(tmp_path: Path):
    target = tmp_path / "dir"
    with patch("pathlib.Path.mkdir", side_effect=OSError("no space")):
        with pytest.raises(DirectoryCreationError):
            ensure_directory_exists(target)
