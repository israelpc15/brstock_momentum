# Stocks Momentum — análise tática de compra e venda

Aplicação **FastAPI + Vue 3** para análise quantitativa de momentum e reversão. Não prevê se o preço vai subir ou cair e **não é recomendação financeira**.


## Stack

- Backend: Python 3.12, FastAPI, SQLAlchemy/SQLite, yfinance, httpx, BeautifulSoup
- Frontend: Vue 3 + Vite
- Testes: pytest (sem rede)

## Como executar

```bash
cd stocks_momentum
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env

# API
cd backend
PYTHONPATH=. uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

Abra [http://127.0.0.1:5173](http://127.0.0.1:5173). Digite `PETR4` e clique em **Adicionar à carteira**.

## Como executar o backtest

```bash
cd backend
PYTHONPATH=. python -m app.cli.backtest --ticker PETR4
PYTHONPATH=. python -m app.cli.backtest --ticker PETR4 --json
```

Ou `POST /api/backtest/PETR4` depois que o ativo tiver histórico local/Yahoo.

## Testes

```bash
cd stocks_momentum
source .venv/bin/activate
PYTHONPATH=backend pytest -q
```

## Fontes de dados

Ordem: **Yahoo Finance** → **Status Invest** (JSON `/acao/tickerprice` + HTML semântico) → **CSV/SQLite local**.

- Tickers B3 são normalizados em um único ponto (`PETR4` → `PETR4.SA`).
- Cache TTL 900s; atraso máximo 1 dia útil; `is_stale` nunca é omitido.
- `robots.txt` do Status Invest não bloqueia `/acoes`. Não há contorno de CAPTCHA/Cloudflare.
- Cálculos (MM, retornos, scores) são sempre internos a partir do OHLCV bruto.

## Fórmula dos scores

Cada componente produz um valor em 0–1. O score final é a média ponderada renormalizada × 100.

`score = Σ (c_i × w_i) / Σ w_disponíveis × 100`

Pesos padrão (configuráveis): curto 20, médio 20, longo 15, extensão 15, máxima 10, preço médio 20.

Sem posição, o peso do PM é redistribuído. O PM **nunca** é estimado pela cotação.

## Limitações

- Sem CSV local prévio, o fallback local só existe após o primeiro fetch bem-sucedido.
- Yahoo pode atrasar em feriados; a UI marca o dado como atrasado.
- Status Invest é fonte limitada (rate limit + circuit breaker). Histórico do endpoint público traz fechamento, não OHLC completo.
- Fundamentais são contexto, não motor de score.
- Backtest não otimiza parâmetros e não substitui análise fiscal.
