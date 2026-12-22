"""Error cause counting, exercised with fictional events and brands."""

from __future__ import annotations

import zipfile

import pytest

from services.package_sizes.precision_errors import (
    brand_differs,
    count_brand_differences,
    count_causes,
    read_brands,
)

ROWS = [
    {"event_id": "1:10:11", "owner_verdict": "real"},
    {"event_id": "2:20:21", "owner_verdict": "false"},
    {"event_id": "3:30:31", "owner_verdict": "unsure"},
]


def test_causes_are_counted_by_verdict():
    result = count_causes(ROWS, {"2:20:21": "record_conflict", "3:30:31": "rebrand_continuity"})
    assert result["record_conflict"] == {"false": 1, "unsure": 0}
    assert result["rebrand_continuity"] == {"false": 0, "unsure": 1}
    assert result["no_content_change"] == {"false": 0, "unsure": 0}


@pytest.mark.parametrize(
    "causes",
    [
        {"2:20:21": "record_conflict"},
        {"2:20:21": "record_conflict", "3:30:31": "other"},
        {"2:20:21": "record_conflict", "3:30:31": "record_conflict", "1:10:11": "record_conflict"},
    ],
)
def test_causes_must_cover_exactly_the_false_and_unsure_events(causes):
    with pytest.raises(ValueError):
        count_causes(ROWS, causes)


def test_brand_difference_ignores_formatting_and_blank_values():
    assert not brand_differs(("Wild Co", "WILD WONDER"), ("wild co.", "WildWonder"))
    assert not brand_differs(("Wild Co", ""), ("Wild Co", "Wonder"))
    assert brand_differs(("Wild Co", "Wonder"), ("Other Co", "Wonder"))
    brands = {key: ("Co", "A") for key in ("10", "11", "20", "30", "31")}
    brands["21"] = ("Co", "B")
    assert count_brand_differences(ROWS, brands) == {"real": 0, "false": 1, "unsure": 0}


def test_brands_are_read_from_the_archive_and_must_be_complete(tmp_path):
    path = tmp_path / "fictional.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("x/branded_food.csv", "fdc_id,brand_owner,brand_name\n10,Co,A\n")
    assert read_brands(path, {"10"}) == {"10": ("Co", "A")}
    with pytest.raises(ValueError):
        read_brands(path, {"10", "99"})
