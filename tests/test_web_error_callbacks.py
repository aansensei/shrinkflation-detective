"""Typed browser callbacks retain errors and limit URL output to the path."""

from types import SimpleNamespace

from services.automation.web import _http_error, _page_error


def test_callbacks_keep_failures_and_exclude_other_origins_and_query_strings():
    issues: list[str] = []
    _page_error(issues, ValueError("Fixture page error"))
    _http_error(issues, "example.test", SimpleNamespace(
        status=404, url="https://example.test/data/file.json?ignored=parameter"))
    _http_error(issues, "example.test", SimpleNamespace(
        status=500, url="https://other.test/external"))
    _http_error(issues, "example.test", SimpleNamespace(
        status=200, url="https://example.test/healthy"))
    assert issues == ["Fixture page error", "HTTP 404: /data/file.json"]
