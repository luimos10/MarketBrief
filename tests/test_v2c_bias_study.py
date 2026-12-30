import json
import sys

from modules.evaluator import EVAL_VERSION
from scripts import bias_weight_study as study


def _detail(components, *, is_crypto=True, adx=20.0, score=None):
    if score is None:
        score = study.score_scenario(
            components, is_crypto=is_crypto, adx=adx,
            scenario=study.BASELINE_SCENARIO)
    return {
        "score": score,
        "components": components,
        "weights": {},
        "is_crypto": is_crypto,
        "adx14": adx,
        "missing": [],
    }


def _legacy_features(adx=20.0):
    features = {
        "ema_alignment": "alcista",
        "price_vs_ema200_pct": 5.0,
        "rsi14": 60.0,
        "macd_state": "alcista expandiendo",
        "z_score_30d": 0.5,
        "max_drawdown_30d_pct": -2.0,
        "adx14": adx,
    }
    components = study._legacy_components(features)
    features["bias_score"] = study.score_scenario(
        components, is_crypto=False, adx=adx,
        scenario=study.BASELINE_SCENARIO)
    return features


def _call(call_id, asset, features):
    return {"call_id": call_id, "features": {asset: features}}


def _result(call_id, asset, ts, move, *, band=0.5, **kw):
    row = {
        "eval_version": EVAL_VERSION,
        "call_id": call_id,
        "asset": asset,
        "timestamp": ts,
        "complete": True,
        "move_raw": move,
        "band": band,
        "unit": "pct",
    }
    row.update(kw)
    return row


def test_score_scenario_replica_pesos_baseline_y_cortes_adx():
    components = {
        "trend": 1.0,
        "momentum": 0.4,
        "volatility": 0.0,
        "positioning": -0.4,
        "sentiment": 0.2,
    }
    baseline = study.SCENARIOS[0]
    assert study.score_scenario(
        components, is_crypto=True, adx=35.0, scenario=baseline) == 40
    no_adx = dict(baseline, name="no_adx", adx_cuts=None)
    assert study.score_scenario(
        components, is_crypto=True, adx=35.0, scenario=no_adx) == 35

    loose = dict(baseline, name="adx_loose", adx_cuts=(25, 20, 12))
    assert study.score_scenario(
        components, is_crypto=True, adx=26.0, scenario=baseline) == 37
    assert study.score_scenario(
        components, is_crypto=True, adx=26.0, scenario=loose) == 40

    core_only = {"trend": 1.0, "momentum": 0.5, "volatility": 0.0}
    assert study.score_scenario(
        core_only, is_crypto=False, adx=20.0, scenario=baseline) == 68


def test_prepare_usa_bias_detail_y_descarta_legacy_con_componentes_ocultos():
    detail_components = {
        "trend": 1.0, "momentum": 0.5, "volatility": 0.0,
        "positioning": -0.2, "sentiment": 0.1,
    }
    features_detail = {
        "bias_detail": _detail(detail_components, is_crypto=True, adx=20.0)
    }
    legacy_features = _legacy_features(adx=20.0)
    mismatch_features = dict(legacy_features, bias_score=legacy_features["bias_score"] + 20)
    calls = {
        "c_detail": _call("c_detail", "BTC", features_detail),
        "c_legacy": _call("c_legacy", "SP500", legacy_features),
        "c_mismatch": _call("c_mismatch", "SP500", mismatch_features),
    }
    rows = [
        _result("c_detail", "BTC", "2026-01-15T00:00:00Z", 1.0),
        _result("c_legacy", "SP500", "2026-01-15T01:00:00Z", 1.0),
        _result("c_mismatch", "SP500", "2026-01-15T02:00:00Z", 1.0),
        _result("c_legacy", "SP500", "2026-01-15T03:00:00Z", 1.0,
                eval_version=EVAL_VERSION - 1),
    ]
    report = study.study_bias_weights(
        rows, calls, eval_version=EVAL_VERSION, scenarios=(study.BASELINE_SCENARIO,),
        min_train_rows=1)
    universe = report["universe"]
    assert universe["rows_used"] == 2
    assert universe["with_bias_detail"] == 1
    assert universe["legacy_reconstructed"] == 1
    assert universe["calls_used"] == 2
    assert universe["skipped"]["legacy_score_mismatch"] == 1
    assert universe["skipped"]["eval_version"] == 1


def test_walk_forward_elige_escenario_solo_con_meses_pasados():
    scenarios = (
        {"name": "baseline", "weights": {"trend": 100}, "adx_cuts": None},
        {"name": "momentum_only", "weights": {"momentum": 100}, "adx_cuts": None},
    )
    components = {"trend": 1.0, "momentum": -1.0, "volatility": 0.0}
    features = {"bias_detail": _detail(components, is_crypto=True, adx=20.0)}
    calls = {
        "c1": _call("c1", "BTC", features),
        "c2": _call("c2", "BTC", features),
        "c3": _call("c3", "BTC", features),
    }
    rows = [
        _result("c1", "BTC", "2026-01-15T00:00:00Z", -1.0),
        _result("c2", "BTC", "2026-01-16T00:00:00Z", -1.0),
        _result("c3", "BTC", "2026-02-15T00:00:00Z", -1.0),
    ]
    report = study.study_bias_weights(
        rows, calls, scenarios=scenarios, min_train_rows=2)
    assert report["universe"]["rows_used"] == 3
    skipped = report["stability_by_month"]["months_skipped"]
    assert skipped == [{
        "month": "2026-01", "train_rows": 0,
        "reason": "train<min_train_rows",
    }]
    assert [m["month"] for m in report["monthly"]] == ["2026-02"]
    month = report["monthly"][0]
    assert month["chosen"] == "momentum_only"
    assert month["chosen_changed"] is True
    assert month["n"] == 1
    assert month["baseline_win_rate"] == 0.0
    assert month["walk_forward_win_rate"] == 100.0
    assert report["baseline"]["n"] == 1
    assert report["baseline"]["loss"] == 1
    assert report["walk_forward"]["n"] == 1
    assert report["walk_forward"]["win"] == 1
    assert report["walk_forward_delta_pp"] == 100.0
    stability = report["stability_by_month"]
    assert stability["months_evaluated"] == 1
    assert stability["months_changed"] == 1
    assert stability["wf_better_months"] == 1
    assert stability["wf_worse_months"] == 0
    assert stability["chosen_counts"] == {"momentum_only": 1}
    # Las filas con n < 30 se marcan como muestra insuficiente.
    assert report["walk_forward"]["sample_insufficient"] is True


def test_empate_en_train_conserva_orden_prefijado():
    scenarios = (
        {"name": "baseline", "weights": {"trend": 100}, "adx_cuts": None},
        {"name": "momentum_only", "weights": {"momentum": 100}, "adx_cuts": None},
    )
    components = {"trend": 1.0, "momentum": 1.0, "volatility": 0.0}
    features = {"bias_detail": _detail(components, is_crypto=True, adx=20.0)}
    calls = {
        "c1": _call("c1", "BTC", features),
        "c2": _call("c2", "BTC", features),
    }
    rows = [
        _result("c1", "BTC", "2026-01-15T00:00:00Z", 1.0),
        _result("c2", "BTC", "2026-02-15T00:00:00Z", 1.0),
    ]
    report = study.study_bias_weights(
        rows, calls, scenarios=scenarios, min_train_rows=1)
    month = report["monthly"][0]
    assert month["chosen"] == "baseline"
    assert month["chosen_changed"] is False


def test_load_calls_index_ignora_lineas_malformadas(tmp_path):
    path = tmp_path / "calls.jsonl"
    valid = _call("c1", "BTC", {"bias_detail": {}})
    path.write_text(
        json.dumps(valid) + "\n{malformada\n" + json.dumps({"sin": "id"}) + "\n",
        encoding="utf-8")
    index, malformed = study.load_calls_index(str(path))
    assert list(index) == ["c1"]
    assert malformed == 2


def test_cli_solo_escribe_si_se_pasa_output(tmp_path, monkeypatch, capsys):
    features = _legacy_features(adx=20.0)
    calls_path = tmp_path / "calls.jsonl"
    calls = [
        _call("c1", "SP500", features),
        _call("c2", "SP500", features),
        _call("c3", "SP500", features),
    ]
    calls_path.write_text(
        "\n".join(json.dumps(c) for c in calls) + "\n", encoding="utf-8")
    rows = [
        _result("c1", "SP500", "2026-01-15T00:00:00Z", 1.0,
                f_bias_score=features["bias_score"]),
        _result("c2", "SP500", "2026-01-16T00:00:00Z", 1.0,
                f_bias_score=features["bias_score"]),
        _result("c3", "SP500", "2026-02-15T00:00:00Z", 1.0,
                f_bias_score=features["bias_score"]),
    ]
    results_path = tmp_path / "eval_results.jsonl"
    results_path.write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", [
        "bias_weight_study.py",
        "--results-file", str(results_path),
        "--calls-file", str(calls_path),
        "--min-train", "1",
    ])
    assert study.main() == 0
    out = capsys.readouterr().out
    assert "ESTUDIO OFFLINE DE PESOS DEL BIAS" in out
    assert not list(tmp_path.glob("*.json"))

    dst = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", [
        "bias_weight_study.py",
        "--results-file", str(results_path),
        "--calls-file", str(calls_path),
        "--min-train", "1",
        "--output", str(dst),
    ])
    assert study.main() == 0
    payload = json.loads(dst.read_text(encoding="utf-8"))
    assert payload["eval_version"] == EVAL_VERSION
    assert payload["universe"]["rows_used"] == 3
    assert "monthly" in payload
