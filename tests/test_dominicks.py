"""Scanner reading and downsize pairing on fictional rows."""

import zipfile

import pytest

from services.package_sizes.dominicks import (
    Product,
    WeekPrice,
    find_downsizes,
    parse_ounces,
    read_products,
    read_weekly_prices,
    weekly_prices,
)


def row(upc="11000001", week="1", price="2.00", qty="1", move="3", sale="", ok="1"):
    return {
        "UPC": upc, "WEEK": week, "PRICE": price, "QTY": qty,
        "MOVE": move, "SALE": sale, "OK": ok,
    }


def series(weeks, price):
    return {week: WeekPrice(price, price, 0.0, 5) for week in weeks}


@pytest.mark.parametrize(
    ("text", "expected"),
    [("10 OZ", 10.0), ("23.45O", 23.45), ("19.25Z", 19.25), ("ASST", None), ("12 CT", None)],
)
def test_size_field_is_read_in_ounces_only(text, expected):
    assert parse_ounces(text) == expected


def test_products_drop_marker_characters(tmp_path):
    path = tmp_path / "upc.csv"
    path.write_text("COM_CODE,UPC,DESCRIP,SIZE,CASE,NITEM\n1,11000001,~OAT RINGS,10 OZ,1,1\n")
    assert read_products(path)["11000001"] == Product("11000001", "OAT RINGS", 10.0)


def test_weekly_price_uses_bundle_quantity_and_skips_unsold_or_bad_rows():
    result = weekly_prices([
        row(price="3.00", qty="3"),
        row(price="2.00"),
        row(price="4.00", sale="B"),
        row(price="9.00", move="0"),
        row(price="9.00", ok="0"),
    ])["11000001"][1]
    assert (result.price, result.regular_price, result.stores) == (2.0, 1.5, 3)
    assert result.sale_share == pytest.approx(1 / 3)


def test_movement_archive_is_streamed(tmp_path):
    path = tmp_path / "w.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("w.csv", "STORE,UPC,WEEK,MOVE,QTY,PRICE,SALE,PROFIT,OK\n"
                                  "1,11000001,7,2,1,1.50,,0,1\n")
    assert read_weekly_prices(path)["11000001"][7].price == 1.5


def test_lighter_successor_at_the_same_price_raises_the_unit_price():
    products = {
        "11000001": Product("11000001", "OAT RINGS", 12.5),
        "11000002": Product("11000002", "OAT RINGS", 10.0),
    }
    prices = {"11000001": series(range(1, 11), 1.89), "11000002": series(range(11, 21), 1.89)}
    (found,) = find_downsizes(products, prices)
    assert found.switch_week == 11
    assert found.size_change == pytest.approx(-0.2)
    assert found.unit_price_change == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("name", "ounces", "weeks"),
    [
        ("BRAN SQUARES", 10.0, range(11, 21)),
        ("OAT RINGS", 6.0, range(11, 21)),
        ("OAT RINGS", 12.5, range(11, 21)),
        ("OAT RINGS", 10.0, range(40, 50)),
        ("OAT RINGS", 10.0, range(1, 11)),
    ],
    ids=["other family", "pack format", "same size", "long gap", "sold side by side"],
)
def test_unrelated_successors_are_not_paired(name, ounces, weeks):
    products = {
        "11000001": Product("11000001", "OAT RINGS", 12.5),
        "11000002": Product("11000002", name, ounces),
    }
    prices = {"11000001": series(range(1, 11), 1.89), "11000002": series(weeks, 1.89)}
    assert find_downsizes(products, prices) == []
