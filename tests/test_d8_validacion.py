from datetime import datetime, timezone

from modules.bias_engine import BIAS_BANDS, bias_label
from modules.decision_engine import apply_decision_engine


def _payload(price=90000.0):
    return {
        "report": {"date": "2026-12-30"},
        "assets": {
            "BTC": {
                "tier": "P", "bias": 22, "decision": "LONG",
                "price": price, "entry": 90000.0, "stop": 88000.0,
                "tp1": 93000.0, "setup_score": 80,
            },
        },
        "best_setup": {},
    }


def test_price_fuera_de_0_5_pct_se_corrige_a_snapshot():
    snap = {"prices": {"BTCUSDT": 90000.0}, "bias": {"BTCUSDT": 42}}
    out, corr = apply_decision_engine(
        _payload(price=85000.0), now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        snapshot=snap)
    btc = out["assets"]["BTC"]
    assert btc["price"] == 90000.0
    assert btc["price_llm"] == 85000.0
    assert btc["price_source"] == "snapshot"
    assert any("price 85000.0" in c for c in corr)

    # Dentro de ±0.5% se conserva el precio del LLM.
    out2, corr2 = apply_decision_engine(
        _payload(price=90200.0), now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        snapshot=snap)
    assert out2["assets"]["BTC"]["price"] == 90200.0
    assert out2["assets"]["BTC"]["price_source"] == "llm_validated"
    assert not any("price" in c for c in corr2)


def test_price_ausente_se_rellena_con_snapshot():
    p = _payload()
    p["assets"]["BTC"].pop("price")
    out, _ = apply_decision_engine(
        p, now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        snapshot={"prices": {"BTCUSDT": 90000.0}})
    assert out["assets"]["BTC"]["price"] == 90000.0
    assert out["assets"]["BTC"]["price_source"] == "snapshot"


def test_separa_llm_bias_de_engine_bias_score():
    snap = {"prices": {"BTCUSDT": 90000.0}, "bias": {"BTCUSDT": 42}}
    out, _ = apply_decision_engine(
        _payload(), now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        snapshot=snap)
    btc = out["assets"]["BTC"]
    assert btc["bias"] == 22
    assert btc["llm_bias"] == 22
    assert btc["engine_bias_score"] == 42


def test_bandas_de_bias_unicas():
    assert bias_label(60) == "Muy alcista"
    assert bias_label(59.9) == "Alcista"
    assert bias_label(25) == "Alcista"
    assert bias_label(24.9) == "Neutral"
    assert bias_label(-24.9) == "Neutral"
    assert bias_label(-25) == "Bajista"
    assert bias_label(-60) == "Muy bajista"
    assert [(b[0], b[2]) for b in BIAS_BANDS] == [
        (60, "strong_bull"), (25, "bull"), (-25, "neutral"),
        (-60, "bear"), (-100, "strong_bear"),
    ]
    from modules.delivery import HTML_TEMPLATE
    assert "if (s >= 60)" in HTML_TEMPLATE
    assert "else if (s >= 25)" in HTML_TEMPLATE
    assert "else if (s > -25)" in HTML_TEMPLATE
    assert "else if (s > -60)" in HTML_TEMPLATE
