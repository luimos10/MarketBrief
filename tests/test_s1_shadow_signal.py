import copy
import json
from datetime import datetime, timezone

from modules.logbook import append_call
from modules.shadow_signal import (
    SHADOW_SIGNAL_VERSION,
    SHADOW_WEIGHTS,
    build_shadow_signal,
    compute_shadow_signal,
    direction_from_composite,
    score_timeframe,
)


def _tf(ema="alcista", pct=15.0, rsi=70.0, macd="alcista expandiendo",
        adx=30.0):
    ind = {
        "ema_alignment": ema,
        "price_vs_ema200_pct": pct,
        "rsi14": rsi,
        "macd_state": macd,
    }
    if adx is not None:
        ind["adx14"] = adx
    return ind


def _bull(adx=30.0):
    return _tf("alcista", 15.0, 70.0, "alcista expandiendo", adx)


def _bear(adx=30.0):
    return _tf("bajista", -15.0, 30.0, "bajista expandiendo", adx)


def _zero(adx=20.0):
    return _tf("mixto", 0.0, 50.0, "lateral", adx)


def _boundary(sign=1, adx=20.0):
    macd = "alcista expandiendo" if sign > 0 else "bajista expandiendo"
    return _tf("mixto", 0.0, 50.0, macd, adx)


def _crypto_map(tf_map):
    return {f"BTCUSDT_{tf}": ind for tf, ind in tf_map.items()}


def test_score_timeframe_formula_y_atenuacion_adx():
    bull = score_timeframe(_bull(adx=30.0))
    assert bull["available"] is True
    assert bull["trend"] == 1.0
    assert bull["momentum"] == 1.0
    assert bull["score_raw"] == 1.0
    assert bull["score"] == 1.0
    assert bull["adx14"] == 30.0
    assert bull["adx_damped"] is False

    bear_range = score_timeframe(_bear(adx=10.0))
    assert bear_range["score_raw"] == -1.0
    assert bear_range["score"] == -0.5
    assert bear_range["adx_damped"] is True
    assert bear_range["adx14"] == 10.0

    no_adx = score_timeframe(_bull(adx=None))
    assert no_adx["score"] == 1.0
    assert no_adx["adx14"] is None
    assert no_adx["adx_damped"] is False

    assert score_timeframe(None) == {"available": False, "reason": "missing"}
    assert score_timeframe({}) == {"available": False, "reason": "missing"}
    err = score_timeframe({"error": "datos insuficientes"})
    assert err["available"] is False
    assert err["reason"] == "error: datos insuficientes"


def test_agregacion_direccion_aligned_y_limites():
    ok = compute_shadow_signal(_crypto_map({
        "4h": _bull(), "1h": _bull(), "15m": _bull(),
    }))
    assert ok["version"] == SHADOW_SIGNAL_VERSION
    assert ok["symbol"] == "BTCUSDT"
    assert ok["status"] == "ok"
    assert ok["direction"] == "LONG"
    assert ok["composite"] == 1.0
    assert ok["aligned"] is True
    assert ok["weights"] == SHADOW_WEIGHTS
    assert set(ok["timeframes"]) == {"4h", "1h", "15m"}

    down = compute_shadow_signal(_crypto_map({
        "4h": _bear(), "1h": _bear(), "15m": _bear(),
    }))
    assert down["direction"] == "SHORT"
    assert down["composite"] == -1.0
    assert down["aligned"] is True

    mixed = compute_shadow_signal(_crypto_map({
        "4h": _bull(), "1h": _zero(), "15m": _zero(),
    }))
    assert mixed["composite"] == 0.5
    assert mixed["direction"] == "LONG"
    assert mixed["aligned"] is False

    neutral = compute_shadow_signal(_crypto_map({
        "4h": _zero(), "1h": _zero(), "15m": _zero(),
    }))
    assert neutral["composite"] == 0.0
    assert neutral["direction"] == "NEUTRAL"
    assert neutral["aligned"] is False

    up_boundary = compute_shadow_signal(_crypto_map({
        "4h": _boundary(1), "1h": _boundary(1), "15m": _boundary(1),
    }))
    assert up_boundary["timeframes"]["4h"]["score"] == 0.2
    assert up_boundary["composite"] == 0.2
    assert up_boundary["direction"] == "LONG"
    assert up_boundary["aligned"] is True

    down_boundary = compute_shadow_signal(_crypto_map({
        "4h": _boundary(-1), "1h": _boundary(-1), "15m": _boundary(-1),
    }))
    assert down_boundary["composite"] == -0.2
    assert down_boundary["direction"] == "SHORT"
    assert down_boundary["aligned"] is True

    assert direction_from_composite(0.1999) == "NEUTRAL"
    assert direction_from_composite(-0.1999) == "NEUTRAL"
    assert direction_from_composite(0.2) == "LONG"
    assert direction_from_composite(-0.2) == "SHORT"


def test_incompleto_si_falta_o_falla_un_tf_y_no_muta_entrada():
    missing = compute_shadow_signal(_crypto_map({
        "4h": _bull(), "1h": _bull(),
    }))
    assert missing["status"] == "incomplete"
    assert missing["direction"] is None
    assert missing["composite"] is None
    assert missing["aligned"] is None
    assert missing["timeframes"]["15m"] == {
        "available": False, "reason": "missing"}

    error = compute_shadow_signal(_crypto_map({
        "4h": _bull(), "1h": {"error": "datos insuficientes"}, "15m": _bull(),
    }))
    assert error["status"] == "incomplete"
    assert error["direction"] is None
    assert error["timeframes"]["1h"]["available"] is False
    assert "error:" in error["timeframes"]["1h"]["reason"]

    source = _crypto_map({"4h": _bull(), "1h": _bull(), "15m": _bull()})
    before = copy.deepcopy(source)
    result = compute_shadow_signal(source)
    assert source == before
    assert result["status"] == "ok"

    market_data = {"indicators": {"crypto": source}}
    wrapped = build_shadow_signal(market_data)
    assert wrapped == result
    assert build_shadow_signal(None)["status"] == "incomplete"
    assert build_shadow_signal({"indicators": None})["status"] == "incomplete"


def test_append_call_persiste_shadow_signal_aditivo(tmp_path):
    signal = compute_shadow_signal(_crypto_map({
        "4h": _bull(), "1h": _bull(), "15m": _bull(),
    }))
    structured = {"assets": {}}
    path = append_call(
        str(tmp_path),
        structured,
        market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v2.0.1",
                  "prompt_schema_version": "2.0"},
        shadow_signal=signal,
        now_utc=datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc),
    )
    row = json.loads(open(path, encoding="utf-8").readline())
    assert row["shadow_signal"] == signal
    assert row["structured"] == structured
    assert row["schema_version"] == 3
    assert row["versions"]["prompt"] == "v2.0.1"

    no_shadow_dir = tmp_path / "sin_sombra"
    path2 = append_call(
        str(no_shadow_dir),
        structured,
        market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v2.0.1"},
        now_utc=datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc),
    )
    row2 = json.loads(open(path2, encoding="utf-8").readline())
    assert "shadow_signal" not in row2
