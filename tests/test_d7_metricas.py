from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from modules import data_fetcher
from modules.indicators import compute_indicators


def _rows(n, step_minutes=1440, start=None):
    start = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(n):
        ts = int((start + timedelta(minutes=i * step_minutes)).timestamp() * 1000)
        # serie con retornos alternos para tener volatilidad
        p = 100.0 + (i % 2) * 1.0 + i * 0.01
        rows.append([ts, p, p + 0.5, p - 0.5, p, 1000.0])
    return rows


def test_vol_anualizada_por_tf_y_mercado():
    rows = _rows(400, step_minutes=1440)
    ind_c = compute_indicators(rows, timeframe="1d", market="crypto")
    ind_t = compute_indicators(rows, timeframe="1d", market="traditional")
    assert ind_c["vol_realized_30d_pct"] is not None
    assert ind_t["vol_realized_30d_pct"] is not None
    ratio = ind_c["vol_realized_30d_pct"] / ind_t["vol_realized_30d_pct"]
    assert abs(ratio - (365 / 252) ** 0.5) < 0.03


def test_metricas_30d_solo_si_hay_ventana_real_y_ema10():
    # 15m: 400 velas = ~4 días (<30d) -> no debe reportar métricas "30d".
    rows_15m = _rows(400, step_minutes=15)
    ind = compute_indicators(rows_15m, timeframe="15m", market="crypto")
    assert "vol_realized_30d_pct" not in ind
    assert "max_drawdown_30d_pct" not in ind
    assert "z_score_30d" not in ind
    assert ind["ema10"] is not None
    assert ind["timeframe"] == "15m"

    # 1d: 220 velas -> EMA200 disponible (más velas) y métricas 30d.
    rows_1d = _rows(220, step_minutes=1440)
    ind_d = compute_indicators(rows_1d, timeframe="1d", market="crypto")
    assert ind_d["ema200"] is not None
    assert ind_d["vol_realized_30d_pct"] is not None
    assert ind_d["z_score_30d"] is not None
    assert ind_d["max_drawdown_30d_pct"] <= 0


def test_cmc_none_no_cero(monkeypatch):
    class _Resp:
        status_code = 200

        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    def fake_get(url, headers=None, params=None, timeout=15):
        if "global-metrics" in url:
            return _Resp({"data": {
                "quote": {"USD": {"total_market_cap": 2_000_000_000,
                                  "total_volume_24h": None}},
                "btc_dominance": 55.1,
                "eth_dominance": None,
                "active_cryptocurrencies": 10000,
            }})
        return _Resp({"data": {"1": {
            "name": "Bitcoin", "symbol": "BTC",
            "quote": {"USD": {"price": 90000.0, "market_cap": None,
                              "volume_24h": 1000.0,
                              "percent_change_24h": None}},
            "circulating_supply": None,
        }}})

    monkeypatch.setattr(data_fetcher.requests, "get", fake_get)
    out = data_fetcher.fetch_cmc_data.__wrapped__("key", ["bitcoin"], "USD")
    gm = out["global_metrics"]
    assert gm["total_market_cap"] == 2_000_000_000
    assert gm["total_volume_24h"] is None
    assert gm["eth_dominance"] is None
    btc = out["coins"]["BTC"]
    assert btc["precio"] == 90000.0
    assert btc["market_cap"] is None
    assert btc["cambio_24h_pct"] is None


def test_vwap_por_sesion_y_no_rolling_24h(monkeypatch):
    from config import YFINANCE_PRINCIPAL

    # Serie diaria: 500 días para indicadores; última vela cerrada ayer.
    now = datetime.now(timezone.utc)
    daily_idx = pd.date_range(end=now - timedelta(days=1), periods=500,
                              freq="D", tz="UTC")
    close = np.linspace(100, 120, len(daily_idx))
    daily = pd.DataFrame({
        "Open": close, "High": close + 1, "Low": close - 1,
        "Close": close, "Volume": 1000.0,
    }, index=daily_idx)
    # 1h: barra de hace 2 días a 10 y de ayer a 200 -> la sesión más reciente
    # (ayer) debe dar VWAP ~200, no el promedio rolling de 24h (~105).
    day1 = (now - timedelta(days=2)).replace(
        hour=12, minute=0, second=0, microsecond=0)
    day2 = (now - timedelta(days=1)).replace(
        hour=12, minute=0, second=0, microsecond=0)
    idx_1h = pd.DatetimeIndex([day1, day2])
    hist_1h = pd.DataFrame({
        "Open": [10.0, 200.0], "High": [10.0, 200.0],
        "Low": [10.0, 200.0], "Close": [10.0, 200.0],
        "Volume": [1000.0, 1000.0],
    }, index=idx_1h)
    hist_15m = pd.DataFrame()

    class _Ticker:
        def __init__(self, *a, **k):
            pass

        def history(self, period=None, interval=None):
            if interval == "1d":
                return daily
            if interval == "1h":
                return hist_1h
            return hist_15m

    monkeypatch.setattr(data_fetcher.yf, "Ticker", _Ticker)
    name = next(iter(YFINANCE_PRINCIPAL))
    out = data_fetcher.fetch_yfinance_data.__wrapped__({name: "TEST"})
    assert abs(out[name]["vwap_diario"] - 200.0) < 1.0
