from modules.bias_engine import compute_bias
from modules.logbook import (append_call, build_feature_snapshot,
                             build_market_snapshot, normalize_structured,
                             quality_from_score, setup_quality_label,
                             strip_json_block_from_md)


def test_decision_desde_setup_y_sesgo():
    legacy = {
        "fecha": "2026-10-13", "sesgo_global": "Alcista",
        "principales": {
            "BTC": {"sesgo": "Alcista", "precio_referencia": 100,
                    "soporte": 99, "invalidacion": 98, "setup": "continuacion"},
            "SP500": {"sesgo": "Alcista", "precio_referencia": 100,
                      "soporte": 99, "invalidacion": 98, "setup": "reversion"},
            "NASDAQ": {"sesgo": "Bajista", "precio_referencia": 100,
                       "soporte": 101, "invalidacion": 102, "setup": "continuacion"},
            "GOLD": {"sesgo": "Neutral", "precio_referencia": 100,
                     "soporte": 99, "invalidacion": 98, "setup": "continuacion"},
            "OIL": {"sesgo": "Alcista", "precio_referencia": 100,
                    "soporte": 99, "invalidacion": 98, "setup": "none"},
        },
    }
    rich = normalize_structured(legacy)
    assets = rich["assets"]
    assert assets["BTC"]["decision"] == "LONG"
    assert assets["SP500"]["decision"] == "SHORT"
    assert assets["NASDAQ"]["decision"] == "SHORT"
    assert assets["GOLD"]["decision"] == "WAIT"
    assert assets["OIL"]["decision"] == "WAIT"


def test_features_geometria_y_indicadores():
    market_data = {
        "indicators": {
            "crypto": {
                "BTCUSDT_1d": {"rsi14": 55.0, "atr14_pct": 2.0,
                               "ema_alignment": "alcista"},
            },
            "traditional": {},
        },
        "bias_scores": {"crypto": {"BTCUSDT": {"score": 35}}},
    }
    structured = {"assets": {
        "BTC": {"decision": "LONG", "entry": 100.0, "stop": 98.0,
                "tp1": 103.0, "tp2": 105.0, "price": 102.0,
                "probability": 60},
    }}
    features = build_feature_snapshot(market_data, structured)
    f = features["BTC"]
    assert f["rsi14"] == 55.0
    assert f["bias_score"] == 35
    assert f["risk_pct"] == 2.0
    assert f["risk_atr"] == 1.0
    assert f["tp1_rr"] == 1.5
    assert f["entry_vs_price_pct"] == -1.96


def test_append_call_guarda_features_y_sesion(tmp_path):
    import json

    path = append_call(
        str(tmp_path),
        {"assets": {}},
        market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v1.4"},
        features={"BTC": {"rsi14": 50.0}},
    )
    with open(path, encoding="utf-8") as fh:
        row = json.loads(fh.readline())
    assert row["features"]["BTC"]["rsi14"] == 50.0
    assert row["call_id"]
    assert row["session"]
    assert row["schema_version"] == 3
    assert row["evaluated"] is False


def test_normalize_contrato_v2():
    structured = {
        "report": {"date": "2026-12-03", "analysis_time": "08:30",
                   "timezone": "America/New_York", "environment": "risk-on",
                   "prompt_version": "v2.0"},
        "assets": {
            "BTC": {
                "tier": "P", "data_available": True, "price": 90000,
                "bias": 40, "setup_score": 88, "decision": "LONG",
                "entry_low": 89000, "entry_high": 89500,
                "stop": 88000, "tp1": 91000, "tp2": 93000,
                "condition": "cierre 4H > 90k", "signal_quality": "A+",
            },
            "XRP": {"tier": "E", "data_available": False, "price": None},
        },
        "scoring": {"macro_fundamental": 18, "structure": 22,
                    "indicators_volume": 17, "liquidity_positioning": 12,
                    "rr_invalidation": 18, "total": 87},
        "top_news": [{"title": "Titular", "source_url": "https://example.com"}],
        "macro": {"fed_policy": "hold"},
        "aggregate": {"main_assets_average_bias": 10,
                      "main_assets_average_score": 70, "decision": "WAIT"},
    }
    rich = normalize_structured(structured)
    btc = rich["assets"]["BTC"]
    assert btc["setup_score"] == 88
    assert btc["entry"] == 89250  # midpoint de la zona
    assert btc["signal_quality"] == "A+"
    assert btc["data_available"] is True
    assert rich["assets"]["XRP"]["data_available"] is False
    assert rich["scoring"]["total"] == 87
    assert rich["top_news"][0]["title"] == "Titular"
    assert rich["report"]["environment"] == "risk-on"
    # El contrato v2.0 exige las 15 claves; las omitidas quedan sin datos.
    assert len(rich["assets"]) == 15
    assert rich["assets"]["GOLD"]["data_available"] is False
    assert rich["assets"]["GOLD"]["decision"] == "NO TRADE"


def test_quality_from_score_bandas():
    assert quality_from_score(90) == "A+"
    assert quality_from_score(80) == "A"
    assert quality_from_score(72) == "B"
    assert quality_from_score(65) == "C"
    assert quality_from_score(50) == "NO TRADE"
    assert quality_from_score(None) == "NO TRADE"
    assert setup_quality_label(90) == "Alta"
    assert setup_quality_label(72) == "Media"
    assert setup_quality_label(60) == "Baja"
    assert setup_quality_label(None) == ""


def test_strip_json_elimina_anexo_vacio():
    md = ("# Brief\n\n## 11. CONCLUSIÓN Y PLAN DE ACCIÓN\n\nTexto.\n\n"
          "## 12. ANEXO TÉCNICO — CONTRATO JSON v2.0\n\n"
          '```json\n{"report": {}}\n```\n')
    out = strip_json_block_from_md(md)
    assert "ANEXO TÉCNICO" not in out
    assert '"report"' not in out
    assert out.rstrip().endswith("Texto.")


def test_snapshot_registra_instrumento_y_fuente_crypto():
    market_data = {
        "timestamp": "2026-12-30 08:00:00",
        "crypto_derivatives": {
            "BTCUSDT": {
                "precio": 100.0,
                "_futures_source": "okx",
            },
            "ETHUSDT": {
                "precio": 50.0,
                "_fallback_source": "data-api.binance.vision (spot)",
                "_futures_source": "okx",
            },
        },
        "traditional_markets": {
            "S&P 500 (ES)": {"precio_actual": 5000.0},
        },
        "bias_scores": {},
    }
    snap = build_market_snapshot(market_data)
    assert snap["prices"]["BTCUSDT"] == 100.0
    assert snap["instruments"]["BTCUSDT"] == "perp"
    assert snap["sources"]["BTCUSDT"] == "okx"
    assert snap["instruments"]["ETHUSDT"] == "spot"
    assert "spot" in snap["sources"]["ETHUSDT"]
    assert snap["prices"]["S&P 500 (ES)"] == 5000.0


def test_snapshot_y_features_guardan_bias_detail():
    ind_crypto = {
        "ema_alignment": "alcista", "price_vs_ema200_pct": 5.0,
        "rsi14": 60.0, "macd_state": "alcista expandiendo",
        "z_score_30d": 0.5, "max_drawdown_30d_pct": -2.0, "adx14": 35.0,
    }
    b_crypto = compute_bias(
        ind_crypto, funding_regime={"percentil_90d": 95}, ls_ratio=2.6,
        fng={"value": 40}, is_crypto=True)
    b_trad = compute_bias(
        dict(ind_crypto, adx14=20.0), fng=None, is_crypto=False)
    market_data = {
        "crypto_derivatives": {"BTCUSDT": {"precio": 100.0}},
        "traditional_markets": {"S&P 500 (ES)": {"precio_actual": 5000.0}},
        "bias_scores": {
            "crypto": {"BTCUSDT": b_crypto},
            "traditional": {"S&P 500 (ES)": b_trad},
        },
    }
    structured = {"assets": {
        "BTC": {"decision": "WAIT"},
        "SP500": {"decision": "WAIT"},
    }}
    snap = build_market_snapshot(market_data)
    features = build_feature_snapshot(market_data, structured)

    detail = snap["bias_detail"]["BTCUSDT"]
    assert detail["score"] == b_crypto["score"]
    assert detail["is_crypto"] is True
    assert detail["adx14"] == 35.0
    assert detail["missing"] == []
    assert detail["components"] == b_crypto["components_raw"]
    assert detail["weights"] == b_crypto["weights"]
    assert detail["weights_pre_adx"] == b_crypto["weights_pre_adx"]
    assert features["BTC"]["bias_detail"] == detail

    trad = snap["bias_detail"]["S&P 500 (ES)"]
    assert trad["is_crypto"] is False
    assert trad["adx14"] == 20.0
    assert trad["missing"] == ["positioning", "sentiment"]
    assert features["SP500"]["bias_detail"] == trad
