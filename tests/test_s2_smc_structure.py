import json
from datetime import datetime, timezone

from modules.data_fetcher import OHLCV_SPEC, _compute_all_indicators_and_bias
from modules.logbook import append_call
from modules.smc_structure import (
    MIN_BARS,
    SMC_STRUCTURE_VERSION,
    SMC_TIMEFRAMES,
    compute_smc_structure,
    compute_timeframe_structure,
)

START_MS = 1_700_000_000_000
STEP_MS = 15 * 60_000


def _rows(items, start_ms=START_MS, step_ms=STEP_MS):
    """Convierte tuplas (open, high, low, close) a filas OHLCV."""
    return [
        [start_ms + i * step_ms, o, h, l, c, 1000.0]
        for i, (o, h, l, c) in enumerate(items)
    ]


# Serie de 15 velas: swings en 2/6/10 (highs 20/22/25) y 4/8/12 (lows 10/12/14),
# cierre en la vela 10 sobre 22 (BOS up), OB bajista previo en la vela 9
# (zona 15-21), sweep del high 25 en la última vela.
BTC_ITEMS = [
    (11, 12, 10, 11),
    (12, 14, 11, 13),
    (14, 20, 15, 18),
    (17, 17, 13, 16),
    (15, 16, 10, 11),
    (12, 18, 12, 16),
    (17, 22, 17, 21),
    (18, 19, 14, 15),
    (15, 18, 12, 14),
    (21, 21, 15, 20),
    (20, 25, 18, 23),
    (22, 23, 16, 21),
    (20, 21, 14, 20),
    (18, 24, 17, 19),
    (19, 26, 18, 20),
]


def test_estructura_btc_swings_tendencia_evento_ob_y_sweep():
    rows = _rows(BTC_ITEMS)
    result = compute_smc_structure(
        {"4h": rows, "1h": rows, "15m": rows}, symbol="BTCUSDT")
    assert result["version"] == SMC_STRUCTURE_VERSION
    assert result["symbol"] == "BTCUSDT"
    assert result["status"] == "ok"
    assert set(result["timeframes"]) == set(SMC_TIMEFRAMES)

    tf = result["timeframes"]["15m"]
    assert tf["available"] is True
    assert tf["bars_used"] == 15
    assert tf["last_close"] == 20.0
    assert tf["trend"] == "bullish"
    assert tf["swings"]["highs"] == [
        {"price": 25.0, "bars_ago": 4},
        {"price": 22.0, "bars_ago": 8},
    ]
    assert tf["swings"]["lows"] == [
        {"price": 14.0, "bars_ago": 2},
        {"price": 12.0, "bars_ago": 6},
    ]
    assert tf["last_event"] == {
        "kind": "BOS",
        "direction": "up",
        "level": 22.0,
        "bars_ago": 4,
    }
    assert tf["order_block"] == {
        "direction": "bullish",
        "low": 15.0,
        "high": 21.0,
        "bars_ago": 5,
        "mitigated": True,
    }
    assert tf["sweeps"]["high"] == {
        "active": True, "level": 25.0, "bars_ago": 0}
    assert tf["sweeps"]["low"]["active"] is False
    assert tf["fvgs"] == []


def test_espejo_bajista_y_sweep_low() -> None:
    mirrored = [
        (100 - o, 100 - l, 100 - h, 100 - c)
        for o, h, l, c in BTC_ITEMS
    ]
    tf = compute_timeframe_structure(_rows(mirrored), "15m")
    assert tf["trend"] == "bearish"
    assert tf["swings"]["highs"] == [
        {"price": 86.0, "bars_ago": 2},
        {"price": 88.0, "bars_ago": 6},
    ]
    assert tf["swings"]["lows"] == [
        {"price": 75.0, "bars_ago": 4},
        {"price": 78.0, "bars_ago": 8},
    ]
    assert tf["last_event"] == {
        "kind": "BOS",
        "direction": "down",
        "level": 78.0,
        "bars_ago": 4,
    }
    assert tf["order_block"]["direction"] == "bearish"
    assert tf["sweeps"]["low"] == {
        "active": True, "level": 75.0, "bars_ago": 0}
    assert tf["sweeps"]["high"]["active"] is False


def test_fvg_no_mitigado_y_mitigacion() -> None:
    items = [
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (9.5, 10, 9, 9.5),
        (10, 11.5, 9.8, 11),
        (11.5, 14, 11, 13.5),
    ]
    rows = _rows(items)
    tf = compute_timeframe_structure(rows, "15m")
    assert tf["available"] is True
    assert tf["fvgs"] == [{
        "direction": "bullish",
        "low": 10.0,
        "high": 11.0,
        "bars_ago": 0,
    }]

    mitigated = compute_timeframe_structure(
        rows + [[rows[-1][0] + STEP_MS, 13, 14, 10.5, 12, 1000.0]], "15m")
    assert mitigated["fvgs"] == []


def test_incompleto_missing_pocas_velas_y_filas_invalidas() -> None:
    rows = _rows(BTC_ITEMS)
    partial = compute_smc_structure({"4h": rows, "1h": rows})
    assert partial["status"] == "partial"
    assert partial["timeframes"]["4h"]["available"] is True
    assert partial["timeframes"]["15m"] == {
        "timeframe": "15m",
        "available": False,
        "reason": "missing",
        "bars_used": 0,
    }

    empty = compute_smc_structure({})
    assert empty["status"] == "incomplete"
    assert all(not d["available"] for d in empty["timeframes"].values())
    assert compute_smc_structure(None)["status"] == "incomplete"

    few = compute_timeframe_structure(rows[: MIN_BARS - 1], "1h")
    assert few["available"] is False
    assert few["reason"].startswith("datos insuficientes")
    assert few["bars_used"] == MIN_BARS - 1

    invalid = compute_timeframe_structure([["bad"], [None], [1, 2]], "1h")
    assert invalid["available"] is False
    assert invalid["reason"] == "missing"


def test_compute_all_indicators_adjunta_shadow_structure_y_limpia_ohlcv():
    now_ms = int(datetime(2026, 1, 3, tzinfo=timezone.utc).timestamp() * 1000)
    sym = {"precio": 100.0, "long_short_ratio": 1.0}
    for tf, _limit in OHLCV_SPEC:
        step_ms = {
            "15m": 15 * 60_000,
            "1h": 3600_000,
            "4h": 4 * 3600_000,
            "1d": 86400_000,
            "1w": 7 * 86400_000,
        }[tf]
        start = now_ms - 80 * step_ms
        rows = []
        for i in range(80):
            p = 100.0 + i * 0.5
            rows.append(
                [start + i * step_ms, p, p + 1, p - 1, p + 0.2, 1000.0])
        sym[f"_ohlcv_{tf}_full"] = rows
    consolidated = {
        "timestamp": "2026-01-03T00:00:00Z",
        "fear_greed_index": {},
        "funding_regime": {},
        "crypto_derivatives": {"BTCUSDT": sym},
        "traditional_markets": {},
    }
    out = _compute_all_indicators_and_bias(consolidated)
    structure = out["shadow_structure"]
    assert structure["version"] == SMC_STRUCTURE_VERSION
    assert structure["symbol"] == "BTCUSDT"
    assert structure["status"] == "ok"
    assert set(structure["timeframes"]) == set(SMC_TIMEFRAMES)
    assert all(
        d["available"] for d in structure["timeframes"].values())
    assert not any(k.startswith("_ohlcv_") for k in sym)


def test_append_call_persiste_shadow_structure_aditivo(tmp_path) -> None:
    structure = compute_smc_structure(
        {"4h": _rows(BTC_ITEMS), "1h": _rows(BTC_ITEMS),
         "15m": _rows(BTC_ITEMS)})
    structured = {"assets": {}}
    path = append_call(
        str(tmp_path / "con"),
        structured,
        market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v2.0.1",
                  "prompt_schema_version": "2.0"},
        shadow_structure=structure,
        now_utc=datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc),
    )
    row = json.loads(open(path, encoding="utf-8").readline())
    assert row["shadow_structure"] == structure
    assert row["structured"] == structured
    assert row["schema_version"] == 3
    assert row["versions"]["prompt"] == "v2.0.1"

    path2 = append_call(
        str(tmp_path / "sin"),
        structured,
        market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v2.0.1"},
        now_utc=datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc),
    )
    row2 = json.loads(open(path2, encoding="utf-8").readline())
    assert "shadow_structure" not in row2
