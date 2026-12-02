"""Register optional live checks without changing the project configuration."""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "integration: requires an explicit live DATABASE_URL")
