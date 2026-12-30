from modules.bias_engine import compute_bias
from modules.prompt_builder import (
    build_full_prompt,
    format_data_context,
    get_system_prompt,
)

DATA = {"timestamp": "2026-12-03 08:30"}


def _ind(**over):
    base = {
        "ema_alignment": "alcista",
        "price_vs_ema200_pct": 5.0,
        "rsi14": 60.0,
        "macd_state": "alcista expandiendo",
        "z_score_30d": 0.5,
        "max_drawdown_30d_pct": -2.0,
        "adx14": 20.0,
    }
    base.update(over)
    return base


def test_maestro_no_inyecta_esquema_legacy():
    out = build_full_prompt(
        DATA, "CONTENIDO MAESTRO v2.0",
        "Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md",
    )
    assert "CONTENIDO MAESTRO v2.0" in out
    assert "ESQUEMA JSON OBLIGATORIO" not in out


def test_system_prompt_v2_por_defecto():
    sp = get_system_prompt(
        "Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md")
    assert "14 secciones" in sp
    assert "equipo de analistas" in sp


def test_contexto_bias_muestra_pesos_efectivos_y_cobertura():
    bias = compute_bias(
        _ind(adx14=35.0),
        funding_regime={"percentil_90d": 50},
        ls_ratio=1.0,
        fng={"value": 50},
        is_crypto=True,
    )
    ctx = format_data_context({
        "timestamp": "2026-12-30 08:00",
        "bias_scores": {"crypto": {"BTCUSDT": bias}},
    })
    assert f"BTCUSDT: {bias['score']:+d} ({bias['label']})" in ctx
    assert (
        "pesos efectivos: trend=38, momentum=17, volatility=10, "
        "positioning=20, sentiment=15"
    ) in ctx
    assert (
        "pre-ADX: trend=30, momentum=25, volatility=10, "
        "positioning=20, sentiment=15"
    ) in ctx
    assert "cobertura: faltantes=ninguno | ADX14=35.0 | is_crypto=sí" in ctx


def test_contexto_bias_muestra_faltantes_redistribuidos_y_tradicional():
    crypto = compute_bias(_ind(adx14=20.0), fng=None, is_crypto=True)
    ctx = format_data_context({
        "timestamp": "2026-12-30 08:00",
        "bias_scores": {"crypto": {"BTCUSDT": crypto}},
    })
    assert (
        "pesos efectivos: trend=46, momentum=39, volatility=15 | "
        "pre-ADX: trend=46, momentum=39, volatility=15"
    ) in ctx
    assert (
        "cobertura: faltantes=sentiment, positioning (peso redistribuido) "
        "| ADX14=20.0 | is_crypto=sí"
    ) in ctx

    trad = compute_bias(_ind(adx14=20.0), fng=None, is_crypto=False)
    ctx_trad = format_data_context({
        "timestamp": "2026-12-30 08:00",
        "bias_scores": {"traditional": {"S&P 500 (ES)": trad}},
    })
    assert (
        "faltantes=positioning, sentiment (peso redistribuido)"
    ) in ctx_trad
    assert "ADX14=20.0 | is_crypto=no" in ctx_trad


def test_contexto_bias_legacy_no_agrega_trazabilidad():
    ctx = format_data_context({
        "timestamp": "2026-12-30 08:00",
        "bias_scores": {"crypto": {"BTCUSDT": {
            "score": 10,
            "label": "Neutral",
            "components": {"trend": 0.2},
            "weights": {"trend": 100},
        }}},
    })
    assert "BTCUSDT: +10 (Neutral)" in ctx
    assert "pesos efectivos" not in ctx
    assert "pre-ADX" not in ctx
    assert "cobertura:" not in ctx


def test_contexto_bias_acepta_bias_detail_anidado():
    ctx = format_data_context({
        "timestamp": "2026-12-30 08:00",
        "bias_scores": {"crypto": {"BTCUSDT": {
            "score": 5,
            "label": "Neutral",
            "components": {"trend": 0.1},
            "bias_detail": {
                "score": 5,
                "label": "Neutral",
                "is_crypto": True,
                "adx14": 28.5,
                "missing": ["positioning"],
                "components": {"trend": 0.1},
                "weights": {
                    "trend": 42, "momentum": 33, "volatility": 25},
                "weights_pre_adx": {
                    "trend": 38, "momentum": 37, "volatility": 25},
            },
        }}},
    })
    assert (
        "pesos efectivos: trend=42, momentum=33, volatility=25 | "
        "pre-ADX: trend=38, momentum=37, volatility=25"
    ) in ctx
    assert (
        "cobertura: faltantes=positioning (peso redistribuido) "
        "| ADX14=28.5 | is_crypto=sí"
    ) in ctx
