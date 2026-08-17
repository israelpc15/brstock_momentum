"""CLI: python -m app.cli.backtest --ticker FIQE3"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.container import build_analysis_service  # noqa: E402
from app.ticker import normalize_ticker  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backtest de estratégias táticas (sem overfitting).")
    parser.add_argument("--ticker", required=True, help="Ticker B3, ex.: FIQE3")
    parser.add_argument("--json", action="store_true", help="Imprime JSON completo")
    args = parser.parse_args(argv)
    symbol = normalize_ticker(args.ticker).symbol
    service = build_analysis_service()
    result = service.run_backtest(symbol)
    if args.json:
        print(json.dumps(result.model_dump(), indent=2, ensure_ascii=False))
        return 0
    print(f"Backtest {result.ticker}  {result.start} → {result.end}")
    print(f"Caixa inicial: {result.initial_cash:.2f}")
    print()
    header = f"{'estratégia':22} {'final':>12} {'retorno':>9} {'CAGR':>8} {'vol':>8} {'DD':>8} {'ops':>5}"
    print(header)
    print("-" * len(header))
    for row in result.strategies:
        cagr = f"{row.cagr*100:.1f}%" if row.cagr is not None else "n/d"
        vol = f"{row.volatility*100:.1f}%" if row.volatility is not None else "n/d"
        dd = f"{row.max_drawdown*100:.1f}%" if row.max_drawdown is not None else "n/d"
        print(
            f"{row.strategy:22} {row.final_equity:12.2f} {row.total_return*100:8.1f}% "
            f"{cagr:>8} {vol:>8} {dd:>8} {row.trades:5d}"
        )
    print()
    for note in result.notes:
        print(f"- {note}")
    print()
    print("Como executar: cd backend && python -m app.cli.backtest --ticker FIQE3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
