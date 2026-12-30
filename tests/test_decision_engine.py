from datetime import datetime, timezone

from modules.decision_engine import apply_decision_engine


def _structured():
    return {
        "report": {"date": "14 Ene 2026",
                   "model": "Institutional Quant Engine v1.4",
                   "market_bias": "", "market_leader": "",
                   "prompt_version": ""},
        "aggregate": {"main_assets_average_bias": 14.2, "decision": "SHORT"},
        "assets": {
            "BTC": {"tier": "P", "bias": 20, "decision": "WAIT", "entry": None,
                    "stop": None, "tp1": None, "tp2": None, "rr": None,
                    "probability": 55, "ev_r": None},
            "SP500": {"tier": "P", "bias": 46, "decision": "LONG",
                      "entry": 7800, "stop": 7750, "tp1": 7856, "tp2": 7900,
                      "rr": 2.12, "probability": 60, "ev_r": 9.9},
            "NASDAQ": {"tier": "P", "bias": -10, "decision": "WAIT"},
            "GOLD": {"tier": "P", "bias": -20, "decision": "short",
                     "entry": 4242, "stop": 4262, "tp1": 4200, "tp2": 4150,
                     "rr": 0.9, "probability": 55},
            "OIL": {"tier": "P", "bias": 25, "decision": "LONG", "entry": 92.2,
                    "stop": 90.8, "tp1": 93.35, "tp2": 94.5, "rr": 0.82,
                    "probability": 0.55},
            "DXY": {"tier": "M", "bias": 15, "decision": "Buy", "entry": 99.0,
                    "stop": 98.5, "tp1": 100.0, "tp2": None, "rr": 2.0},
            "VIX": {"tier": "M", "bias": -30, "decision": None},
            "SZ": {"tier": "P", "bias": "Neutral", "decision": "LONG",
                   "entry": 100, "stop": 105, "tp1": 95, "tp2": None,
                   "rr": 3.0},
        },
        "best_setup": {"asset": "SP500", "direction": "long", "entry": 7800,
                       "sl": 7750, "tp1": 7856, "tp2": 7900, "rr": 2.12,
                       "probability": 60, "ev_r": 9.9},
    }


def test_recalcula_rr_ev_y_normaliza():
    out, corrections = apply_decision_engine(
        _structured(), ai_label="gemini:test", prompt_version="v1.4",
        now=datetime(2026, 10, 19, tzinfo=timezone.utc))

    assert out["report"]["date"] == "2026-10-19"
    assert out["report"]["model"] == "gemini:test"

    sp = out["assets"]["SP500"]
    assert sp["rr"] == 1.12
    assert sp["rr_min_ok"] is False
    assert sp["ev_r"] == 0.27
    assert sp["ev_r_calibrated"] is False
    assert sp["levels_valid"] is True

    assert out["assets"]["GOLD"]["decision"] == "SHORT"
    assert out["assets"]["GOLD"]["rr"] == 2.1
    assert out["assets"]["GOLD"]["rr_min_ok"] is True
    assert out["assets"]["OIL"]["rr"] == 0.82
    assert out["assets"]["OIL"]["rr_min_ok"] is False
    assert out["assets"]["OIL"]["ev_r"] == 0.0
    assert out["assets"]["DXY"]["decision"] == "LONG"

    sz = out["assets"]["SZ"]
    assert sz["levels_valid"] is False
    assert sz["rr"] is None and sz["rr_min_ok"] is None
    assert sz["rr"] is None and sz["ev_r"] is None

    # Ningún activo tier P califica como oportunidad (R:R < 2 o sin score):
    # aggregate no vota con inválidos y, sin best_setup elegible, es NO TRADE.
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert out["aggregate"]["main_assets_average_bias"] is not None
    assert out["best_setup"] == {}
    assert any("R:R 1.12 < 2" in c for c in corrections)
    assert any("NO HAY OPORTUNIDAD DEL DÍA" in str(x)
               for x in out["no_trade_conditions"])
    assert len(corrections) > 0
    assert out["_decision_engine"]["corrections"] == corrections


def test_no_modifica_sin_assets():
    payload = {"report": {"date": ""}}
    out, corrections = apply_decision_engine(payload)
    assert out == payload
    assert corrections == []


def test_v2_scoring_y_zona_de_entrada():
    payload = {
        "report": {"date": "2026-12-03"},
        "scoring": {"macro_fundamental": 18, "structure": 22,
                    "indicators_volume": 17, "liquidity_positioning": 12,
                    "rr_invalidation": 18, "total": 99},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 87, "entry_low": 100.0, "entry_high": 102.0,
                    "stop": 95.0, "tp1": 113.0, "tp2": 125.0,
                    "probability": 60},
        },
        "best_setup": {"asset": "BTC", "direction": "long",
                       "entry_low": 100.0, "entry_high": 102.0,
                       "sl": 95.0, "tp1": 113.0, "tp2": 125.0},
    }
    out, corrections = apply_decision_engine(
        payload, ai_label="gemini:test", prompt_version="v2.0",
        now=datetime(2026, 12, 3, tzinfo=timezone.utc))

    assert out["scoring"]["total"] == 87
    btc = out["assets"]["BTC"]
    assert btc["entry"] == 101.0
    assert btc["rr"] == 2.0
    assert btc["rr_min_ok"] is True
    assert btc["levels_valid"] is True
    assert btc["ev_r"] == 0.8
    assert out["best_setup"]["entry"] == 101.0
    assert out["best_setup"]["stop"] == 95.0
    assert out["best_setup"]["setup_score"] == 87
    assert out["best_setup"]["quality"] == "Alta"
    assert out["best_setup"]["rr"] == 2.0
    assert out["best_setup"]["levels_valid"] is True
    assert out["best_setup"]["rr_min_ok"] is True
    assert out["aggregate"]["main_assets_average_score"] == 87.0
    assert any("scoring.total" in c for c in corrections)


def test_activo_sin_datos_no_puede_operar():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "XRP": {"tier": "E", "data_available": False, "decision": "LONG",
                    "setup_score": 90, "entry": 1.0, "stop": 0.9, "tp1": 1.2},
        },
        "best_setup": {},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["assets"]["XRP"]["decision"] == "NO TRADE"
    assert any("data_available=false" in c for c in corrections)


def test_scoring_caps_por_dimension():
    payload = {
        "report": {"date": "2026-12-03"},
        "scoring": {"macro_fundamental": 30, "structure": 22,
                    "indicators_volume": 17, "liquidity_positioning": 12,
                    "rr_invalidation": 18, "total": 99},
        "assets": {
            "BTC": {"tier": "P", "bias": 0, "decision": "WAIT",
                    "setup_score": 50},
        },
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["scoring"]["macro_fundamental"] == 20
    assert out["scoring"]["total"] == 89
    assert any("macro_fundamental" in c for c in corrections)


def test_sincroniza_calidad_con_setup_score_y_conserva_confidence():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 10, "decision": "NO TRADE",
                    "setup_score": 53, "confidence": 40,
                    "signal_quality": "A+"},
        },
        "best_setup": {},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    btc = out["assets"]["BTC"]
    assert btc["confidence"] == 40
    assert btc["setup_score"] == 53
    assert btc["signal_quality"] == "NO TRADE"
    assert not any("confidence 40" in c for c in corrections)
    assert any("signal_quality A+" in c for c in corrections)


def test_probabilidad_v2_ambigua_y_legacy_fraccion():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "entry": 100.0, "stop": 95.0, "tp1": 110.0,
                    "probability": 0.55},
        },
        "best_setup": {},
    }
    out, corrections = apply_decision_engine(
        payload, prompt_version="v2.0",
        now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    btc = out["assets"]["BTC"]
    assert btc["probability"] is None
    assert btc["ev_r"] is None
    assert any("ambiguous_fraction" in c for c in corrections)

    legacy_payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "entry": 100.0, "stop": 95.0, "tp1": 110.0,
                    "probability": 0.55},
        },
        "best_setup": {},
    }
    out2, corrections2 = apply_decision_engine(
        legacy_payload, prompt_version="v1.4",
        now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    btc2 = out2["assets"]["BTC"]
    assert btc2["probability"] == 55.0
    # p=0.55, rr=2.0 -> ev_r = 0.55*2 - 0.45 = 0.65
    assert btc2["ev_r"] == 0.65
    assert any("legacy_fraction_rescaled" in c for c in corrections2)


def test_sin_setup_activo_implica_no_trade():
    payload = {
        "report": {"date": "2026-12-03"},
        "aggregate": {"decision": "WAIT"},
        "assets": {
            "BTC": {"tier": "P", "bias": 10, "decision": "WAIT",
                    "setup_score": 55},
            "SP500": {"tier": "P", "bias": 5, "decision": "NO TRADE",
                      "setup_score": 50},
        },
        "best_setup": {},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["aggregate"]["decision"] == "NO TRADE"
    phrase = "NO HAY OPORTUNIDAD DEL DÍA"
    assert any(phrase in str(x) for x in out["no_trade_conditions"])
    assert any("sin setup activo" in c for c in corrections)


def test_fallback_best_setup_desde_activo():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 88, "entry": 100.0, "stop": 95.0,
                    "tp1": 112.0, "tp2": 120.0, "condition": "cierre > 100"},
            "SP500": {"tier": "P", "bias": 30, "decision": "LONG",
                      "setup_score": 80, "entry": 5000.0, "stop": 4950.0,
                      "tp1": 5150.0},
        },
        "best_setup": {},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    best = out["best_setup"]
    assert best["asset"] == "BTC"
    assert best["direction"] == "LONG"
    assert best["setup_score"] == 88
    assert best["quality"] == "Alta"
    assert best["stop"] == 95.0
    assert best["rr_min_ok"] is True
    assert any("best_setup vacío" in c for c in corrections)


def test_best_setup_rechaza_niveles_invalidos():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 92, "entry": 100.0, "stop": 105.0,
                    "tp1": 110.0},
        },
        "best_setup": {"asset": "BTC", "direction": "LONG",
                       "entry": 100.0, "stop": 105.0, "tp1": 110.0},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["assets"]["BTC"]["levels_valid"] is False
    assert out["best_setup"] == {}
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert any("niveles inválidos" in c and "best_setup" in c
               for c in corrections)


def test_best_setup_rechaza_score_menor_a_85():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 80, "entry": 100.0, "stop": 95.0,
                    "tp1": 110.0, "tp2": 120.0},
        },
        "best_setup": {"asset": "BTC", "direction": "LONG",
                       "entry": 100.0, "stop": 95.0, "tp1": 110.0},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["best_setup"] == {}
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert any("setup_score 80 < 85" in c for c in corrections)


def test_best_setup_rechaza_rr_menor_a_2():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 90, "entry": 100.0, "stop": 95.0,
                    "tp1": 107.5},
        },
        "best_setup": {"asset": "BTC", "direction": "LONG",
                       "entry": 100.0, "stop": 95.0, "tp1": 107.5},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["assets"]["BTC"]["rr"] == 1.5
    assert out["best_setup"] == {}
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert any("R:R 1.5 < 2" in c and "best_setup" in c
               for c in corrections)


def test_scoring_incompleto_deja_total_null_y_sin_best_setup():
    payload = {
        "report": {"date": "2026-12-03"},
        "scoring": {"macro_fundamental": 18, "structure": None,
                    "indicators_volume": 17, "liquidity_positioning": 12,
                    "rr_invalidation": 18, "total": 99},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 90, "entry": 100.0, "stop": 95.0,
                    "tp1": 110.0, "tp2": 120.0},
        },
        "best_setup": {"asset": "BTC", "direction": "LONG",
                       "entry": 100.0, "stop": 95.0, "tp1": 110.0},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["scoring"]["total"] is None
    assert out["best_setup"] == {}
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert any("scoring.total 99" in c and "null" in c for c in corrections)
    assert any("scoring incompleto" in c for c in corrections)


def test_scoring_total_bajo_descarta_oportunidad_principal():
    payload = {
        "report": {"date": "2026-12-03"},
        "scoring": {"macro_fundamental": 18, "structure": 20,
                    "indicators_volume": 15, "liquidity_positioning": 10,
                    "rr_invalidation": 14, "total": 90},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 90, "entry": 100.0, "stop": 95.0,
                    "tp1": 110.0, "tp2": 120.0},
        },
        "best_setup": {"asset": "BTC", "direction": "LONG",
                       "entry": 100.0, "stop": 95.0, "tp1": 110.0},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["scoring"]["total"] == 77.0
    assert out["best_setup"] == {}
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert any("scoring.total 77 < 85" in c for c in corrections)


def test_aggregate_ignora_activos_invalidos_o_bajos():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 30, "decision": "LONG",
                    "setup_score": 75, "entry": 100.0, "stop": 95.0,
                    "tp1": 110.0},
            "SP500": {"tier": "P", "bias": 35, "decision": "LONG",
                      "setup_score": 90, "entry": 5000.0, "stop": 4950.0,
                      "tp1": 5100.0},
            "GOLD": {"tier": "P", "bias": -30, "decision": "SHORT",
                     "setup_score": 95, "entry": 100.0, "stop": 95.0,
                     "tp1": 90.0},
            "OIL": {"tier": "P", "bias": -10, "decision": "SHORT",
                    "setup_score": 80, "entry": 100.0, "stop": 105.0,
                    "tp1": 90.0},
            "NASDAQ": {"tier": "P", "bias": -20, "decision": "SHORT",
                       "setup_score": 65, "entry": 100.0, "stop": 105.0,
                       "tp1": 90.0},
        },
        "best_setup": {"asset": "SP500", "direction": "LONG",
                       "entry": 5000.0, "stop": 4950.0, "tp1": 5100.0},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert out["aggregate"]["decision"] == "LONG"
    assert out["best_setup"]["asset"] == "SP500"
    assert any("GOLD: voto SHORT ignorado en aggregate "
               "(niveles inválidos)" in c for c in corrections)
    assert any("NASDAQ: voto SHORT ignorado en aggregate "
               "(setup_score 65 < 70)" in c for c in corrections)


def test_sin_tp_rr_queda_null_y_no_califica():
    payload = {
        "report": {"date": "2026-12-03"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "setup_score": 90, "entry": 100.0, "stop": 95.0,
                    "rr": 2.5},
        },
        "best_setup": {},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    btc = out["assets"]["BTC"]
    assert btc["levels_valid"] is True
    assert btc["rr"] is None
    assert btc["rr_min_ok"] is None
    assert out["best_setup"] == {}
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert any("rr 2.5 → null" in c for c in corrections)
