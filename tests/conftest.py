import pytest

import check_api_football


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch, tmp_path):
    """Tests must never use the developer's own keys, or the network behind them."""
    monkeypatch.setattr(check_api_football, "KEY_FILE", tmp_path / "no-keys")
    for name in ("API_FOOTBALL_KEY", "HIGHLIGHTLY_KEY", "FOOTBALL_DATA_KEY"):
        monkeypatch.delenv(name, raising=False)
