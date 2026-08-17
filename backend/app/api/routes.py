"""HTTP routes. Controllers do not compute indicators or scores."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.container import get_analysis_service, get_position_service
from app.domain import utcnow
from app.models.schemas import HoldingIn, HoldingOut, TradeIn
from app.services.analysis_service import AnalysisService
from app.services.position_analysis_service import PositionAnalysisService
from app.ticker import normalize_ticker

router = APIRouter()


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/portfolio")
def list_portfolio(
    analysis: AnalysisService = Depends(get_analysis_service),
    positions: PositionAnalysisService = Depends(get_position_service),
):
    rows = []
    for ticker in positions.list_tickers():
        try:
            result = analysis.analyze(ticker)
            rows.append(HoldingOut(ticker=ticker, analysis=result))
        except Exception as exc:  # noqa: BLE001
            rows.append(HoldingOut(ticker=ticker, error=str(exc)))
    return rows


@router.post("/portfolio", response_model=HoldingOut)
def add_holding(
    payload: HoldingIn,
    analysis: AnalysisService = Depends(get_analysis_service),
    positions: PositionAnalysisService = Depends(get_position_service),
):
    try:
        symbol = normalize_ticker(payload.ticker).symbol
        positions.add_holding(symbol, payload.quantity, payload.average_price)
        result = analysis.analyze(symbol)
        return HoldingOut(ticker=symbol, analysis=result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.delete("/portfolio/{ticker}")
def remove_holding(
    ticker: str,
    positions: PositionAnalysisService = Depends(get_position_service),
):
    try:
        symbol = normalize_ticker(ticker).symbol
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    positions.remove_holding(symbol)
    return {"ok": True, "ticker": symbol}


@router.post("/portfolio/{ticker}/trades")
def add_trade(
    ticker: str,
    payload: TradeIn,
    analysis: AnalysisService = Depends(get_analysis_service),
    positions: PositionAnalysisService = Depends(get_position_service),
):
    try:
        symbol = normalize_ticker(ticker).symbol
        positions.add_trade(symbol, payload.side, payload.quantity, payload.price, payload.traded_at or utcnow())
        return analysis.analyze(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/analysis/{ticker}")
def get_analysis(ticker: str, analysis: AnalysisService = Depends(get_analysis_service)):
    try:
        return analysis.analyze(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/analysis/{ticker}/history")
def get_history(ticker: str, analysis: AnalysisService = Depends(get_analysis_service)):
    try:
        symbol = normalize_ticker(ticker).symbol
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return analysis.history(symbol)


@router.post("/backtest/{ticker}")
def run_backtest(ticker: str, analysis: AnalysisService = Depends(get_analysis_service)):
    try:
        return analysis.run_backtest(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
