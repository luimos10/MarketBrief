from datetime import datetime, timedelta, timezone

from modules import evaluator as ev
from modules.evaluator import (
    _basis_warning,
    _select_window_bars,
    evaluate_call,
    fetch_history,
)


def _hourly_bars(start, end, high=101.0, low=99.0, close=100.0):
    bars = []
    t = start
    while t < end:
        bars.append({
            "ts": t,
            "close_ts": t + timedelta(hours=1),
            "high": high, "low": low, "close": close,
        })
        t += timedelta(hours=1)
    return bars


def _entry(alias, call_ts, prices, instruments=None, call=None):
    return {
        "call_id": "call-e4",
        "timestamp": call_ts.isoformat().replace("+00:00", "Z"),
        "session": "ny",
        "prompt_version": "v2.0",
        "structured": {"assets": {alias: call or {
            "decision": "LONG", "entry": 100.0, "stop": 95.0,
            "tp1": 110.0, "tp2": 120.0, "bias": 40,
        }}},
        "snapshot": {
            "prices": prices,
            "instruments": instruments or {},
        },
        "features": {},
    }


def test_ventana_exacta_excluye_vela_parcial_inicial_y_cierre_posterior():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    window_start = call_ts
    window_end = call_ts + timedelta(hours=24)

    # Vela parcial inicial (abre 12:00, antes del call): si se usara, tocaría stop.
    bars = [
        {"ts": datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
         "close_ts": datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc),
         "high": 101.0, "low": 80.0, "close": 100.0},
    ]
    # 23 velas horarias completamente dentro de (12:30 día 1 → 12:30 día 2).
    full = _hourly_bars(
        datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc),
        datetime(2026, 1, 3, 12, 0, tzinfo=timezone.utc),
    )
    full[-1]["close"] = 102.0
    full[-1]["high"] = 102.0
    full[-1]["low"] = 101.0
    bars.extend(full)
    # Vela que abre antes del horizonte pero cierra después (12:00-13:00 día 2):
    # si se usara, tocaría TP1 por el high=300.
    bars.append({
        "ts": datetime(2026, 1, 3, 12, 0, tzinfo=timezone.utc),
        "close_ts": datetime(2026, 1, 3, 13, 0, tzinfo=timezone.utc),
        "high": 300.0, "low": 99.0, "close": 200.0,
    })

    result = evaluate_call(
        _entry("SP500", call_ts, {"SP500": 100.0}),
        {"SP500": bars},
        horizon_hours=24,
        histories_meta={"SP500": {"source": "yfinance",
                                  "instrument_type": "futures"}},
    )[0]

    assert result["window_start"] == window_start.isoformat()
    assert result["window_end"] == window_end.isoformat()
    assert result["complete"] is True
    assert result["history_source"] == "yfinance"
    assert result["history_instrument"] == "futures"
    assert result["basis_warning"] is False
    assert result["coverage"] == round(23 / 24, 3)
    assert result["outcome"] == "none"
    assert result["exit_reason"] == "horizon_close"
    assert result["exit_price"] == 102.0
    assert result["r_realized"] == 0.39


def test_cobertura_cripto_exige_umbral_y_marca_insuficiente():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    start = datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc)
    # Solo 5 velas de 24h → cobertura 5/24 = 0.208 < 0.85.
    sparse = _hourly_bars(start, start + timedelta(hours=5))

    result = evaluate_call(
        _entry("BTC", call_ts, {"BTC": 100.0}, {"BTC": "perp"}),
        {"BTC": sparse},
        horizon_hours=24,
        histories_meta={"BTC": {"source": "binance_futures",
                                "instrument_type": "perp"}},
    )[0]

    assert result["complete"] is False
    assert result["coverage"] == round(5 / 24, 3)
    assert "cobertura insuficiente" in result["reason"]
    assert result["hit"] is None
    assert result["r_realized"] is None

    # Serie completa de 23h → cobertura 0.958 >= 0.85 y completa.
    full = _hourly_bars(start, start + timedelta(hours=23))
    bars, coverage, ok = _select_window_bars(
        full, call_ts, call_ts + timedelta(hours=24),
        ev._asset_cfg("BTC"), is_crypto=True)
    assert len(bars) == 23
    assert coverage == round(23 / 24, 3)
    assert ok is True


def test_basis_warning_excluye_r_de_niveles():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    start = datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc)
    bars = _hourly_bars(start, start + timedelta(hours=23))
    bars[-1]["close"] = 102.0
    bars[-1]["high"] = 102.0
    bars[-1]["low"] = 101.0

    result = evaluate_call(
        _entry("BTC", call_ts, {"BTC": 100.0}, {"BTC": "perp"}),
        {"BTC": bars},
        horizon_hours=24,
        histories_meta={"BTC": {"source": "yfinance_spot",
                                "instrument_type": "spot"}},
    )[0]

    assert result["history_source"] == "yfinance_spot"
    assert result["history_instrument"] == "spot"
    assert result["snapshot_instrument"] == "perp"
    assert result["basis_warning"] is True
    assert result["execution_excluded"] == "basis_warning"
    assert result["r_realized"] is None

    assert _basis_warning("perp", "perp") is False
    assert _basis_warning("spot", "spot") is False
    assert _basis_warning("spot", "perp") is True
    assert _basis_warning("perp", "spot") is True
    assert _basis_warning("perp", "unknown") is False


def test_fetch_history_prioridad_fuentes_y_metadatos(monkeypatch):
    start = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=3)
    calls = []
    bar = {"ts": start, "close_ts": start + timedelta(hours=1),
           "high": 101.0, "low": 99.0, "close": 100.0}

    def fake_binance(asset, s, e, interval="1h"):
        calls.append("binance")
        raise RuntimeError("451")

    monkeypatch.setattr(ev, "_binance_futures_klines", fake_binance)
    monkeypatch.setattr(
        ev, "_bybit_klines",
        lambda a, s, e, interval="1h": (calls.append("bybit"), [bar])[1])
    monkeypatch.setattr(
        ev, "_okx_swap_klines", lambda a, s, e, interval="1h": [bar])
    monkeypatch.setattr(ev, "_yf_klines", lambda *a, **k: [bar])

    rows, meta = fetch_history("BTC", start, end, return_meta=True)
    assert rows == [bar]
    assert meta == {"source": "bybit_linear", "instrument_type": "perp"}
    assert calls == ["binance", "bybit"]

    # Si Binance responde, no se llama a Bybit.
    calls.clear()
    monkeypatch.setattr(
        ev, "_binance_futures_klines",
        lambda a, s, e, interval="1h": (calls.append("binance"), [bar])[1])
    rows, meta = fetch_history("BTC", start, end, return_meta=True)
    assert meta == {"source": "binance_futures", "instrument_type": "perp"}
    assert calls == ["binance"]

    # Si todos los perpetuos fallan/vacían, cae a yfinance spot marcado.
    monkeypatch.setattr(
        ev, "_binance_futures_klines", lambda a, s, e, interval="1h": [])
    monkeypatch.setattr(
        ev, "_bybit_klines", lambda a, s, e, interval="1h": [])
    monkeypatch.setattr(
        ev, "_okx_swap_klines", lambda a, s, e, interval="1h": [])
    rows, meta = fetch_history("BTC", start, end, return_meta=True)
    assert rows == [bar]
    assert meta == {"source": "yfinance_spot", "instrument_type": "spot"}

    # Tradicionales usan yfinance y su tipo de instrumento.
    rows, meta = fetch_history("SP500", start, end, return_meta=True)
    assert meta == {"source": "yfinance", "instrument_type": "futures"}
    rows, meta = fetch_history("US10Y", start, end, return_meta=True)
    assert meta == {"source": "yfinance", "instrument_type": "yield_index"}
