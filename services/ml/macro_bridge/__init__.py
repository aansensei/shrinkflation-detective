"""Point-in-time macro data bridge for CPI and PPI series."""

from services.ml.macro_bridge.adapters import AlfredMacro, FixtureMacro, LocalParquetMacro
from services.ml.macro_bridge.interface import (
    SUPPORTED_SERIES,
    MacroObservation,
    PointInTimeMacro,
)

__all__ = [
    "AlfredMacro",
    "FixtureMacro",
    "LocalParquetMacro",
    "MacroObservation",
    "PointInTimeMacro",
    "SUPPORTED_SERIES",
]
