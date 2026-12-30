import json
from datetime import datetime, timezone

from modules.evaluator import (
    ASSET_EVAL_CONFIG,
    EVAL_VERSION,
    STATS_VERSION,
    _classify_direction,
    _wilson_ci,
    build_perf_payload,
    evaluate_asset_call,
    merge_eval_results,
    write_back_calls,
)


def _bar(close, high, low):
    return {"ts": datetime(2026, 1, 2, tzinfo=timezone.utc),
            "open": close, "high": high, "low": low, "close": close}


def _long_call():
    return {"decision": "LONG", "entry": 100.0, "stop": 95.0,
            "tp1": 110.0, "tp2": 120.0, "bias": 40, "probability": 60}


def test_long_tp1_resta_costo():
    bars = [_bar(99, 100.5, 98.5), _bar(109, 110.5, 108)]
    r = evaluate_asset_call("SP500", _long_call(), 100.0, bars, complete=True)
    assert r["hit"] is True
    assert r["bias_hit"] is True
    assert r["outcome"] == "tp1"
    assert r["cost_r"] == 0.01
    assert r["r_realized"] == 1.99


def test_empate_stop_y_tp_gana_stop():
    bars = [_bar(100, 111, 94)]
    r = evaluate_asset_call("SP500", _long_call(), 100.0, bars, complete=True)
    assert r["outcome"] == "stop"
    assert r["level_hit"] is False
    assert r["r_realized"] == -1.01


def test_sin_fill():
    bars = [_bar(101, 102, 100.5)]
    r = evaluate_asset_call("SP500", _long_call(), 100.0, bars, complete=True)
    assert r["outcome"] == "no_fill"
    assert not r.get("filled", False)
    assert r["r_realized"] is None


def test_short_tp1():
    call = {"decision": "SHORT", "entry": 100.0, "stop": 105.0,
            "tp1": 90.0, "tp2": 85.0, "bias": -40}
    # La vela de fill no evalúa TP1; el TP debe tocarse en una vela posterior.
    bars = [_bar(99, 100.5, 98.5), _bar(90, 91, 89.5)]
    r = evaluate_asset_call("GOLD", call, 100.0, bars, complete=True)
    assert r["direction"] == "SHORT"
    assert r["outcome"] == "tp1"
    assert r["r_realized"] == 1.988


def test_vela_de_fill_no_cuenta_tp1():
    # Una sola vela que llena y toca TP1: no se puede saber si el TP fue antes
    # de la entrada, así que no se cuenta; cierra a horizonte.
    call = _long_call()
    bars = [_bar(101, 115, 99)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["outcome"] == "none"
    assert r["exit_reason"] == "horizon_close"
    assert r["level_hit"] is None
    # raw_r = (101-100)/5 = 0.20; cost_r = 0.01 -> 0.19
    assert r["r_realized"] == 0.19


def test_tp1_cuenta_en_vela_posterior_al_fill():
    call = _long_call()
    bars = [_bar(100, 101, 99.5), _bar(110, 110.5, 109)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["outcome"] == "tp1"
    assert r["level_hit"] is True
    assert r["r_realized"] == 1.99


def test_tp2_es_informativo_y_no_cierra_la_operacion():
    call = {"decision": "LONG", "entry": 100.0, "stop": 95.0,
            "tp1": None, "tp2": 120.0, "bias": 40}
    bars = [
        _bar(100, 101, 99),
        _bar(124, 125, 120),  # toca TP2 pero no debe cerrar
        _bar(96, 100, 94),    # después toca stop
    ]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["outcome"] == "stop"
    assert r["outcome"] != "tp2"
    assert r["r_realized"] == -1.01
    assert r["rr_calc_tp2"] == 4.0


def test_wait_no_puntua_decision_pero_si_sesgo():
    call = {"decision": "WAIT", "bias": "alcista"}
    bars = [_bar(105, 106, 104)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["hit"] is None
    assert r["bias_hit"] is True
    assert "sin decisión operativa" in r["reason"]


def test_ventana_incompleta_no_puntua():
    call = _long_call()
    bars = [_bar(99, 100.5, 98.5)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=False)
    assert r["hit"] is None
    assert r["reason"] == "ventana incompleta"
    assert r["outcome"] == "pending"
    assert r["r_realized"] is None


def test_fill_sin_tocar_niveles():
    # LONG entry=100 stop=95 (risk=5), cierre de ventana=102, costo SP500=0.05%
    # cost_r = (100 * 0.05 / 100) / 5 = 0.01
    # raw_r = (102 - 100) / 5 = 0.40 -> r_realized = 0.40 - 0.01 = 0.39
    call = _long_call()
    bars = [_bar(100, 101, 99.5), _bar(102, 103, 99.8)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["outcome"] == "none"
    assert r["exit_reason"] == "horizon_close"
    assert r["level_hit"] is None
    assert r["r_realized"] == 0.39
    assert r["hit"] is True
    assert r["direction_result"] == "win"
    assert r["filled"] is True
    assert round(r["band"], 2) == 0.45
    assert round(r["move_raw"], 4) == 2.0


def test_fill_sin_niveles_cierra_a_mercado_en_short():
    # SHORT entry=100 stop=105 (risk=5), cierre de ventana=97, costo SP500=0.05%
    # cost_r = 0.01; raw_r = (100 - 97) / 5 = 0.60 -> r_realized = 0.59
    call = {"decision": "SHORT", "entry": 100.0, "stop": 105.0,
            "tp1": 90.0, "tp2": 85.0, "bias": -40}
    bars = [_bar(99, 101, 98.0), _bar(97, 99, 96.0)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["outcome"] == "none"
    assert r["exit_reason"] == "horizon_close"
    assert r["r_realized"] == 0.59
    assert r["direction_result"] == "win"


def test_cierre_horizonte_puede_ser_negativo_sin_tocar_stop():
    # LONG entry=100 stop=95 (risk=5), cierre=98: raw_r = -2/5 = -0.40
    # cost_r = 0.01 -> r_realized = -0.41 (no es -1: el stop no se tocó)
    call = _long_call()
    bars = [_bar(100, 101, 99.5), _bar(98, 99, 97.5)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["outcome"] == "none"
    assert r["exit_reason"] == "horizon_close"
    assert r["level_hit"] is None
    assert r["r_realized"] == -0.41
    assert r["direction_result"] == "loss"
    assert r["hit"] is False


def test_classify_direction_banda_simetrica():
    assert _classify_direction("LONG", 0.45, 0.45) == "flat"
    assert _classify_direction("LONG", 0.4501, 0.45) == "win"
    assert _classify_direction("LONG", -0.45, 0.45) == "flat"
    assert _classify_direction("LONG", -0.4501, 0.45) == "loss"
    assert _classify_direction("SHORT", -0.45, 0.45) == "flat"
    assert _classify_direction("SHORT", -0.4501, 0.45) == "win"
    assert _classify_direction("SHORT", 0.45, 0.45) == "flat"
    assert _classify_direction("SHORT", 0.4501, 0.45) == "loss"
    assert _classify_direction(None, 1.0, 0.45) is None


def test_direction_result_flat_y_loss_en_short():
    bars = [_bar(100.2, 100.3, 99.9)]
    flat_long = evaluate_asset_call(
        "SP500", _long_call(), 100.0, bars, complete=True)
    assert flat_long["direction_result"] == "flat"
    assert flat_long["hit"] is False
    assert abs(flat_long["move_raw"] - 0.2) < 1e-9

    call_short = {"decision": "SHORT", "entry": 100.0, "stop": 105.0,
                  "tp1": 90.0, "tp2": 85.0, "bias": -40}
    flat_short = evaluate_asset_call(
        "SP500", call_short, 100.0, bars, complete=True)
    assert flat_short["direction_result"] == "flat"

    bars_up = [_bar(100.5, 100.6, 99.9)]
    loss_short = evaluate_asset_call(
        "SP500", call_short, 100.0, bars_up, complete=True)
    assert loss_short["direction_result"] == "loss"
    assert loss_short["hit"] is False


def test_yields_en_puntos_porcentuales_y_anomalia():
    call = {"decision": "WAIT", "bias": "bajista"}
    r = evaluate_asset_call("US02Y", call, 4.05, [_bar(4.13, 4.14, 4.12)],
                            complete=True)
    assert r["unit"] == "pp"
    assert r["move_pp"] == 0.08
    assert r["bias_hit"] is False

    r2 = evaluate_asset_call("US02Y", call, 4.05, [_bar(4.75, 4.76, 4.74)],
                             complete=True)
    assert "anómalo" in r2["reason"]
    assert r2["hit"] is None


def test_fill_por_zona_de_entrada():
    call = {"decision": "LONG", "entry_low": 99.0, "entry_high": 101.0,
            "stop": 95.0, "tp1": 110.0, "tp2": 120.0}
    bars = [_bar(100, 100.5, 98.0), _bar(109, 110.5, 108)]
    r = evaluate_asset_call("SP500", call, 100.0, bars, complete=True)
    assert r["entry_used"] == 100.0
    assert r["entry_zone"] == [99.0, 101.0]
    assert r["outcome"] == "tp1"
    assert r["hit"] is True


def test_activos_extendidos_configurados():
    for asset in ("XRP", "BRENT", "DOW"):
        assert asset in ASSET_EVAL_CONFIG


def _row(**kw):
    base = {"asset": "SP500", "hit": True, "bias_hit": True,
            "eval_version": EVAL_VERSION,
            "prompt_version": "v1.4", "session": "ny", "decision": "LONG",
            "outcome": "tp1", "r_realized": 1.0,
            "probability_declared": 60, "confidence_declared": 70,
            "signal_quality": "B", "f_risk_atr": 1.2}
    base.update(kw)
    return base


def test_perf_payload_buckets_y_ejecucion():
    rows = [
        _row(),
        _row(hit=False, outcome="stop", r_realized=-1.0, asset="GOLD",
             probability_declared=50, confidence_declared=55,
             signal_quality="C", f_risk_atr=2.7, decision="SHORT"),
    ]
    p = build_perf_payload(rows)["aggregated"]

    assert p["overall"]["hit"] == 1
    assert p["overall"]["miss"] == 1
    assert p["overall"]["hit_rate"] == 50.0
    assert p["by_decision"]["LONG"]["hit"] == 1
    assert p["by_decision"]["SHORT"]["miss"] == 1
    assert p["by_probability"]["60-70%"]["hit"] == 1
    assert p["by_probability"]["50-60%"]["miss"] == 1
    assert p["by_confidence"][">=70"]["hit"] == 1
    assert p["by_confidence"]["50-60"]["miss"] == 1
    assert p["by_quality"]["B"]["hit"] == 1
    assert p["by_quality"]["C"]["miss"] == 1
    assert p["by_risk_atr"]["0.8-1.5 ATR"]["hit"] == 1
    assert p["by_risk_atr"][">=2.5 ATR"]["miss"] == 1

    ex = p["by_asset"]["SP500"]["execution"]
    assert ex["tp1"] == 1
    assert "tp2" not in ex
    assert ex["r_mean"] == 1.0
    assert p["execution"]["stop"] == 1
    assert "tp2" not in p["execution"]
    assert p["execution"]["r_mean"] == 0.0

    cal = p["overall"]["calibration"]
    assert cal["probability"] == 55.0
    assert cal["n"] == 2
    assert cal["brier"] == 0.205


def test_perf_buckets_setup_score():
    rows = [
        _row(setup_score_declared=90),
        _row(hit=False, setup_score_declared=78, asset="GOLD"),
        _row(hit=True, setup_score_declared=72, asset="NASDAQ"),
    ]
    p = build_perf_payload(rows)["aggregated"]["by_setup_score"]
    assert p["85-100 (A+)"]["hit"] == 1
    assert p["75-84 (A)"]["miss"] == 1
    assert p["70-74 (B)"]["hit"] == 1


def test_merge_eval_results_conserva_versiones_del_mismo_call():
    old_v2 = _row(eval_version=2, call_id="call-1", asset="BTC", hit=False)
    new_v = _row(eval_version=EVAL_VERSION, call_id="call-1", asset="BTC",
                 hit=True)
    merged = merge_eval_results([old_v2], [new_v])

    assert len(merged) == 2
    assert {(r["eval_version"], r["hit"]) for r in merged} == {
        (2, False), (EVAL_VERSION, True)
    }

    # Dentro de la misma versión, la fila nueva reemplaza a la anterior.
    new_vb = _row(eval_version=EVAL_VERSION, call_id="call-1", asset="BTC",
                  hit=False)
    merged2 = merge_eval_results(merged, [new_vb])
    assert len(merged2) == 2
    current_rows = [r for r in merged2 if r["eval_version"] == EVAL_VERSION]
    assert len(current_rows) == 1 and current_rows[0]["hit"] is False


def test_build_perf_payload_filtra_eval_version_actual_y_desglosa():
    cur = str(EVAL_VERSION)
    rows = [
        _row(eval_version=2, call_id="call-1", asset="BTC", hit=True),
        _row(eval_version=EVAL_VERSION, call_id="call-1", asset="BTC",
             hit=False),
        _row(eval_version=EVAL_VERSION, call_id="call-2", asset="BTC",
             hit=True),
    ]

    payload = build_perf_payload(rows)
    agg = payload["aggregated"]
    assert payload["eval_version"] == EVAL_VERSION
    assert payload["row_count"] == 2
    assert payload["available_eval_versions"] == {"2": 1, cur: 2}
    assert agg["overall"]["hit"] == 1
    assert agg["overall"]["miss"] == 1
    assert agg["overall"]["hit_rate"] == 50.0

    by_ev = agg["by_eval_version"]
    assert by_ev["2"]["rows"] == 1
    assert by_ev["2"]["overall"]["hit"] == 1
    assert by_ev["2"]["overall"]["miss"] == 0
    assert by_ev[cur]["rows"] == 2
    assert by_ev[cur]["overall"]["hit"] == 1
    assert by_ev[cur]["overall"]["miss"] == 1

    # Se puede pedir explícitamente la versión vieja sin mezclarla.
    payload_v2 = build_perf_payload(rows, eval_version=2)
    assert payload_v2["aggregated"]["overall"]["hit"] == 1
    assert payload_v2["aggregated"]["overall"]["miss"] == 0


def test_write_back_calls_conserva_eval_de_otra_version(tmp_path):
    path = tmp_path / "calls.jsonl"
    entry = {
        "call_id": "call-1",
        "timestamp": "2026-12-01T00:00:00Z",
        "evaluated": True,
        "eval": [{"asset": "BTC", "eval_version": 2, "hit": True}],
    }
    path.write_text(json.dumps(entry) + "\n", encoding="utf-8")
    new_rows = [{"call_id": "call-1", "asset": "BTC",
                 "eval_version": EVAL_VERSION, "hit": False}]

    write_back_calls(str(path), [entry], new_rows)

    out = json.loads(path.read_text(encoding="utf-8").strip())
    versions = sorted(r["eval_version"] for r in out["eval"])
    assert versions == [2, EVAL_VERSION]
    assert out["evaluated"] is True


def test_direction_filled_excluye_no_fill_en_payload():
    # LONG con entrada 100 que no se llena (vela 100.5-102) y sube 1%: win.
    bars = [_bar(101, 102, 100.5)]
    r_no_fill = evaluate_asset_call(
        "SP500", _long_call(), 100.0, bars, complete=True)
    assert r_no_fill["outcome"] == "no_fill"
    assert r_no_fill["filled"] is False
    assert r_no_fill["direction_result"] == "win"
    r_no_fill["eval_version"] = EVAL_VERSION

    r_filled = _row(
        asset="SP500", eval_version=EVAL_VERSION, hit=False,
        direction_result="loss", filled=True, outcome="stop")

    agg = build_perf_payload([r_no_fill, r_filled])["aggregated"]
    assert agg["direction_all"]["n"] == 2
    assert agg["direction_all"]["win"] == 1
    assert agg["direction_all"]["loss"] == 1
    assert agg["direction_filled"]["n"] == 1
    assert agg["direction_filled"]["win"] == 0
    assert agg["direction_filled"]["loss"] == 1
    assert agg["by_asset"]["SP500"]["direction_all"]["n"] == 2
    assert agg["by_asset"]["SP500"]["direction_filled"]["n"] == 1


def test_direction_stats_tasas_y_filled():
    rows = [
        _row(direction_result="win", filled=True, outcome="tp1", hit=True),
        _row(direction_result="loss", filled=True, outcome="stop", hit=False),
        _row(direction_result="flat", filled=True, outcome="none", hit=False),
        _row(direction_result="win", filled=False, outcome="no_fill", hit=True),
        _row(direction_result="loss", filled=False, outcome="no_fill", hit=False),
    ]
    agg = build_perf_payload(rows)["aggregated"]
    df = agg["direction_filled"]
    assert df["win"] == 1 and df["loss"] == 1 and df["flat"] == 1
    assert df["n"] == 3
    assert df["win_rate"] == 33.3
    assert df["loss_rate"] == 33.3
    assert df["flat_rate"] == 33.3
    assert df["win_rate_non_flat"] == 50.0

    da = agg["direction_all"]
    assert da["win"] == 2 and da["loss"] == 2 and da["flat"] == 1
    assert da["n"] == 5
    assert da["win_rate"] == 40.0
    assert da["loss_rate"] == 40.0
    assert da["flat_rate"] == 20.0
    assert da["win_rate_non_flat"] == 50.0


def test_wilson_ci_casos_a_mano():
    assert _wilson_ci(5, 10) == [23.7, 76.3]
    assert _wilson_ci(0, 10) == [0.0, 27.8]
    assert _wilson_ci(10, 10) == [72.2, 100.0]
    assert _wilson_ci(0, 0) is None


def test_direction_blocks_incluyen_wilson_y_muestra_insuficiente():
    one = build_perf_payload([_row(direction_result="win", filled=True)])
    payload = one["aggregated"]["direction_filled"]
    assert payload["n"] == 1
    assert payload["win_ci95"] is not None
    assert payload["sample_insufficient"] is True
    assert one["stats_version"] == STATS_VERSION

    rows = [_row(direction_result="loss", filled=True) for _ in range(29)]
    rows.append(_row(direction_result="win", filled=True))
    payload30 = build_perf_payload(rows)["aggregated"]["direction_filled"]
    assert payload30["n"] == 30
    assert payload30["sample_insufficient"] is False


def _baseline_row(ts, direction, direction_result, move, filled=True):
    return _row(
        timestamp=ts,
        asset="SP500",
        direction=direction,
        decision=direction,
        direction_result=direction_result,
        filled=filled,
        move_raw=move,
        band=0.45,
    )


def test_baselines_siempre_long_previa_y_azar():
    rows = [
        _baseline_row("2026-01-01T00:00:00Z", "LONG", "win", 1.0),
        _baseline_row("2026-01-01T00:01:00Z", "SHORT", "win", -1.0),
        _baseline_row("2026-01-01T00:02:00Z", "SHORT", "flat", 0.2),
    ]
    filled = build_perf_payload(rows)["aggregated"]["direction_filled"]
    bl = filled["baselines"]

    always_long = bl["always_long"]
    assert always_long["win"] == 1
    assert always_long["loss"] == 1
    assert always_long["flat"] == 1
    assert always_long["n"] == 3
    assert always_long["win_rate"] == 33.3
    assert always_long["win_ci95"] is not None
    assert always_long["sample_insufficient"] is True

    prev = bl["previous_direction"]
    # La primera fila no tiene dirección previa y se excluye.
    assert prev["n"] == 2
    assert prev["win"] == 0
    assert prev["loss"] == 1
    assert prev["flat"] == 1
    assert prev["win_rate"] == 0.0

    random = bl["random"]
    assert random["win"] == 1.0
    assert random["loss"] == 1.0
    assert random["flat"] == 1
    assert random["n"] == 3
    assert random["win_rate"] == 33.3
    assert random["loss_rate"] == 33.3
    assert random["flat_rate"] == 33.3
    assert random["win_rate_non_flat"] == 50.0
