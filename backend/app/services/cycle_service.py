"""Tactical cycle: track cycle high, drawdown and restart on a relevant new high."""

from __future__ import annotations

import json

from app.config import Settings
from app.models.schemas import CycleSnapshot, PositionSnapshot
from app.persistence.database import TacticalCycle
from app.ticker import normalize_ticker


class CycleService:
    def __init__(self, settings: Settings, session_factory):
        self.settings = settings
        self.session_factory = session_factory

    def update(self, ticker: str, price: float, session_date: str, position: PositionSnapshot) -> CycleSnapshot:
        symbol = normalize_ticker(ticker).symbol
        db = self.session_factory()
        try:
            cycle = (
                db.query(TacticalCycle)
                .filter(TacticalCycle.ticker == symbol, TacticalCycle.status == "open")
                .order_by(TacticalCycle.id.desc())
                .first()
            )
            if cycle is None:
                start_price = position.average_price if position.average_price else price
                cycle = TacticalCycle(
                    ticker=symbol,
                    started_at=position.first_buy_date or session_date,
                    cycle_high=max(start_price, price),
                    cycle_high_date=session_date,
                    status="open",
                    tactical_sold=0.0,
                )
                db.add(cycle)
            else:
                threshold = cycle.cycle_high * (1.0 + self.settings.cycle_new_high_percent)
                if price >= threshold or price >= cycle.cycle_high:
                    if price > cycle.cycle_high:
                        cycle.cycle_high = price
                        cycle.cycle_high_date = session_date
            db.commit()
            db.refresh(cycle)
            drawdown = price / cycle.cycle_high - 1.0 if cycle.cycle_high else None
            snapshot = CycleSnapshot(
                cycle_high=cycle.cycle_high,
                cycle_high_date=cycle.cycle_high_date,
                drawdown_from_high=drawdown,
                started_at=cycle.started_at,
                tactical_sold=cycle.tactical_sold or 0.0,
            )
            cycle.payload_json = json.dumps({"drawdown": drawdown, "price": price})
            db.commit()
            return snapshot
        finally:
            db.close()

    def register_tactical_sell(self, ticker: str, quantity: float) -> None:
        symbol = normalize_ticker(ticker).symbol
        db = self.session_factory()
        try:
            cycle = (
                db.query(TacticalCycle)
                .filter(TacticalCycle.ticker == symbol, TacticalCycle.status == "open")
                .order_by(TacticalCycle.id.desc())
                .first()
            )
            if cycle:
                cycle.tactical_sold = (cycle.tactical_sold or 0.0) + quantity
                db.commit()
        finally:
            db.close()
