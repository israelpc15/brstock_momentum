"""Position metrics from the real trade ledger. Average price is never inferred from the quote."""

from __future__ import annotations

from app.config import Settings
from app.models.schemas import Bar, PositionSnapshot
from app.persistence.database import Holding, Trade
from app.ticker import normalize_ticker


class PositionAnalysisService:
    def __init__(self, settings: Settings, session_factory):
        self.settings = settings
        self.session_factory = session_factory

    def analyze(self, ticker: str, price: float, bars: list[Bar], tactical_sold: float = 0.0) -> PositionSnapshot:
        symbol = normalize_ticker(ticker).symbol
        session = self.session_factory()
        try:
            trades = (
                session.query(Trade)
                .filter(Trade.ticker == symbol)
                .order_by(Trade.traded_at.asc(), Trade.id.asc())
                .all()
            )
            holding = session.get(Holding, symbol)
        finally:
            session.close()

        quantity, average, first_buy = _ledger(trades)
        if quantity <= 0 or average is None:
            return PositionSnapshot(has_position=False)

        reference = holding.reference_quantity if holding and holding.reference_quantity else quantity
        core_qty = reference * self.settings.core_percent
        tactical_qty = max(0.0, quantity - core_qty)
        max_sellable = min(tactical_qty, max(0.0, quantity - core_qty))
        potential_rebuy = max(0.0, tactical_sold)

        distance = price / average - 1.0
        high_since, return_since = _since_entry(bars, first_buy, price)
        return PositionSnapshot(
            has_position=True,
            quantity=quantity,
            average_price=average,
            distance_from_avg=distance,
            pnl_pct=distance,
            pnl_value=(price - average) * quantity,
            high_since_entry=high_since,
            return_since_entry=return_since,
            first_buy_date=first_buy,
            core_quantity=core_qty,
            tactical_quantity=tactical_qty,
            max_sellable=max_sellable,
            potential_rebuy=potential_rebuy,
            reference_quantity=reference,
        )

    def add_holding(self, ticker: str, quantity: float | None, average_price: float | None) -> None:
        symbol = normalize_ticker(ticker).symbol
        session = self.session_factory()
        try:
            holding = session.get(Holding, symbol) or Holding(ticker=symbol)
            session.merge(holding)
            session.commit()
            if quantity and average_price:
                from datetime import timezone
                from app.domain import utcnow

                session.add(
                    Trade(
                        ticker=symbol,
                        side="buy",
                        quantity=quantity,
                        price=average_price,
                        traded_at=utcnow(),
                    )
                )
                holding = session.get(Holding, symbol)
                if holding and not holding.reference_quantity:
                    holding.reference_quantity = quantity
                session.commit()
        finally:
            session.close()

    def remove_holding(self, ticker: str) -> None:
        symbol = normalize_ticker(ticker).symbol
        session = self.session_factory()
        try:
            holding = session.get(Holding, symbol)
            if holding:
                session.delete(holding)
            session.query(Trade).filter(Trade.ticker == symbol).delete()
            session.commit()
        finally:
            session.close()

    def add_trade(self, ticker: str, side: str, quantity: float, price: float, traded_at) -> None:
        symbol = normalize_ticker(ticker).symbol
        side = side.lower()
        if side not in {"buy", "sell"}:
            raise ValueError("Lado da negociação deve ser buy ou sell.")
        if quantity <= 0 or price <= 0:
            raise ValueError("Quantidade e preço devem ser positivos.")
        session = self.session_factory()
        try:
            holding = session.get(Holding, symbol) or Holding(ticker=symbol)
            session.merge(holding)
            session.add(
                Trade(
                    ticker=symbol,
                    side=side,
                    quantity=quantity,
                    price=price,
                    traded_at=traded_at,
                )
            )
            session.flush()
            holding = session.get(Holding, symbol)
            trades = session.query(Trade).filter(Trade.ticker == symbol).all()
            qty, _, _ = _ledger(trades)
            if holding and (holding.reference_quantity is None or holding.reference_quantity < qty):
                holding.reference_quantity = qty
            session.commit()
        finally:
            session.close()

    def list_tickers(self) -> list[str]:
        session = self.session_factory()
        try:
            return [row.ticker for row in session.query(Holding).order_by(Holding.ticker.asc()).all()]
        finally:
            session.close()


def _ledger(trades: list[Trade]) -> tuple[float, float | None, str | None]:
    quantity = 0.0
    average = None
    first_buy = None
    for trade in trades:
        if trade.side == "buy":
            if first_buy is None:
                first_buy = trade.traded_at.date().isoformat() if hasattr(trade.traded_at, "date") else str(trade.traded_at)[:10]
            if quantity <= 0 or average is None:
                average = trade.price
                quantity = trade.quantity
            else:
                average = (average * quantity + trade.price * trade.quantity) / (quantity + trade.quantity)
                quantity += trade.quantity
        elif trade.side == "sell":
            quantity = max(0.0, quantity - trade.quantity)
            if quantity == 0:
                average = None
    return quantity, average, first_buy


def _since_entry(bars: list[Bar], first_buy: str | None, price: float) -> tuple[float | None, float | None]:
    if not first_buy:
        return None, None
    window = [b.close for b in bars if b.date >= first_buy]
    if not window:
        return None, None
    high = max(window)
    start = window[0]
    ret = price / start - 1.0 if start else None
    return high, ret
