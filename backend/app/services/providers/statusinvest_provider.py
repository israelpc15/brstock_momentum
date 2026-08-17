"""Status Invest fallback. Scraping isolated here; business logic never imports httpx/bs4."""

from __future__ import annotations

import logging
import re
from datetime import datetime

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from app.domain import b3_close_datetime, utcnow
from app.models.schemas import AssetInfo, Bar, Quote
from app.services.providers.base import MarketDataProvider
from app.services.providers.resilience import CircuitBreaker, RateLimiter
from app.ticker import normalize_ticker

logger = logging.getLogger(__name__)

_BR_NUMBER = re.compile(r"-?\d+(?:\.\d{3})*(?:,\d+)?|-?\d+(?:\.\d+)?")

# Public JSON used by the Status Invest chart (daily closes). Preferred over CSS nth-child.
_PRICE_TYPE_DAILY = 4


class StatusInvestProvider(MarketDataProvider):
    name = "statusinvest"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.rate_limiter = RateLimiter(settings.statusinvest_min_interval_seconds)
        self.circuit = CircuitBreaker(
            settings.statusinvest_circuit_failures,
            settings.statusinvest_circuit_cooldown_seconds,
        )

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self.settings.statusinvest_user_agent,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
        }

    def _get(self, url: str, params: dict | None = None) -> httpx.Response | None:
        if not self.circuit.allow():
            logger.warning("Status Invest circuit open; skipping %s", url)
            return None
        self.rate_limiter.wait()
        last_error: Exception | None = None
        for attempt in range(self.settings.market_data_max_retries):
            try:
                with httpx.Client(
                    timeout=self.settings.market_data_request_timeout,
                    follow_redirects=True,
                    headers=self._headers(),
                ) as client:
                    response = client.get(url, params=params)
                if response.status_code in {401, 403, 429, 503}:
                    logger.warning(
                        "Status Invest blocked or limited (%s) for %s",
                        response.status_code,
                        url,
                    )
                    self.circuit.record_failure()
                    return None
                if "captcha" in response.text.lower() or "cloudflare" in response.text.lower() and response.status_code != 200:
                    logger.warning("Status Invest anti-bot page for %s", url)
                    self.circuit.record_failure()
                    return None
                response.raise_for_status()
                self.circuit.record_success()
                return response
            except httpx.HTTPError as exc:
                last_error = exc
                logger.info("Status Invest attempt %s failed: %s", attempt + 1, exc)
        self.circuit.record_failure()
        logger.warning("Status Invest unavailable: %s", last_error)
        return None

    def get_quote(self, ticker: str) -> Quote | None:
        normalized = normalize_ticker(ticker)
        html_quote = self._quote_from_html(normalized.symbol)
        bars = self.get_historical_data(normalized.symbol)
        last_bar = bars[-1] if bars else None
        price = html_quote.get("price") if html_quote else None
        if price is None and last_bar is not None:
            price = last_bar.close
        if price is None:
            return None
        session = last_bar.date if last_bar else utcnow().date().isoformat()
        market_ts = b3_close_datetime(datetime.fromisoformat(session).date())
        return Quote(
            ticker=normalized.symbol,
            provider_ticker=normalized.provider_symbol,
            price=float(price),
            currency="BRL",
            market_timestamp=market_ts,
            retrieved_at=utcnow(),
            provider=self.name,
            open=last_bar.open if last_bar else None,
            high=last_bar.high if last_bar else None,
            low=last_bar.low if last_bar else None,
            close=last_bar.close if last_bar else float(price),
            volume=last_bar.volume if last_bar else None,
        )

    def get_historical_data(
        self,
        ticker: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[Bar] | None:
        normalized = normalize_ticker(ticker)
        response = self._get(
            self.settings.statusinvest_price_url,
            params={"ticker": normalized.symbol, "type": _PRICE_TYPE_DAILY},
        )
        if response is None:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        prices = _extract_prices(payload)
        if not prices:
            return None
        bars: list[Bar] = []
        for point in prices:
            session = _parse_br_date(point.get("date"))
            price = point.get("price")
            if session is None or price is None:
                continue
            if start_date and session < start_date:
                continue
            if end_date and session > end_date:
                continue
            close = float(price)
            bars.append(Bar(date=session, open=close, high=close, low=close, close=close))
        return bars or None

    def get_asset_info(self, ticker: str) -> AssetInfo | None:
        normalized = normalize_ticker(ticker)
        html = self._page_html(normalized.symbol)
        if html is None:
            return None
        soup = BeautifulSoup(html, "lxml")
        extras = {}
        key_map = {
            "dy": "dividend_yield",
            "p_l": "pe",
            "ev_ebitda": "ev_ebitda",
            "roe": "roe",
            "margemliquida": "margin",
            "dividaliquida_ebitda": "debt",
            "receitas_cagr5": "revenue_growth",
            "lucros_cagr5": "earnings_growth",
        }
        for data_key, field in key_map.items():
            extras[field] = _indicator_value(soup, data_key)
        name_el = soup.find("title")
        name = None
        if name_el:
            name = name_el.get_text(" ", strip=True).split(":")[0].strip()
        if all(v is None for v in extras.values()) and name is None:
            return None
        return AssetInfo(ticker=normalized.symbol, name=name, extras=extras)

    def _page_html(self, symbol: str) -> str | None:
        url = f"{self.settings.statusinvest_base_url.rstrip('/')}/{symbol.lower()}"
        response = self._get(url)
        if response is None:
            return None
        return response.text

    def _quote_from_html(self, symbol: str) -> dict | None:
        html = self._page_html(symbol)
        if html is None:
            return None
        soup = BeautifulSoup(html, "lxml")
        block = soup.find("div", attrs={"title": "Valor atual do ativo"})
        if block is None:
            return None
        strong = block.find("strong", class_="value")
        if strong is None:
            return None
        price = _parse_br_number(strong.get_text())
        if price is None:
            return None
        return {"price": price}


def _extract_prices(payload) -> list[dict]:
    if isinstance(payload, list) and payload:
        first = payload[0]
        if isinstance(first, dict) and "prices" in first:
            return first.get("prices") or []
        if isinstance(first, dict) and "price" in first:
            return payload
    if isinstance(payload, dict):
        return payload.get("prices") or []
    return []


def _parse_br_date(raw: str | None) -> str | None:
    if not raw:
        return None
    text = str(raw).strip()
    for fmt in ("%d/%m/%y %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _parse_br_number(raw: str | None) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in {"-", "--"}:
        return None
    text = text.replace("%", "").strip()
    match = _BR_NUMBER.search(text)
    if not match:
        return None
    token = match.group(0)
    if "," in token:
        token = token.replace(".", "").replace(",", ".")
    try:
        return float(token)
    except ValueError:
        return None


def _indicator_value(soup: BeautifulSoup, data_key: str) -> float | None:
    button = soup.find("button", attrs={"data-key": data_key})
    if button is None:
        return None
    item = button.find_parent(class_="item")
    if item is None:
        return None
    strong = item.find("strong", class_="value")
    if strong is None:
        return None
    return _parse_br_number(strong.get_text())
