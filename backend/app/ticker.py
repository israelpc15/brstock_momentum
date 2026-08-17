"""Centralized ticker normalization. Frontend never needs the .SA suffix."""

from __future__ import annotations

import re
from dataclasses import dataclass

_B3_PATTERN = re.compile(r"^[A-Z]{4}\d{1,2}$")


@dataclass(frozen=True)
class NormalizedTicker:
    symbol: str
    provider_symbol: str
    is_b3: bool


def normalize_ticker(raw: str) -> NormalizedTicker:
    """Return the display symbol (FIQE3) and the Yahoo/provider symbol (FIQE3.SA)."""
    if raw is None or not str(raw).strip():
        raise ValueError("Ticker é obrigatório.")
    cleaned = str(raw).strip().upper().replace(" ", "")
    if cleaned.endswith(".SA"):
        cleaned = cleaned[:-3]
    is_b3 = bool(_B3_PATTERN.match(cleaned))
    provider = f"{cleaned}.SA" if is_b3 else cleaned
    return NormalizedTicker(symbol=cleaned, provider_symbol=provider, is_b3=is_b3)
