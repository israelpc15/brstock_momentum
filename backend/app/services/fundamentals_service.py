"""Optional fundamentals context. Never replaces momentum; missing fields stay None."""

from __future__ import annotations

from app.models.schemas import AssetInfo, FundamentalsContext


class FundamentalsService:
    def from_asset_info(self, info: AssetInfo | None) -> FundamentalsContext | None:
        if info is None:
            return None
        extras = info.extras or {}
        ctx = FundamentalsContext(
            revenue_growth=_as_ratio(extras.get("revenue_growth")),
            earnings_growth=_as_ratio(extras.get("earnings_growth")),
            roe=_as_ratio(extras.get("roe") or extras.get("returnOnEquity")),
            margin=_as_ratio(extras.get("margin") or extras.get("profitMargins")),
            debt=_as_ratio(extras.get("debt")),
            pe=_as_number(extras.get("pe") or extras.get("trailingPE")),
            ev_ebitda=_as_number(extras.get("ev_ebitda") or extras.get("enterpriseToEbitda")),
            dividend_yield=_as_ratio(extras.get("dividend_yield") or extras.get("dividendYield")),
            source=None,
            notes=[],
        )
        if all(getattr(ctx, field) is None for field in ctx.model_fields if field not in {"source", "notes"}):
            return None
        ctx.source = "provider"
        return ctx


def _as_number(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _as_ratio(value) -> float | None:
    number = _as_number(value)
    if number is None:
        return None
    # Status Invest percentages come as 12.17 meaning 12.17%; Yahoo ROE often 0.12.
    if abs(number) > 1.5:
        return number / 100.0
    return number
