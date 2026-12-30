from datetime import datetime, timezone

from modules.data_quality import assess_data_quality, quality_summary_lines
from modules.decision_engine import apply_decision_engine
from modules.prompt_builder import format_data_context


def _ind(ind_dict=None):
    base = {"last_close": 100.0, "rsi14": 55.0, "atr14_pct": 2.0}
    if ind_dict:
        base.update(ind_dict)
    return base


def _complete_consolidated():
    crypto = {}
    for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        crypto[sym] = {"precio": 100.0, "cambio_24h_pct": 1.0,
                       "long_short_ratio": 1.0,
                       "_futures_source": "binance"}
    trad_names = {
        "SP500": "S&P 500 (ES)", "NASDAQ": "Nasdaq 100 (NQ)",
        "GOLD": "Gold (XAUUSD)", "SILVER": "Silver (XAGUSD)",
        "OIL": "Crude Oil (WTI)", "DXY": "DXY", "VIX": "VIX",
        "US10Y": "US10Y", "US02Y": "US02Y",
    }
    traditional = {
        name: {"precio_actual": 100.0, "cambio_24h_pct": 0.5}
        for name in trad_names.values()
    }
    ind_crypto = {}
    for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        for tf in ("1w", "1d", "4h", "1h", "15m"):
            ind_crypto[f"{sym}_{tf}"] = _ind()
    ind_trad = {}
    for name in trad_names.values():
        ind_trad[name] = _ind()
        ind_trad[f"{name}__1w"] = _ind()
    return {
        "timestamp": "2026-12-30T08:00:00Z",
        "crypto_derivatives": crypto,
        "traditional_markets": traditional,
        "indicators": {"crypto": ind_crypto, "traditional": ind_trad},
        "bias_scores": {},
    }


def test_qc_ok_con_datos_completos():
    data = _complete_consolidated()
    qc = assess_data_quality(
        data, now_utc=datetime(2026, 12, 30, 8, 5, tzinfo=timezone.utc))
    assert qc["status"] == "ok"
    assert qc["global_no_trade"] is False
    assert qc["assets"]["BTC"]["status"] == "ok"
    assert qc["assets"]["SP500"]["status"] == "ok"


def test_qc_detecta_rango_salto_antiguedad_y_fuente():
    data = _complete_consolidated()
    data["crypto_derivatives"]["BTCUSDT"]["cambio_24h_pct"] = 45.0
    data["crypto_derivatives"]["BTCUSDT"]["_fallback_source"] = \
        "data-api.binance.vision (spot)"
    data["indicators"]["crypto"]["BTCUSDT_1d"]["rsi14"] = 120.0
    data["timestamp"] = "2026-12-29T00:00:00Z"  # 32h antes
    qc = assess_data_quality(
        data, now_utc=datetime(2026, 12, 30, 8, 5, tzinfo=timezone.utc))
    codes = {i["code"] for i in qc["issues"]}
    assert {"jump", "range", "stale", "source_mismatch"} <= codes
    assert qc["status"] == "critical"
    assert qc["assets"]["BTC"]["missing_critical"] is True
    assert qc["global_no_trade"] is True


def test_qc_global_no_trade_si_falta_btc_y_por_activo_si_falta_otro():
    data = _complete_consolidated()
    del data["crypto_derivatives"]["BTCUSDT"]
    data["traditional_markets"]["Crude Oil (WTI)"] = {
        "error": "sin datos"}
    qc = assess_data_quality(
        data, now_utc=datetime(2026, 12, 30, 8, 5, tzinfo=timezone.utc))
    assert qc["global_no_trade"] is True
    assert "BTC" in qc["critical_missing"]
    assert qc["assets"]["OIL"]["missing_critical"] is True
    assert qc["assets"]["SP500"]["missing_critical"] is False

    lines = quality_summary_lines(qc)
    assert any("NO TRADE OBLIGATORIO" in l for l in lines)
    data["data_quality"] = qc
    ctx = format_data_context(data)
    assert "QC DETERMINISTA PRE-LLM" in ctx
    assert "DATO CRÍTICO FALTANTE" in ctx


def test_decision_engine_fuerza_no_trade_por_qc_global_y_por_activo():
    qc_global = {
        "status": "critical", "global_no_trade": True,
        "no_trade_reason": "falta dato crítico para BTC",
        "issues": [{"code": "price_missing", "severity": "critical",
                    "detail": "BTC sin precio"}],
        "assets": {
            "BTC": {"status": "critical", "missing_critical": True,
                    "issues": [{"code": "price_missing",
                                "severity": "critical",
                                "detail": "BTC sin precio"}]},
            "SP500": {"status": "ok", "missing_critical": False, "issues": []},
        },
    }
    payload = {
        "report": {"date": "2026-12-30"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "entry": 100.0, "stop": 95.0, "tp1": 110.0},
            "SP500": {"tier": "P", "bias": 30, "decision": "LONG",
                      "entry": 100.0, "stop": 95.0, "tp1": 110.0},
        },
        "best_setup": {"asset": "SP500", "direction": "LONG",
                       "entry": 100.0, "sl": 95.0, "tp1": 110.0},
    }
    out, corrections = apply_decision_engine(
        payload, now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        data_quality=qc_global)
    assert out["assets"]["BTC"]["decision"] == "NO TRADE"
    assert out["assets"]["SP500"]["decision"] == "NO TRADE"
    assert out["aggregate"]["decision"] == "NO TRADE"
    assert out["best_setup"] == {}
    assert any("QC" in c for c in corrections)
    assert any("NO HAY OPORTUNIDAD DEL DÍA" in str(x)
               for x in out["no_trade_conditions"])
    assert out["data_quality"]["global_no_trade"] is True

    # Solo OIL sin dato crítico: BTC/SP500 siguen operables.
    qc_partial = {
        "status": "critical", "global_no_trade": False,
        "no_trade_reason": "", "issues": [],
        "assets": {
            "BTC": {"status": "ok", "missing_critical": False, "issues": []},
            "OIL": {"status": "critical", "missing_critical": True,
                    "issues": []},
        },
    }
    payload2 = {
        "report": {"date": "2026-12-30"},
        "assets": {
            "BTC": {"tier": "P", "bias": 40, "decision": "LONG",
                    "entry": 100.0, "stop": 95.0, "tp1": 110.0},
            "OIL": {"tier": "P", "bias": 40, "decision": "LONG",
                    "entry": 100.0, "stop": 95.0, "tp1": 110.0},
        },
        "best_setup": {"asset": "OIL", "direction": "LONG",
                       "entry": 100.0, "sl": 95.0, "tp1": 110.0},
    }
    out2, _ = apply_decision_engine(
        payload2, now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        data_quality=qc_partial)
    assert out2["assets"]["BTC"]["decision"] == "LONG"
    assert out2["assets"]["OIL"]["decision"] == "NO TRADE"
    assert out2["assets"]["OIL"]["data_available"] is False
