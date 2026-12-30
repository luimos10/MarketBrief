import json
from datetime import datetime, timedelta, timezone

from modules.evaluator import (
    EVAL_VERSION,
    build_perf_payload,
    evaluate_call,
    load_eval_results,
)
from modules.validation import normalize_probability, row_probability_pct


def _row(**kw):
    base = {
        "eval_version": EVAL_VERSION,
        "asset": "SP500",
        "hit": True,
        "direction_result": "win",
        "filled": True,
        "outcome": "tp1",
        "r_realized": 1.0,
        "probability_declared": 60,
        "prompt_version": "v2.0",
    }
    base.update(kw)
    return base


def _bar(close, high, low):
    ts = datetime(2026, 1, 2, 13, 0, tzinfo=timezone.utc)
    return {"ts": ts, "close_ts": ts + timedelta(hours=1),
            "high": high, "low": low, "close": close}


def test_calibracion_actual_sobre_mismo_subconjunto_que_probs():
    rows = [
        _row(hit=True, direction_result="win", probability_declared=60),
        _row(hit=True, direction_result="win", probability_declared=60),
        _row(hit=False, direction_result="loss", outcome="stop",
             r_realized=-1.0, probability_declared=None),
        _row(hit=False, direction_result="loss", outcome="stop",
             r_realized=-1.0, probability_declared=None),
    ]
    agg = build_perf_payload(rows)["aggregated"]
    cal = agg["overall"]["calibration"]

    # overall hit rate = 2/4 = 50 %, pero la calibración usa solo las 2 filas
    # que declararon probability (2 aciertos / 2 = 100 %).
    assert agg["overall"]["hit_rate"] == 50.0
    assert cal["n"] == 2
    assert cal["n_hits"] == 2
    assert cal["n_misses"] == 0
    assert cal["probability"] == 60.0
    assert cal["actual"] == 100.0
    assert cal["brier"] == 0.16


def test_normalize_probability_politica_v2_y_legacy():
    assert normalize_probability(60, legacy=False) == (60.0, "ok")
    assert normalize_probability(0, legacy=False) == (0.0, "ok")
    assert normalize_probability(0.55, legacy=False) == (
        None, "ambiguous_fraction")
    assert normalize_probability(0.55, legacy=True) == (
        55.0, "legacy_fraction_rescaled")
    assert normalize_probability(150, legacy=False) == (
        None, "out_of_range")
    assert normalize_probability(None, legacy=False) == (None, "missing")
    assert normalize_probability(True, legacy=False) == (None, "missing")
    assert normalize_probability("abc", legacy=False) == (None, "invalid")


def test_row_probability_pct_historico_y_nuevo():
    assert row_probability_pct(
        {"prompt_version": "v2.0", "probability_declared": 0.55}) is None
    assert row_probability_pct(
        {"prompt_version": "v1.4", "probability_declared": 0.55}) == 55.0
    assert row_probability_pct(
        {"prompt_version": "v2.0", "probability_declared": 60}) == 60.0
    assert row_probability_pct(
        {"probability_pct": 42.5, "probability_declared": 0.1}) == 42.5


def test_load_eval_results_conserva_todas_las_versiones(tmp_path):
    path = tmp_path / "eval_results.jsonl"
    rows = [
        {"eval_version": v, "asset": "SP500", "hit": True}
        for v in range(1, EVAL_VERSION + 2)
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                    encoding="utf-8")
    loaded = load_eval_results(str(path))
    versions = sorted(r["eval_version"] for r in loaded)
    assert versions == list(range(2, EVAL_VERSION + 2))


def test_evaluate_call_guarda_probability_pct_y_status():
    call_ts = datetime(2026, 1, 2, 12, 30, tzinfo=timezone.utc)

    def run(prompt_version):
        entry = {
            "call_id": "call-e7",
            "timestamp": call_ts.isoformat().replace("+00:00", "Z"),
            "session": "ny",
            "prompt_version": prompt_version,
            "structured": {"assets": {"SP500": {
                "decision": "LONG", "entry": 100.0, "stop": 95.0,
                "tp1": 110.0, "probability": 0.55,
            }}},
            "snapshot": {"prices": {"SP500": 100.0}},
            "features": {},
        }
        return evaluate_call(
            entry, {"SP500": [_bar(100, 101, 99)]}, horizon_hours=24,
            histories_meta={"SP500": {"source": "yfinance",
                                      "instrument_type": "futures"}},
        )[0]

    v2 = run("v2.0")
    assert v2["probability_status"] == "ambiguous_fraction"
    assert "probability_pct" not in v2

    v1 = run("v1.4")
    assert v1["probability_status"] == "legacy_fraction_rescaled"
    assert v1["probability_pct"] == 55.0
