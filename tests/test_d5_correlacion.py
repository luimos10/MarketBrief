from datetime import date, timedelta

import numpy as np
import pandas as pd

from modules import data_fetcher


class _FakeTicker:
    def __init__(self, ticker, frames):
        self._frames = frames
        self._ticker = ticker

    def history(self, period=None, interval=None):
        return self._frames[self._ticker]


def _frame(dates, closes):
    idx = pd.to_datetime(dates)
    return pd.DataFrame({"Close": closes}, index=idx)


def test_correlacion_alineada_90d_n_eff_y_sin_nan_a_cero(monkeypatch):
    today = date.today()
    dates = [today - timedelta(days=i) for i in range(120, 0, -1)]
    # BTC y GOLD perfectamente correlacionados; SPX con días faltantes;
    # OIL constante (sin varianza) -> correlación None, no 0.
    base = np.linspace(100, 150, len(dates))
    frames = {
        "BTC-USD": _frame(dates, base),
        "GC=F": _frame(dates, base * 2.0 + 10),
        "SI=F": _frame(dates, base * 3.0),
        "^GSPC": _frame(dates[::2], base[::2]),  # faltan fechas
        "^NDX": _frame(dates, base * 1.1),
        "CL=F": _frame(dates, [50.0] * len(dates)),
    }

    monkeypatch.setattr(
        data_fetcher.yf, "Ticker",
        lambda ticker: _FakeTicker(ticker, frames))
    out = data_fetcher.fetch_correlation_data.__wrapped__()

    meta = out["_corr_meta"]
    assert meta["window_days"] == 90
    assert meta["n_eff"] > 10
    assert meta["date_start"] >= str(today - timedelta(days=90))
    # Semanas de fechas comunes: SPX tiene la mitad -> n_eff menor que 90.
    assert meta["n_eff"] <= 45

    matrix = out["_corr_matrix"]
    assert matrix["BTC"]["GOLD"] == 1.0
    assert matrix["BTC"]["SPX"] is not None
    # Serie constante: correlación indefinida -> None (no NaN->0).
    assert matrix["BTC"]["OIL"] is None
    assert matrix["OIL"]["OIL"] == 1.0
    # Series alineadas para el prompt
    assert out["BTC"]["n_eff"] == meta["n_eff"]
    assert len(out["BTC"]["retornos_pct"]) <= 15


def test_correlacion_sin_observaciones_suficientes_no_inventa(monkeypatch):
    today = date.today()
    dates = [today - timedelta(days=i) for i in range(5, 0, -1)]
    frames = {
        "BTC-USD": _frame(dates, [100, 101, 102, 103, 104]),
        "GC=F": _frame(dates, [200, 201, 202, 203, 204]),
        "SI=F": _frame(dates, [300, 301, 302, 303, 304]),
        "^GSPC": _frame(dates, [400, 401, 402, 403, 404]),
        "^NDX": _frame(dates, [500, 501, 502, 503, 504]),
        "CL=F": _frame(dates, [600, 601, 602, 603, 604]),
    }
    monkeypatch.setattr(
        data_fetcher.yf, "Ticker",
        lambda ticker: _FakeTicker(ticker, frames))
    out = data_fetcher.fetch_correlation_data.__wrapped__()
    assert out["_corr_meta"]["n_eff"] == 4
    assert out["_corr_meta"].get("error")
    assert out["_corr_matrix"]["BTC"]["GOLD"] is None
