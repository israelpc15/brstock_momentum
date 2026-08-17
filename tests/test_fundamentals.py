from app.services.fundamentals_service import FundamentalsService
from app.models.schemas import AssetInfo
from app.services.recommendation_service import _fundamentals_note
from app.models.schemas import ScoreResult
from tests.factories import PETR4, PETR4_DY, PETR4_EARNINGS_GROWTH, PETR4_PE, PETR4_ROE


def test_fundamentals_are_optional_and_do_not_replace_scores():
    info = AssetInfo(
        ticker=PETR4,
        extras={
            "pe": PETR4_PE,
            "roe": PETR4_ROE,
            "dividend_yield": PETR4_DY,
            "earnings_growth": PETR4_EARNINGS_GROWTH,
        },
    )
    ctx = FundamentalsService().from_asset_info(info)
    assert ctx is not None
    assert ctx.pe == PETR4_PE
    sell = ScoreResult(score=82, band="x", factors=[], interpretation="")
    buy = ScoreResult(score=20, band="x", factors=[], interpretation="")
    note = _fundamentals_note(sell, buy, ctx)
    assert "realização tática" in note
    assert FundamentalsService().from_asset_info(None) is None
