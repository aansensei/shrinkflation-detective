"""Independent oracle, fault-injection sink wrappers, and synthetic fixtures for stream replay."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from services.streaming.processor import KafkaDeadLetterSink, KafkaRecord
from services.streaming.sketches import utc_day
from tests.streaming_fakes import Cassandra, Cursor, Database, Redis

BaseUnit = Literal["g", "ml", "ct"]

_GRAM_FACTORS: dict[str, float] = {
    "ounces": 28.3495,
    "ounce": 28.3495,
    "oz": 28.3495,
    "pounds": 453.592,
    "pound": 453.592,
    "lbs": 453.592,
    "lb": 453.592,
    "kilograms": 1000.0,
    "kilogram": 1000.0,
    "kg": 1000.0,
    "grams": 1.0,
    "gram": 1.0,
    "g": 1.0,
}

_ML_FACTORS: dict[str, float] = {
    "fluid ounces": 29.5735,
    "fluid ounce": 29.5735,
    "fl. oz.": 29.5735,
    "fl. oz": 29.5735,
    "fl oz": 29.5735,
    "floz": 29.5735,
    "milliliters": 1.0,
    "milliliter": 1.0,
    "ml": 1.0,
    "liters": 1000.0,
    "liter": 1000.0,
    "litres": 1000.0,
    "litre": 1000.0,
    "l": 1000.0,
    "gallons": 3785.41,
    "gallon": 3785.41,
    "gal": 3785.41,
    "quarts": 946.353,
    "quart": 946.353,
    "qt": 946.353,
    "pints": 473.176,
    "pint": 473.176,
    "pt": 473.176,
}

_COUNT_UNITS = {
    "sheets",
    "sheet",
    "rolls",
    "roll",
    "rl",
    "wipes",
    "wipe",
    "count",
    "ct",
    "packs",
    "pack",
    "pk",
    "bags",
    "bag",
    "bars",
    "bar",
    "cans",
    "can",
    "bottles",
    "bottle",
    "pods",
    "pod",
    "tablets",
    "tablet",
}

_ALL_UNIT_NAMES = sorted(
    set(_GRAM_FACTORS) | set(_ML_FACTORS) | _COUNT_UNITS, key=len, reverse=True
)
_PHYS_UNIT_NAMES = sorted(set(_GRAM_FACTORS) | set(_ML_FACTORS), key=len, reverse=True)
_COUNT_UNIT_NAMES = sorted(_COUNT_UNITS, key=len, reverse=True)

_NUM_PAT = r"(?:\d+\s*/\s*\d+|\d+(?:\.\d+)?)"
_GUARD = r"(?<![\d.\-/])(?<!\d[eE])(?<!\d[eE][+\-])"
_ALL_U = "|".join(re.escape(u) for u in _ALL_UNIT_NAMES)
_PHYS_U = "|".join(re.escape(u) for u in _PHYS_UNIT_NAMES)
_CNT_U = "|".join(re.escape(u) for u in _COUNT_UNIT_NAMES)
_END = r"(?=$|[^a-z])"

_RE_SLASH = re.compile(
    rf"{_GUARD}(?P<mult>\d+(?:\.\d+)?)\s*(?:{_CNT_U})\s*/\s*{_GUARD}(?P<amt>{_NUM_PAT})\s*(?P<unit>{_PHYS_U}){_END}"
)
_RE_MULT = re.compile(
    rf"{_GUARD}(?P<mult>\d+(?:\.\d+)?)\s*[x\u00d7]\s*{_GUARD}(?P<amt>{_NUM_PAT})\s*(?P<unit>{_ALL_U}){_END}"
)
_RE_PACK_SUFFIX = re.compile(
    rf"{_GUARD}(?P<amt>{_NUM_PAT})\s*(?P<unit>{_PHYS_U}){_END}.*?(?:pack\s+of|pk\s+of)\s*{_GUARD}(?P<mult>\d+)"
)
_RE_PACK_PREFIX = re.compile(
    rf"(?:pack\s+of|pk\s+of)\s*{_GUARD}(?P<mult>\d+)\s*[\(\-,:\s]*{_GUARD}(?P<amt>{_NUM_PAT})\s*(?P<unit>{_PHYS_U}){_END}"
)
_RE_SINGLE = re.compile(rf"{_GUARD}(?P<amt>{_NUM_PAT})\s*(?P<unit>{_ALL_U}){_END}")
_RE_NEG = re.compile(
    rf"(?:^|[(\[,;]|[x\u00d7/]|(?:pack|pk)\s+of)\s*-\s*\d"
    rf"|-\s*\d+(?:\.\d+)?\s*(?:[x\u00d7]|(?:{_CNT_U})\s*/)"
)

_ALLOWED_FIELDS = {
    "retailer",
    "external_sku",
    "name",
    "brand",
    "category",
    "shelf_price",
    "promo_price",
    "weight_raw",
    "observed_at",
    "source_sha256",
    "region",
    "is_synthetic",
}
_REQUIRED_FIELDS = {
    "retailer",
    "external_sku",
    "name",
    "category",
    "weight_raw",
    "observed_at",
    "source_sha256",
}
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def make_synthetic_event_json(
    *,
    retailer: str = "synthetic",
    external_sku: str = "syn-sku-1",
    name: str = "Fictional Cereal",
    brand: str = "Fictional Mills",
    category: str = "snacks",
    weight_raw: str = "16 oz",
    shelf_price: float | None = 4.0,
    promo_price: float | None = None,
    observed_at: datetime | str = datetime(2026, 12, 2, tzinfo=UTC),
    region: str = "synthetic",
    is_synthetic: bool = True,
    source_sha256: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> str:
    """Build an explicit synthetic USD test payload with deterministic digest."""
    ts = observed_at.isoformat() if isinstance(observed_at, datetime) else observed_at
    payload: dict[str, Any] = {
        "retailer": retailer,
        "external_sku": external_sku,
        "name": name,
        "brand": brand,
        "category": category,
        "shelf_price": shelf_price,
        "promo_price": promo_price,
        "weight_raw": weight_raw,
        "observed_at": ts,
        "region": region,
        "is_synthetic": is_synthetic,
    }
    if extra_fields:
        payload.update(extra_fields)
    if source_sha256 is None:
        digest_body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        source_sha256 = hashlib.sha256(digest_body.encode("utf-8")).hexdigest()
    payload["source_sha256"] = source_sha256
    return json.dumps(payload, separators=(",", ":"))


@dataclass
class FaultPoint:
    """Scheduled one-shot failure triggered on the N-th matching call."""

    target: Literal["pg", "cassandra", "redis", "dlq"]
    stage: str
    trigger_call: int = 1
    message: str = "Injected sink fault"
    seen_calls: int = 0
    fired: bool = False

    def check(self, stage: str) -> None:
        if self.fired or self.stage != stage:
            return
        self.seen_calls += 1
        if self.seen_calls == self.trigger_call:
            self.fired = True
            raise RuntimeError(self.message)


class FaultyDatabase:
    """Connection wrapper over streaming_fakes.Database with stage-scoped faults."""

    def __init__(self, inner: Database | None = None) -> None:
        self.inner = inner or Database()
        self.faults: list[FaultPoint] = []
        self.stage_counts: dict[str, int] = {}

    def schedule_fault(self, stage: str, trigger_call: int = 1, message: str | None = None) -> None:
        self.faults.append(
            FaultPoint("pg", stage, trigger_call, message or f"Simulated PG fault at {stage}")
        )

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.inner.transaction():
            yield

    @staticmethod
    def classify_query(query: str) -> str:
        if query.startswith("INSERT INTO products"):
            return "pg_product_upsert"
        if query.startswith("SELECT weight_raw"):
            return "pg_scd2_select"
        if query.startswith("UPDATE product_package_scd2"):
            return "pg_scd2_update"
        if query.startswith("INSERT INTO product_package_scd2"):
            return "pg_scd2_insert"
        if query.startswith("INSERT INTO stream_price_observations"):
            return "pg_obs_insert"
        if query.startswith("SELECT event_fingerprint"):
            return "pg_obs_select"
        if query.startswith(
            ("SELECT MAX", "SELECT product_id, region, shelf_price", "WITH history")
        ):
            return "pg_refresh_query"
        return "pg_other"

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Cursor:
        stage = self.classify_query(query)
        self.stage_counts[stage] = self.stage_counts.get(stage, 0) + 1
        for fault in self.faults:
            fault.check(stage)
        return self.inner.execute(query, params)


class FaultyCassandra:
    """Session wrapper over streaming_fakes.Cassandra with call-indexed faults."""

    def __init__(self, inner: Cassandra | None = None) -> None:
        self.inner = inner or Cassandra()
        self.faults: list[FaultPoint] = []
        self.physical_writes: list[tuple[Any, ...]] = []

    def schedule_fault(self, trigger_call: int = 1, message: str | None = None) -> None:
        self.faults.append(
            FaultPoint(
                "cassandra",
                "cassandra_execute",
                trigger_call,
                message or "Simulated Cassandra outage",
            )
        )

    def prepare(self, query: str) -> str:
        return self.inner.prepare(query)

    def execute(self, statement: Any, parameters: tuple[Any, ...]) -> None:
        for fault in self.faults:
            fault.check("cassandra_execute")
        self.inner.execute(statement, parameters)
        self.physical_writes.append(parameters)


class FaultyRedis:
    """Client wrapper over streaming_fakes.Redis with call-indexed faults."""

    def __init__(self, inner: Redis | None = None) -> None:
        self.inner = inner or Redis()
        self.faults: list[FaultPoint] = []
        self.eval_calls: list[tuple[str, tuple[Any, ...]]] = []

    def schedule_fault(self, trigger_call: int = 1, message: str | None = None) -> None:
        self.faults.append(
            FaultPoint("redis", "redis_eval", trigger_call, message or "Simulated Redis outage")
        )

    def eval(self, script: str, numkeys: int, *args: Any) -> int:
        assert numkeys == 1
        assert len(args) >= 3
        assert isinstance(args[0], str) and args[0].startswith("sd:feat:v1:")
        assert args[2] == 86400
        for fault in self.faults:
            fault.check("redis_eval")
        self.eval_calls.append((args[0], args[1:]))
        return self.inner.eval(script, numkeys, *args)


class FaultyProducerTransport:
    """Fake Kafka producer transport supporting DLQ send/flush fault injection."""

    def __init__(self) -> None:
        self.deliveries: list[tuple[str, str, dict[str, Any]]] = []
        self.faults: list[FaultPoint] = []

    def schedule_fault(
        self, stage: Literal["dlq_send", "dlq_flush"] = "dlq_send", trigger_call: int = 1
    ) -> None:
        self.faults.append(
            FaultPoint("dlq", stage, trigger_call, f"Simulated DLQ fault at {stage}")
        )

    def send(self, topic: str, key: bytes, value: bytes) -> None:
        for fault in self.faults:
            fault.check("dlq_send")
        self.deliveries.append((topic, key.decode("utf-8"), json.loads(value.decode("utf-8"))))
        return None

    def flush(self) -> None:
        for fault in self.faults:
            fault.check("dlq_flush")


def make_dlq_sink(
    transport: FaultyProducerTransport | None = None,
) -> tuple[KafkaDeadLetterSink, FaultyProducerTransport]:
    """Create a real KafkaDeadLetterSink backed by a FaultyProducerTransport."""
    tx = transport or FaultyProducerTransport()
    return KafkaDeadLetterSink(tx), tx


@dataclass(frozen=True)
class OraclePrepared:
    retailer: str
    external_sku: str
    name: str
    brand: str
    category: str
    shelf_price: float | None
    promo_price: float | None
    weight_raw: str
    weight_normalized: float
    base_unit: BaseUnit
    observed_at: datetime
    source_sha256: str
    region: str
    is_synthetic: bool
    fingerprint: str


@dataclass
class OraclePackageVersion:
    weight_raw: str
    weight_normalized: float
    base_unit: BaseUnit
    valid_from: datetime
    valid_to: datetime | None
    is_current: bool
    source_sha256: str


@dataclass(frozen=True)
class OracleObservation:
    retailer: str
    external_sku: str
    region: str
    observed_at: datetime
    shelf_price: float | None
    promo_price: float | None
    weight_raw: str
    weight_normalized: float
    base_unit: BaseUnit
    source_sha256: str
    is_synthetic: bool
    fingerprint: str


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-finite JSON constant: {token}")


def _parse_num_token(token: str) -> float:
    cleaned = token.replace(" ", "")
    if "/" in cleaned:
        num, den = cleaned.split("/", 1)
        denominator = float(den)
        if denominator == 0.0:
            raise ValueError("Zero denominator")
        return float(num) / denominator
    return float(cleaned)


def independent_normalize_size(weight_raw: str) -> tuple[float | None, BaseUnit | None]:
    """Independently parse and convert weight_raw to canonical base units."""
    if not weight_raw:
        return None, None
    text = re.sub(r"\s+", " ", weight_raw.lower().strip())
    if not text or _RE_NEG.search(text):
        return None, None
    raw_amount: float | None = None
    unit: str | None = None
    try:
        for pattern in (_RE_SLASH, _RE_MULT, _RE_PACK_SUFFIX, _RE_PACK_PREFIX):
            match = pattern.search(text)
            if match:
                raw_amount = float(match.group("mult")) * _parse_num_token(match.group("amt"))
                unit = match.group("unit").strip()
                break
        if raw_amount is None:
            single = _RE_SINGLE.search(text)
            if single:
                raw_amount = _parse_num_token(single.group("amt"))
                unit = single.group("unit").strip()
    except (ValueError, OverflowError):
        return None, None

    if raw_amount is None or unit is None or not math.isfinite(raw_amount) or raw_amount <= 0:
        return None, None
    if unit in _GRAM_FACTORS:
        val, base = raw_amount * _GRAM_FACTORS[unit], "g"
    elif unit in _ML_FACTORS:
        val, base = raw_amount * _ML_FACTORS[unit], "ml"
    elif unit in _COUNT_UNITS:
        val, base = raw_amount, "ct"
    else:
        return None, None
    if not math.isfinite(val):
        return None, None
    rounded = round(val, 4)
    if rounded <= 0:
        return None, None
    return rounded, base  # type: ignore[return-value]


def _format_utc_z(dt: datetime) -> str:
    if dt.microsecond == 0:
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def independent_validate(
    raw: str, allow_synthetic: bool = False
) -> tuple[OraclePrepared | None, str | None]:
    """Independently validate a raw JSON event against docs/DATA_CONTRACT.md."""
    try:
        obj = json.loads(raw, parse_constant=_reject_json_constant)
    except (ValueError, TypeError):
        return None, "invalid_contract"
    if not isinstance(obj, dict):
        return None, "invalid_contract"
    if set(obj) - _ALLOWED_FIELDS or not _REQUIRED_FIELDS.issubset(obj):
        return None, "invalid_contract"

    for key in (
        "retailer",
        "external_sku",
        "name",
        "category",
        "weight_raw",
        "observed_at",
        "source_sha256",
    ):
        if not isinstance(obj[key], str) or len(obj[key]) < 1:
            return None, "invalid_contract"
    if len(obj["retailer"]) > 64 or len(obj["external_sku"]) > 64 or len(obj["category"]) > 64:
        return None, "invalid_contract"

    brand = obj.get("brand", "")
    region = obj.get("region", "unknown")
    is_synthetic = obj.get("is_synthetic", False)
    if not isinstance(brand, str) or not isinstance(region, str) or len(region) < 1:
        return None, "invalid_contract"
    if not isinstance(is_synthetic, bool):
        return None, "invalid_contract"
    for _key, val in (
        ("retailer", obj["retailer"]),
        ("external_sku", obj["external_sku"]),
        ("name", obj["name"]),
        ("category", obj["category"]),
        ("region", region),
    ):
        if not val.strip():
            return None, "invalid_contract"

    if not _SHA256_RE.match(obj["source_sha256"]):
        return None, "invalid_contract"

    parsed_prices: dict[str, float | None] = {}
    for price_key in ("shelf_price", "promo_price"):
        val = obj.get(price_key)
        if val is None:
            parsed_prices[price_key] = None
        elif isinstance(val, bool) or not isinstance(val, (int, float)):
            return None, "invalid_contract"
        else:
            fval = float(val)
            if not math.isfinite(fval) or fval < 0:
                return None, "invalid_contract"
            parsed_prices[price_key] = fval

    try:
        dt = datetime.fromisoformat(obj["observed_at"])
    except ValueError:
        return None, "invalid_contract"
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None, "invalid_contract"
    dt = dt.astimezone(UTC)
    dt = dt.replace(microsecond=(dt.microsecond // 1000) * 1000)

    if is_synthetic and not allow_synthetic:
        return None, "synthetic_disabled"
    if is_synthetic and (region != "synthetic" or obj["retailer"] != "synthetic"):
        return None, "synthetic_provenance_mismatch"
    if not is_synthetic and (region == "synthetic" or obj["retailer"] == "synthetic"):
        return None, "synthetic_label_missing"

    weight_norm, base_unit = independent_normalize_size(obj["weight_raw"])
    if weight_norm is None or base_unit is None:
        return None, "unparseable_size"

    canonical = {
        "brand": brand,
        "category": obj["category"],
        "external_sku": obj["external_sku"],
        "is_synthetic": is_synthetic,
        "name": obj["name"],
        "observed_at": _format_utc_z(dt),
        "promo_price": parsed_prices["promo_price"],
        "region": region,
        "retailer": obj["retailer"],
        "shelf_price": parsed_prices["shelf_price"],
        "source_sha256": obj["source_sha256"],
        "weight_raw": obj["weight_raw"],
    }
    fp = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return (
        OraclePrepared(
            retailer=obj["retailer"],
            external_sku=obj["external_sku"],
            name=obj["name"],
            brand=brand,
            category=obj["category"],
            shelf_price=parsed_prices["shelf_price"],
            promo_price=parsed_prices["promo_price"],
            weight_raw=obj["weight_raw"],
            weight_normalized=weight_norm,
            base_unit=base_unit,
            observed_at=dt,
            source_sha256=obj["source_sha256"],
            region=region,
            is_synthetic=is_synthetic,
            fingerprint=fp,
        ),
        None,
    )


@dataclass
class OracleDlqRecord:
    topic: str
    partition: int
    offset: int
    raw: str
    reason: str


@dataclass
class ReplayOracle:
    """Independent reference state model for streaming replay verification."""

    packages: dict[tuple[str, str], list[OraclePackageVersion]] = field(default_factory=dict)
    observations: dict[tuple[str, str, str, datetime], OracleObservation] = field(
        default_factory=dict
    )
    dlq_records: list[OracleDlqRecord] = field(default_factory=list)
    total_physical_accepted: int = 0
    total_physical_rejected: int = 0

    def apply_batch(
        self, records: list[KafkaRecord], allow_synthetic: bool = False
    ) -> tuple[int, int]:
        """Apply one completed batch using independent contract semantics."""
        valid: list[tuple[OraclePrepared, KafkaRecord]] = []
        rejected = 0
        for rec in records:
            prep, reason = independent_validate(rec.raw, allow_synthetic)
            if prep is None:
                self.dlq_records.append(
                    OracleDlqRecord(
                        rec.topic, rec.partition, rec.offset, rec.raw, reason or "invalid_contract"
                    )
                )
                rejected += 1
            else:
                valid.append((prep, rec))

        written = 0
        for prep, rec in sorted(
            valid,
            key=lambda item: (
                item[0].observed_at,
                item[0].external_sku,
                item[0].region,
                item[1].topic,
                item[1].partition,
                item[1].offset,
            ),
        ):
            obs_key = (prep.retailer, prep.external_sku, prep.region, prep.observed_at)
            existing_obs = self.observations.get(obs_key)
            if existing_obs is not None:
                if existing_obs.fingerprint != prep.fingerprint:
                    self.dlq_records.append(
                        OracleDlqRecord(
                            rec.topic,
                            rec.partition,
                            rec.offset,
                            rec.raw,
                            "conflicting_observation_identity",
                        )
                    )
                    rejected += 1
                else:
                    # An already-committed exact observation identity replays idempotently.
                    written += 1
                continue

            prod_key = (prep.retailer, prep.external_sku)
            versions = self.packages.setdefault(prod_key, [])
            if not versions:
                versions.append(
                    OraclePackageVersion(
                        weight_raw=prep.weight_raw,
                        weight_normalized=prep.weight_normalized,
                        base_unit=prep.base_unit,
                        valid_from=prep.observed_at,
                        valid_to=None,
                        is_current=True,
                        source_sha256=prep.source_sha256,
                    )
                )
            else:
                current = versions[-1]
                assert current.is_current
                if (
                    prep.observed_at < current.valid_from
                    or prep.source_sha256 == current.source_sha256
                    or (
                        prep.base_unit == current.base_unit
                        and math.isclose(
                            prep.weight_normalized,
                            current.weight_normalized,
                            rel_tol=1e-6,
                            abs_tol=1e-4,
                        )
                    )
                ):
                    pass
                elif prep.observed_at == current.valid_from:
                    self.dlq_records.append(
                        OracleDlqRecord(
                            rec.topic,
                            rec.partition,
                            rec.offset,
                            rec.raw,
                            "conflicting_package_time",
                        )
                    )
                    rejected += 1
                    continue
                else:
                    current.valid_to = prep.observed_at
                    current.is_current = False
                    versions.append(
                        OraclePackageVersion(
                            weight_raw=prep.weight_raw,
                            weight_normalized=prep.weight_normalized,
                            base_unit=prep.base_unit,
                            valid_from=prep.observed_at,
                            valid_to=None,
                            is_current=True,
                            source_sha256=prep.source_sha256,
                        )
                    )

            self.observations[obs_key] = OracleObservation(
                retailer=prep.retailer,
                external_sku=prep.external_sku,
                region=prep.region,
                observed_at=prep.observed_at,
                shelf_price=prep.shelf_price,
                promo_price=prep.promo_price,
                weight_raw=prep.weight_raw,
                weight_normalized=prep.weight_normalized,
                base_unit=prep.base_unit,
                source_sha256=prep.source_sha256,
                is_synthetic=prep.is_synthetic,
                fingerprint=prep.fingerprint,
            )
            written += 1

        self.total_physical_accepted += written
        self.total_physical_rejected += rejected
        return written, rejected

    def exact_repricing_counts(
        self, window_days: int = 30
    ) -> tuple[datetime | None, dict[tuple[str, str], int], int]:
        """Compute exact per-product 30-day repricing counts and total window reprices."""
        if not self.observations:
            return None, {}, 0
        as_of = max(obs.observed_at for obs in self.observations.values())
        cutoff = utc_day(as_of) - timedelta(days=window_days - 1)
        by_store: dict[tuple[str, str, str], list[tuple[datetime, Decimal]]] = {}
        products_with_price: set[tuple[str, str]] = set()
        for obs in self.observations.values():
            if obs.shelf_price is not None:
                prod_key = (obs.retailer, obs.external_sku)
                products_with_price.add(prod_key)
                by_store.setdefault((obs.retailer, obs.external_sku, obs.region), []).append(
                    (obs.observed_at, Decimal(str(obs.shelf_price)))
                )
        counts: dict[tuple[str, str], int] = {p: 0 for p in products_with_price}
        total_reprices = 0
        for (retailer, sku, _region), events in by_store.items():
            events.sort(key=lambda item: item[0])
            for idx in range(1, len(events)):
                prev_price = events[idx - 1][1]
                cur_ts, cur_price = events[idx]
                if utc_day(cur_ts) >= cutoff and abs(cur_price - prev_price) > Decimal("0.005"):
                    counts[(retailer, sku)] += 1
                    total_reprices += 1
        return as_of, counts, total_reprices

    def expected_weight_delta_pct(self, prod_key: tuple[str, str]) -> float | None:
        versions = self.packages.get(prod_key, [])
        if len(versions) < 2:
            return None
        prev, cur = versions[-2], versions[-1]
        if prev.base_unit != cur.base_unit:
            return None
        return (cur.weight_normalized / prev.weight_normalized - 1.0) * 100.0


def assert_postgres_scd2_invariants(db: Database) -> list[str]:
    """Verify structural SCD2 invariants on Postgres fake state, returning violations."""
    violations: list[str] = []
    for pid, versions in db.packages.items():
        open_rows = [v for v in versions if v["current"]]
        if len(open_rows) != 1:
            violations.append(f"product_id={pid} has {len(open_rows)} open SCD2 versions")
        ordered = sorted(versions, key=lambda v: v["state"][3])
        for idx, row in enumerate(ordered):
            valid_from = row["state"][3]
            valid_to = row["valid_to"]
            is_cur = row["current"]
            if is_cur and valid_to is not None:
                violations.append(f"product_id={pid} current row has non-null valid_to={valid_to}")
            if not is_cur and valid_to is None:
                violations.append(f"product_id={pid} closed row has null valid_to")
            if valid_to is not None and valid_to <= valid_from:
                violations.append(
                    f"product_id={pid} invalid window "
                    f"valid_to={valid_to} <= valid_from={valid_from}"
                )
            if idx + 1 < len(ordered):
                next_from = ordered[idx + 1]["state"][3]
                if valid_to != next_from:
                    violations.append(
                        f"product_id={pid} gap/overlap "
                        f"valid_to={valid_to} != next valid_from={next_from}"
                    )
    return violations


def assert_converged_state(
    oracle: ReplayOracle,
    db: Database,
    cassandra: Cassandra,
    redis: Redis,
    dlq_transport: FaultyProducerTransport,
) -> list[str]:
    """Compare all converged sinks against the independent ReplayOracle."""
    violations = assert_postgres_scd2_invariants(db)

    # 1. Product bijection and SCD2 histories
    if set(db.products) != set(oracle.packages):
        violations.append(
            f"product set mismatch: db={sorted(db.products)} oracle={sorted(oracle.packages)}"
        )
        return violations

    for prod_key, pid in db.products.items():
        actual_versions = db.packages.get(pid, [])
        expected_versions = oracle.packages[prod_key]
        if len(actual_versions) != len(expected_versions):
            violations.append(
                f"{prod_key} SCD2 version count {len(actual_versions)} != {len(expected_versions)}"
            )
            continue
        for act, exp in zip(actual_versions, expected_versions, strict=True):
            st = act["state"]
            if (
                st[0] != exp.weight_raw
                or not math.isclose(float(st[1]), exp.weight_normalized, rel_tol=1e-9, abs_tol=1e-9)
                or st[2] != exp.base_unit
                or st[3] != exp.valid_from
                or st[4] != exp.source_sha256
                or act["current"] != exp.is_current
                or act["valid_to"] != exp.valid_to
            ):
                violations.append(f"{prod_key} SCD2 row mismatch: actual={act} expected={exp}")

    # 2. Postgres stream_price_observations vs Cassandra shrinkflation.price_observations
    expected_obs_by_key: dict[tuple[int, str, datetime], OracleObservation] = {}
    for (retailer, sku, region, obs_at), obs in oracle.observations.items():
        pid = db.products[(retailer, sku)]
        expected_obs_by_key[(pid, region, obs_at)] = obs

    if set(db.observations) != set(expected_obs_by_key):
        violations.append(
            f"PG observation key count {len(db.observations)} != oracle {len(expected_obs_by_key)}"
        )
    if set(cassandra.values) != set(expected_obs_by_key):
        violations.append(
            f"Cassandra key count {len(cassandra.values)} != oracle {len(expected_obs_by_key)}"
        )

    for key, exp_obs in expected_obs_by_key.items():
        pg_row = db.observations.get(key)
        if pg_row is not None and (
            pg_row[4] != exp_obs.fingerprint or pg_row[3] != exp_obs.shelf_price
        ):
            violations.append(f"PG observation mismatch for {key}: {pg_row} vs {exp_obs}")
        cass_row = cassandra.values.get(key)
        if cass_row is not None:
            exp_weight = Decimal(str(exp_obs.weight_normalized))
            exp_price = (
                Decimal(str(exp_obs.shelf_price)) if exp_obs.shelf_price is not None else None
            )
            exp_unit_price = exp_price / exp_weight if exp_price is not None else None
            exp_ts_us = int(round(exp_obs.observed_at.timestamp() * 1000)) * 1000
            if (
                cass_row[3] != exp_obs.retailer
                or cass_row[4] != exp_price
                or cass_row[6] != exp_weight
                or cass_row[7] != exp_obs.base_unit
                or cass_row[8] != exp_unit_price
                or cass_row[9] != exp_obs.source_sha256
                or cass_row[10] != exp_ts_us
            ):
                violations.append(f"Cassandra value mismatch for {key}: {cass_row}")

    # 3. Redis features vs independent exact counts and package deltas
    as_of, exact_counts, total_reprices = oracle.exact_repricing_counts()
    if as_of is not None:
        expected_as_of_str = as_of.astimezone(UTC).isoformat(timespec="milliseconds")
        for prod_key, pid in db.products.items():
            redis_key = f"sd:feat:v1:{pid}"
            entry = redis.values.get(redis_key)
            if entry is None:
                violations.append(f"Missing Redis key {redis_key}")
                continue
            if entry.get("as_of_utc") != expected_as_of_str:
                violations.append(
                    f"Redis {redis_key} as_of_utc={entry.get('as_of_utc')} != {expected_as_of_str}"
                )
            if redis.ttls.get(redis_key) != 86400:
                violations.append(f"Redis {redis_key} ttl={redis.ttls.get(redis_key)} != 86400")

            exp_delta = oracle.expected_weight_delta_pct(prod_key)
            if exp_delta is None:
                if "weight_delta_pct" in entry:
                    violations.append(f"Redis {redis_key} has unexpected weight_delta_pct")
            else:
                if "weight_delta_pct" not in entry or not math.isclose(
                    float(entry["weight_delta_pct"]), exp_delta, rel_tol=1e-9, abs_tol=1e-9
                ):
                    violations.append(
                        f"Redis {redis_key} weight_delta_pct="
                        f"{entry.get('weight_delta_pct')} != {exp_delta}"
                    )

            exact_count = exact_counts.get(prod_key)
            if exact_count is None:
                if "cms_reprice_30d" in entry:
                    violations.append(
                        f"Redis {redis_key} has cms_reprice_30d for price-less product"
                    )
            else:
                if "cms_reprice_30d" not in entry:
                    violations.append(f"Redis {redis_key} missing cms_reprice_30d")
                else:
                    est = int(entry["cms_reprice_30d"])
                    if est < exact_count:
                        violations.append(
                            f"CMS underestimated for {prod_key}: est={est} < exact={exact_count}"
                        )
                    if est > total_reprices:
                        violations.append(
                            f"CMS exceeded total window reprices for {prod_key}: "
                            f"est={est} > total={total_reprices}"
                        )

    # 4. Logical DLQ identities (at-least-once physical deliveries allowed)
    expected_dlq_identities = {
        (f"{r.topic}:{r.partition}:{r.offset}", r.reason, r.raw) for r in oracle.dlq_records
    }
    actual_dlq_identities = {
        (dlq_key, payload["reason"], payload["raw_value"])
        for dlq_topic, dlq_key, payload in dlq_transport.deliveries
        if dlq_topic == "retail-events-dlq"
    }
    for dlq_topic, dlq_key, payload in dlq_transport.deliveries:
        if dlq_topic != "retail-events-dlq":
            violations.append(f"Unexpected DLQ topic {dlq_topic}")
        expected_key = (
            f"{payload['source_topic']}:{payload['source_partition']}:{payload['source_offset']}"
        )
        if dlq_key != expected_key:
            violations.append(f"DLQ key {dlq_key} != {expected_key}")
    if actual_dlq_identities != expected_dlq_identities:
        violations.append(
            f"DLQ logical identities mismatch: actual={len(actual_dlq_identities)} "
            f"expected={len(expected_dlq_identities)} "
            f"extra={actual_dlq_identities - expected_dlq_identities} "
            f"missing={expected_dlq_identities - actual_dlq_identities}"
        )

    return violations
