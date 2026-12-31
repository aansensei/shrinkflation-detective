"""Weekly shelf prices and package downsizes from the Dominick's scanner files.

The files come from the James M. Kilts Center, University of Chicago Booth School
of Business, for academic research only. They are read from a local folder and
never committed.
"""

from __future__ import annotations

import csv
import io
import re
import statistics
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

_OUNCES = re.compile(r"\s*(\d+(?:\.\d+)?)\s*(?:O|OZ|Z)\s*")
_NAME_LENGTH = 14


@dataclass(frozen=True)
class Product:
    upc: str
    description: str
    ounces: float

    @property
    def family(self) -> tuple[str, str]:
        """Maker digits of the UPC and the leading letters of the description."""
        return self.upc[:-5], re.sub(r"[^A-Z]", "", self.description.upper())[:_NAME_LENGTH]


@dataclass(frozen=True)
class WeekPrice:
    """Chain level price of one package in one week."""

    price: float
    regular_price: float | None
    sale_share: float
    stores: int


@dataclass(frozen=True)
class Downsize:
    old: Product
    new: Product
    switch_week: int
    old_price: float
    new_price: float

    @property
    def size_change(self) -> float:
        return self.new.ounces / self.old.ounces - 1

    @property
    def unit_price_change(self) -> float:
        return (self.new_price / self.new.ounces) / (self.old_price / self.old.ounces) - 1


def parse_ounces(text: str) -> float | None:
    """Read a weight in ounces from the six character SIZE field, truncated units included."""
    match = _OUNCES.fullmatch(text.upper())
    value = float(match[1]) if match else 0.0
    return value or None


def read_products(path: Path) -> dict[str, Product]:
    """Products with a declared weight in ounces and a usable description."""
    with path.open(encoding="latin-1", newline="") as handle:
        rows = list(csv.DictReader(handle))
    products = {}
    for row in rows:
        ounces = parse_ounces(row["SIZE"])
        if ounces is None:
            continue
        description = row["DESCRIP"].strip().lstrip("~$*#< ").strip()
        products[row["UPC"]] = Product(row["UPC"], description, ounces)
    return products


def weekly_prices(rows: Iterable[dict[str, str]]) -> dict[str, dict[int, WeekPrice]]:
    """Median package price across stores for each UPC and week with a valid sale.

    A bundle price is divided by its bundle quantity. A store week counts only when
    the file marks it valid and at least one package sold, because the price of an
    unsold package is not recorded.
    """
    seen: dict[str, dict[int, list[tuple[float, bool]]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        try:
            price, quantity = float(row["PRICE"]), float(row["QTY"])
            sold, week = float(row["MOVE"]), int(row["WEEK"])
        except ValueError:
            continue
        if row["OK"] != "1" or price <= 0 or quantity <= 0 or sold <= 0:
            continue
        seen[row["UPC"]][week].append((price / quantity, bool(row["SALE"].strip())))
    result: dict[str, dict[int, WeekPrice]] = {}
    for upc, weeks in seen.items():
        result[upc] = {}
        for week, stores in weeks.items():
            regular = [price for price, sale in stores if not sale]
            result[upc][week] = WeekPrice(
                price=statistics.median(price for price, _ in stores),
                regular_price=statistics.median(regular) if regular else None,
                sale_share=1 - len(regular) / len(stores),
                stores=len(stores),
            )
    return result


def read_weekly_prices(zip_path: Path) -> dict[str, dict[int, WeekPrice]]:
    """Stream the single movement CSV inside a category archive."""
    with zipfile.ZipFile(zip_path) as archive, archive.open(archive.namelist()[0]) as raw:
        return weekly_prices(csv.DictReader(io.TextIOWrapper(raw, encoding="latin-1")))


def find_downsizes(
    products: dict[str, Product],
    prices: dict[str, dict[int, WeekPrice]],
    *,
    min_drop: float = 0.02,
    max_drop: float = 0.25,
    window: int = 8,
    min_weeks: int = 4,
    max_gap: int = 8,
) -> list[Downsize]:
    """Successive UPCs of one family where the later package is slightly lighter.

    The newer UPC must start and end after the older one. Prices are the median of
    regular (not on sale) weekly prices: the last weeks of the older UPC before the
    newer one appears, and the first weeks of the newer one. Drops above `max_drop`
    are treated as a different pack format.
    """
    regular = {
        upc: {w: p.regular_price for w, p in weeks.items() if p.regular_price is not None}
        for upc, weeks in prices.items()
    }
    families: dict[tuple[str, str], list[str]] = defaultdict(list)
    for upc, product in products.items():
        if regular.get(upc) and len(product.family[1]) >= 5:
            families[product.family].append(upc)
    found = []
    for upcs in families.values():
        upcs.sort(key=lambda u: (min(regular[u]), max(regular[u]), u))
        for old, new in zip(upcs, upcs[1:], strict=False):
            drop = 1 - products[new].ounces / products[old].ounces
            start, end = min(regular[new]), max(regular[new])
            if not min_drop < drop <= max_drop:
                continue
            if min(regular[old]) >= start or max(regular[old]) >= end:
                continue
            before = sorted(w for w in regular[old] if w < start)[-window:]
            after = sorted(regular[new])[:window]
            if len(before) < min_weeks or len(after) < min_weeks or start - before[-1] > max_gap:
                continue
            found.append(Downsize(
                old=products[old],
                new=products[new],
                switch_week=start,
                old_price=statistics.median(regular[old][w] for w in before),
                new_price=statistics.median(regular[new][w] for w in after),
            ))
    return sorted(found, key=lambda d: (d.switch_week, d.old.upc))
