"""Real datasketch checks; install requirements-test.txt to execute this module."""

from __future__ import annotations

import pytest

from services.streaming.spark_jobs import resolve_sku_entities_minhash_lsh, title_shingles


def test_title_shingles_ignore_size_and_pack_tokens() -> None:
    assert title_shingles("Fictional Corn Chips 16 oz") == title_shingles(
        "Fictional Corn Chips 13.5 oz"
    )
    assert title_shingles("Fictional Juice 13.5 Fl Oz (Pack of 2)") == title_shingles(
        "Fictional Juice"
    )
    assert title_shingles("Fictional Bars 6 x 1.5 oz") == title_shingles("Fictional Bars")
    assert title_shingles("Fictional Milk 1/2 gal (2-pack)") == title_shingles("Fictional Milk")


def test_renamed_sku_matches_and_unrelated_titles_do_not() -> None:
    pytest.importorskip("datasketch", reason="Install services/streaming/requirements-test.txt")
    titles = {
        "z": "Fictional Corn Chips 16 oz",
        "a": "Fictional Corn Chips 13.5 oz",
        "b": "Fictional Corn Chips Crisps 13 oz",
        "x": "Imaginary Liquid Soap 500 ml",
    }
    matches = resolve_sku_entities_minhash_lsh(titles, num_perm=512, threshold=0.5)
    assert any(pair.source_sku == "a" and pair.matched_sku == "z" for pair in matches)
    assert any("b" in (pair.source_sku, pair.matched_sku) for pair in matches)
    assert all("x" not in (pair.source_sku, pair.matched_sku) for pair in matches)
    assert matches == resolve_sku_entities_minhash_lsh(
        dict(reversed(list(titles.items()))), 512, 0.5
    )
    assert {pair.cluster_id for pair in matches} == {"a"}


def test_minhash_estimate_is_close_to_exact_jaccard() -> None:
    pytest.importorskip("datasketch", reason="Install services/streaming/requirements-test.txt")
    titles = {
        "a": "Fictional Golden Corn Chips Lightly Salted 16 oz",
        "b": "Fictional Golden Corn Chips Sea Salt 13.5 oz",
    }
    a, b = (title_shingles(title) for title in titles.values())
    exact = len(a & b) / len(a | b)
    matches = resolve_sku_entities_minhash_lsh(titles, num_perm=1024, threshold=0.3)
    assert len(matches) == 1
    assert abs(matches[0].jaccard_estimate - exact) < 0.1
