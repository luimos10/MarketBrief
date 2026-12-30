from datetime import datetime, timezone

from modules import decision_engine
from modules import validation
from modules.evaluator import (
    _is_legacy_direction_call,
    evaluate_asset_call,
    infer_direction,
)


def _bar(close, high, low):
    return {"ts": datetime(2026, 1, 2, tzinfo=timezone.utc),
            "close_ts": datetime(2026, 1, 2, 1, tzinfo=timezone.utc),
            "open": close, "high": high, "low": low, "close": close}


def test_levels_valid_compartida_entre_motor_y_evaluador():
    assert decision_engine.levels_valid is validation.levels_valid
    assert validation.levels_valid("LONG", 100, 95, 110, 120) is True
    assert validation.levels_valid("SHORT", 100, 105, 90, 80) is True
    assert validation.levels_valid("LONG", 100, 95, 110, 110) is False
    assert validation.levels_valid("SHORT", 100, 105, 90, 90) is False
    assert validation.levels_valid("LONG", 100, 95, 110, 105) is False
    assert validation.levels_valid("LONG", 0, 95, 110, 120) is False
    assert validation.levels_valid("LONG", 100, -5, 110, 120) is False
    assert validation.levels_valid("LONG", 100, 100, 110, 120) is False
    assert validation.levels_valid("WAIT", 100, 95, 110, 120) is False


def test_evaluator_rechaza_tp2_igual_a_tp1_con_misma_regla():
    call = {"decision": "LONG", "entry": 100.0, "stop": 95.0,
            "tp1": 110.0, "tp2": 110.0, "bias": 40}
    r = evaluate_asset_call(
        "SP500", call, 100.0, [_bar(100, 101, 99.5)], complete=True)
    assert r["levels_valid"] is False
    assert r["level_hit"] is None
    assert r.get("r_realized") is None


def test_infer_direction_no_inventa_trade_con_texto_libre():
    assert infer_direction("sit on hands", 100, 90) is None
    assert infer_direction("Short squeeze setup only", 100, 90) is None
    assert infer_direction(None, 100, 90) is None
    assert infer_direction("sit on hands", 100, 90, legacy_schema=True) is None
    assert infer_direction(None, 100, 90, legacy_schema=True) == "LONG"
    assert infer_direction(None, 100, 110, legacy_schema=True) == "SHORT"
    assert infer_direction("LONG", 100, 90) == "LONG"
    assert infer_direction("WAIT", 100, 90) is None


def test_evaluate_asset_call_texto_libre_no_es_operable():
    call = {"decision": "sit on hands", "entry": 100.0, "stop": 95.0,
            "bias": 40}
    r = evaluate_asset_call(
        "SP500", call, 100.0, [_bar(102, 103, 99.5)], complete=True)
    assert r["direction"] is None
    assert r["hit"] is None
    assert "sin decisión operativa" in r["reason"]


def test_deteccion_legacy_explicita():
    v2 = {"prompt_version": "v2.0", "prompt_schema_version": "2.0"}
    assert _is_legacy_direction_call(v2, {"entry": 100, "stop": 90}) is False
    assert _is_legacy_direction_call(
        {"prompt_version": "v2.0"}, {"setup": "continuacion"}) is False
    assert _is_legacy_direction_call({"prompt_version": "v1.4"}, {}) is True
    assert _is_legacy_direction_call({"schema_version": 2}, {}) is True
    assert _is_legacy_direction_call({}, {"setup": "continuacion"}) is True
