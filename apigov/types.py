from enum import Enum
from typing import List, Dict, Any


class Category(Enum):
    BREAKING = "BREAKING"
    FEATURE = "FEATURE"
    IMPROVEMENT = "IMPROVEMENT"
    DEPRECATION = "DEPRECATION"
    INTERNAL = "INTERNAL"


def normalize_risk(risk: str) -> str:
    if not risk:
        return "unknown"
    r = risk.strip().lower()
    if r in ("low", "medium", "high"):
        return r
    return "unknown"


Change = Dict[str, Any]
