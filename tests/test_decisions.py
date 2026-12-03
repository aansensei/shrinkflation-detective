"""Synthetic decisions never invent probabilities and ledger edits remain detectable."""

import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from services.ml.anomaly import detect_p90_breach
from services.ml.buy_wait import append_decision, evaluate_buy_or_wait, verify_ledger
from services.ml.cqr import ConformalInterval

NOW = datetime(2026, 12, 3, tzinfo=UTC)
INTERVAL = ConformalInterval(1.0, 2.0, 3.0, 0.1, 0.8)


def decision(price=4.0, previous=""):
    return evaluate_buy_or_wait("fictional", price, INTERVAL, NOW, previous)


def test_p90_boundary_and_quantity_evidence_are_separate_from_causal_claims():
    assert not detect_p90_breach("fictional", 3, INTERVAL, -10, NOW).is_anomaly
    assert detect_p90_breach("fictional", 3, INTERVAL, -10, NOW).reason == "no_breach"
    result = detect_p90_breach("fictional", 3.3, INTERVAL, -10, NOW)
    assert result.breach_pct == pytest.approx(10)
    assert result.reason == "p90_breach_with_quantity_drop"
    assert detect_p90_breach("fictional", 4, INTERVAL, None, NOW).reason == "p90_price_breach"


def test_median_guidance_does_not_fabricate_a_probability():
    result = decision()
    assert result.verdict == "WAIT" and result.expected_savings_pct == 50
    assert result.drop_probability is None
    assert result.probability_method == "unavailable_from_interval"
    assert decision(price=2).verdict == "BUY"
    assert decision(price=1).expected_savings_pct == 0
    assert decision() == result and decision(price=5).ledger_entry_hash != result.ledger_entry_hash


def test_ledger_detects_tampering_reordering_and_truncation_with_external_tip(tmp_path):
    path = tmp_path / "ledger.jsonl"
    first = decision()
    append_decision(path, first)
    second = decision(price=5, previous=first.ledger_entry_hash)
    append_decision(path, second)
    assert verify_ledger(path, expected_tip=second.ledger_entry_hash) == second.ledger_entry_hash
    original = path.read_text()
    entries = original.splitlines()
    tampered = json.loads(entries[0])
    tampered["decision"]["current_unit_price"] = 100
    path.write_text(json.dumps(tampered) + "\n" + entries[1] + "\n")
    with pytest.raises(ValueError, match="hash"):
        verify_ledger(path)
    path.write_text(entries[1] + "\n" + entries[0] + "\n")
    with pytest.raises(ValueError, match="chain"):
        verify_ledger(path)
    path.write_text(entries[0] + "\n")
    with pytest.raises(ValueError, match="tip"):
        verify_ledger(path, expected_tip=second.ledger_entry_hash)


def test_append_rejects_wrong_previous_hash_or_mutated_decision(tmp_path):
    path = tmp_path / "ledger.jsonl"
    first = decision()
    append_decision(path, first)
    with pytest.raises(ValueError, match="chain"):
        append_decision(path, decision(price=5))
    with pytest.raises(ValueError, match="hash"):
        append_decision(path, replace(first, previous_ledger_hash=first.ledger_entry_hash))


@pytest.mark.parametrize("price,interval", [
    (0, INTERVAL), (float("nan"), INTERVAL),
    (2, ConformalInterval(3, 2, 1, 0, 0.8)),
    (2, ConformalInterval(1, 2, float("inf"), float("inf"), 0.8)),
])
def test_invalid_decision_prices_and_intervals_fail(price, interval):
    with pytest.raises(ValueError):
        evaluate_buy_or_wait("fictional", price, interval, NOW, "")
