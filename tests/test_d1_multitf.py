from datetime import datetime, timedelta, timezone

import pandas as pd

from modules.data_fetcher import (
    OHLCV_SPEC,
    _compute_all_indicators_and_bias,
    _filter_closed_df,
    _filter_closed_ohlcv,
    _resample_weekly_closed,
)


def _rows(n=40, start_ms=1_700_000_000_000, step_ms=3600_000, price=100.0):
    rows = []
    for i in range(n):
        ts = start_ms + i * step_ms
        p = price + i * 0.5
        rows.append([ts, p, p + 1, p - 1, p + 0.2, 1000.0])
    return rows


def test_filter_closed_ohlcv_excluye_vela_en_curso():
    now = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    start = datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc)
    rows = []
    for i in range(4):  # 10:00, 11:00, 12:00 (abierta), ...
        ts = int((start + timedelta(hours=i)).timestamp() * 1000)
        rows.append([ts, 1, 2, 0.5, 1.5, 10])
    # 12:00 aún abierta a las 12:30 -> fuera; 11:00 cerrada -> dentro.
    closed = _filter_closed_ohlcv(rows, "1h", now)
    assert len(closed) == 2
    assert [datetime.fromtimestamp(c[0] / 1000, tz=timezone.utc).hour
            for c in closed] == [10, 11]


def test_ohlcv_spec_incluye_15m_1h_4h_1d_1w():
    tfs = [tf for tf, _ in OHLCV_SPEC]
    assert tfs == ["15m", "1h", "4h", "1d", "1w"]


def test_filter_closed_df_y_resample_weekly_solo_cerradas():
    now = datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)  # miércoles
    idx = pd.date_range("2025-12-29", periods=10, freq="D", tz="UTC")
    df = pd.DataFrame({
        "Open": range(10), "High": range(1, 11),
        "Low": range(10), "Close": range(10), "Volume": [100] * 10,
    }, index=idx)
    # La vela del 7 de enero sigue abierta a las 12:00 UTC (cierra el 8).
    closed = _filter_closed_df(df, "1d", now)
    assert closed.index[-1].date().isoformat() == "2026-01-06"
    weekly = _resample_weekly_closed(closed, now)
    # Semana del 29-dic completa; semana del 5-ene aún abierta.
    assert len(weekly) == 1
    assert weekly["Volume"].iloc[0] == 700


def test_compute_indicadores_multitf_crypto_y_limpia_ohlcv():
    now_ms = int(datetime(2026, 1, 3, tzinfo=timezone.utc).timestamp() * 1000)
    sym = {"precio": 100.0, "long_short_ratio": 1.0}
    for tf, limit in OHLCV_SPEC:
        step_ms = {
            "15m": 15 * 60_000, "1h": 3600_000, "4h": 4 * 3600_000,
            "1d": 86400_000, "1w": 7 * 86400_000,
        }[tf]
        start = now_ms - 60 * step_ms
        sym[f"_ohlcv_{tf}_full"] = _rows(60, start_ms=start, step_ms=step_ms)
    consolidated = {
        "timestamp": "2026-01-03T00:00:00Z",
        "fear_greed_index": {},
        "funding_regime": {},
        "crypto_derivatives": {"BTCUSDT": sym},
        "traditional_markets": {},
    }
    out = _compute_all_indicators_and_bias(consolidated)
    crypto = out["indicators"]["crypto"]
    for tf in ("1w", "1d", "4h", "1h", "15m"):
        assert f"BTCUSDT_{tf}" in crypto
        assert "error" not in crypto[f"BTCUSDT_{tf}"]
    assert not any(k.startswith("_ohlcv_") for k in sym)
    assert "BTCUSDT" in out["bias_scores"]["crypto"]
    assert "data_quality" in out
