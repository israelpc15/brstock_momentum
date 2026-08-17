from app.services.providers.statusinvest_provider import _indicator_value, _parse_br_number
from bs4 import BeautifulSoup
from tests.factories import PETR4_DY, PETR4_PE, PETR4_PRICE, PETR4_ROE


HTML = f"""
<div title="Valor atual do ativo">
  <h3 class="title m-0">Valor atual</h3>
  <strong class="value">{PETR4_PRICE:.2f}</strong>
</div>
<div class="item">
  <h3>P/L</h3>
  <strong class="value">{PETR4_PE:.2f}</strong>
  <button data-key="p_l" data-name="P/L"></button>
</div>
<div class="item">
  <h3>ROE</h3>
  <strong class="value">{PETR4_ROE:.2f}%</strong>
  <button data-key="roe"></button>
</div>
""".replace(".", ",")


def test_parse_brazilian_number():
    assert _parse_br_number("32,40") == PETR4_PRICE
    assert _parse_br_number("14,50%") == PETR4_DY
    assert _parse_br_number("-") is None


def test_indicator_from_data_key():
    soup = BeautifulSoup(HTML, "lxml")
    assert _indicator_value(soup, "p_l") == PETR4_PE
    assert _indicator_value(soup, "roe") == PETR4_ROE
    assert _indicator_value(soup, "missing") is None
