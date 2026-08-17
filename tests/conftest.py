from __future__ import annotations

import pytest

from app.config import get_settings
from app.container import build_analysis_service
from app.persistence.database import init_db, reset_engine


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("HISTORICAL_DIR", str(tmp_path / "historical"))
    monkeypatch.setenv("MARKET_DATA_CACHE_TTL_SECONDS", "900")
    get_settings.cache_clear()
    build_analysis_service.cache_clear()
    reset_engine()
    init_db()
    yield
    get_settings.cache_clear()
    build_analysis_service.cache_clear()
    reset_engine()
