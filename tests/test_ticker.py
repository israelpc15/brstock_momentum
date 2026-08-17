from app.ticker import normalize_ticker


def test_normalize_b3_adds_sa():
    ticker = normalize_ticker("petr4")
    assert ticker.symbol == "PETR4"
    assert ticker.provider_symbol == "PETR4.SA"
    assert ticker.is_b3 is True


def test_normalize_strips_existing_suffix():
    ticker = normalize_ticker("PETR4.SA")
    assert ticker.symbol == "PETR4"
    assert ticker.provider_symbol == "PETR4.SA"


def test_normalize_rejects_empty():
    try:
        normalize_ticker("  ")
        assert False
    except ValueError:
        pass
