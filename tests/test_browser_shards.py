"""Sharding must run every browser test exactly once."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from e2e.conftest import SHARD_ENV, pytest_collection_modifyitems, shard_bounds

ROOT = Path(__file__).resolve().parents[1]


def selected(monkeypatch, value: str, nodeids: list[str]) -> list[str]:
    monkeypatch.setenv(SHARD_ENV, value)
    items = [SimpleNamespace(nodeid=nodeid) for nodeid in nodeids]
    config = SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda items: None))
    pytest_collection_modifyitems(config, items)
    return [item.nodeid for item in items]


def test_shards_partition_the_browser_tests(monkeypatch):
    nodeids = [f"e2e/test_fictional.py::test_{i}" for i in range(11)]
    parts = [selected(monkeypatch, f"{i}/4", nodeids) for i in range(1, 5)]
    assert sorted(sum(parts, [])) == sorted(nodeids)
    assert all(parts)


def test_shard_setting_leaves_other_tests_alone(monkeypatch):
    nodeids = ["tests/test_a.py::test_a", "tests/test_a.py::test_b"]
    assert selected(monkeypatch, "2/4", nodeids) == nodeids


@pytest.mark.parametrize("value", ["0/4", "5/4", "1", "a/b", "1/0"])
def test_invalid_shard_is_rejected(value):
    with pytest.raises(pytest.UsageError):
        shard_bounds(value)


def test_workflow_runs_every_shard_it_declares():
    workflow = (ROOT / ".github/workflows/browser_acceptance.yml").read_text("utf-8")
    matrix = re.search(r"shard: \[([\d, ]+)\]", workflow)
    total = re.search(SHARD_ENV + r": \$\{\{ matrix\.shard \}\}/(\d+)", workflow)
    assert matrix and total
    assert [int(n) for n in matrix[1].split(",")] == list(range(1, int(total[1]) + 1))
