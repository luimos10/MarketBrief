from datetime import datetime, timedelta, timezone

from modules import evaluator as ev
from modules.evaluator import (
    EVAL_VERSION,
    build_perf_payload,
    evaluate_call,
    fetch_history,
)


def _bars(start, end, delta, high=101.0, low=99.0, close=100.0):
    rows = []
    t = start
    while t < end:
        rows.append({
            "ts": t,
            "close_ts": t + delta,
            "high": high, "low": low, "close": close,
        })
        t += delta
    return rows


def _entry(alias, call_ts, prices, instruments=None, call=None):
    return {
        "call_id": "call-e5b",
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


def _meta(source, interval):
    return {"source": source, "instrument_type": "perp"}


def test_elegir_15m_cuando_cubre_la_ventana():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    window_end = call_ts + timedelta(hours=24)
    bars15 = _bars(call_ts, window_end, timedelta(minutes=15))
    bars15[-1]["close"] = 102.0
    bars15[-1]["high"] = 102.0
    bars15[-1]["low"] = 101.0

    bars1h = _bars(
        datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc),
        datetime(2026, 1, 3, 12, 0, tzinfo=timezone.utc),
        timedelta(hours=1), close=200.0, high=200.0, low=199.0,
    )

    result = evaluate_call(
        _entry("BTC", call_ts, {"BTC": 100.0}, {"BTC": "perp"}),
        {},
        horizon_hours=24,
        histories_by_interval={"BTC": {
            "15m": (bars15, _meta("binance_futures", "15m")),
            "1h": (bars1h, _meta("bybit_linear", "1h")),
        }},
    )[0]

    assert result["bar_interval"] == "15m"
    assert result["history_source"] == "binance_futures"
    assert result["complete"] is True
    assert result["coverage"] == 1.0
    assert result["outcome"] == "none"
    assert result["exit_price"] == 102.0
    # BTC cost 0.10 %, risk=5 -> cost_r=(100*0.10/100)/5=0.02; 0.40-0.02=0.38
    assert result["r_realized"] == 0.38
    assert result["basis_warning"] is False


def test_fallback_a_1h_cuando_15m_no_alcanza_cobertura():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    sparse15 = _bars(call_ts, call_ts + timedelta(minutes=75),
                     timedelta(minutes=15))
    bars1h = _bars(
        datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc),
        datetime(2026, 1, 3, 12, 0, tzinfo=timezone.utc),
        timedelta(hours=1),
    )
    bars1h[-1]["close"] = 102.0
    bars1h[-1]["high"] = 102.0
    bars1h[-1]["low"] = 101.0

    result = evaluate_call(
        _entry("BTC", call_ts, {"BTC": 100.0}, {"BTC": "perp"}),
        {},
        horizon_hours=24,
        histories_by_interval={"BTC": {
            "15m": (sparse15, _meta("binance_futures", "15m")),
            "1h": (bars1h, _meta("bybit_linear", "1h")),
        }},
    )[0]

    assert result["bar_interval"] == "1h"
    assert result["history_source"] == "bybit_linear"
    assert result["complete"] is True
    assert result["outcome"] == "none"
    assert result["exit_price"] == 102.0
    assert result["r_realized"] == 0.38


def test_fill_y_stop_en_la_misma_vela_15m_gana_stop():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    bars15 = _bars(call_ts, call_ts + timedelta(hours=24),
                   timedelta(minutes=15))
    # Primera vela 15m llena (range 94..101 cubre entry 100) y toca stop 95.
    bars15[0]["low"] = 94.0
    bars15[0]["close"] = 96.0

    result = evaluate_call(
        _entry("BTC", call_ts, {"BTC": 100.0}, {"BTC": "perp"}),
        {},
        horizon_hours=24,
        histories_by_interval={"BTC": {
            "15m": (bars15, _meta("binance_futures", "15m")),
        }},
    )[0]

    assert result["bar_interval"] == "15m"
    assert result["outcome"] == "stop"
    assert result["level_hit"] is False
    assert result["r_realized"] == -1.02


def test_tp1_en_la_misma_vela_15m_del_fill_no_cuenta():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)
    bars15 = _bars(call_ts, call_ts + timedelta(hours=24),
                   timedelta(minutes=15))
    # La vela de fill toca TP1 (high 115) pero no stop; no debe cerrar en tp1.
    bars15[0]["high"] = 115.0
    bars15[0]["close"] = 101.0

    result = evaluate_call(
        _entry("BTC", call_ts, {"BTC": 100.0}, {"BTC": "perp"}),
        {},
        horizon_hours=24,
        histories_by_interval={"BTC": {
            "15m": (bars15, _meta("binance_futures", "15m")),
        }},
    )[0]

    assert result["bar_interval"] == "15m"
    assert result["outcome"] == "none"
    assert result["exit_reason"] == "horizon_close"
    assert result["level_hit"] is None


def test_r_desglosado_por_bar_interval():
    rows = [
        {"eval_version": EVAL_VERSION, "asset": "BTC",
         "bar_interval": "15m", "outcome": "tp1", "r_realized": 1.0,
         "hit": True, "direction_result": "win"},
        {"eval_version": EVAL_VERSION, "asset": "BTC",
         "bar_interval": "1h", "outcome": "stop", "r_realized": -1.0,
         "hit": False, "direction_result": "loss"},
        {"eval_version": EVAL_VERSION, "asset": "ETH",
         "bar_interval": "1h", "outcome": "tp1", "r_realized": 2.0,
         "hit": True, "direction_result": "win"},
    ]
    ex = build_perf_payload(rows)["aggregated"]["execution"]
    by_bar = ex["by_bar_interval"]

    assert by_bar["15m"]["tp1"] == 1
    assert by_bar["15m"]["r_mean"] == 1.0
    assert by_bar["15m"]["n_r"] == 1
    assert by_bar["1h"]["tp1"] == 1
    assert by_bar["1h"]["stop"] == 1
    assert by_bar["1h"]["r_mean"] == 0.5
    assert by_bar["1h"]["n_r"] == 2


def test_fetch_history_propaga_interval(monkeypatch):
    start = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=3)
    calls = []
    bar = {"ts": start, "close_ts": start + timedelta(minutes=15),
           "high": 101.0, "low": 99.0, "close": 100.0}

    def fake_binance(a, s, e, interval="1h"):
        calls.append(interval)
        return [bar]

    monkeypatch.setattr(ev, "_binance_futures_klines", fake_binance)
    rows, meta = fetch_history("BTC", start, end, interval="15m",
                               return_meta=True)
    assert rows == [bar]
    assert calls == ["15m"]
    assert meta == {"source": "binance_futures", "instrument_type": "perp"}
