"""
╔══════════════════════════════════════════════════════╗
║         MÓDULO DE CONSTRUCCIÓN DEL PROMPT             ║
║  Combina el template con los datos en tiempo real      ║
╚══════════════════════════════════════════════════════╝
"""

import json
import os
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

logger = logging.getLogger("MarketBrief")

_SPANISH_WEEKDAYS = [
    "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo",
]
_SPANISH_MONTHS = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def _format_prompt_date(now_utc: datetime | None = None) -> str:
    """Fecha en español y zona de reporte (America/New_York), DST-safe."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(ZoneInfo("America/New_York"))
    wd = _SPANISH_WEEKDAYS[local.weekday()]
    return (f"{wd}, {local.day:02d} de {_SPANISH_MONTHS[local.month]} "
            f"de {local.year} ({local.strftime('%H:%M')} ET; "
            f"{now.astimezone(timezone.utc).strftime('%H:%M')} UTC)")


def load_prompt_template(filepath: str) -> str:
    """Carga el template del prompt desde archivo."""
    if not os.path.exists(filepath):
        logger.error(f"No se encontró el archivo de prompt: {filepath}")
        raise FileNotFoundError(f"Prompt template no encontrado: {filepath}")

    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()


# Orden FIJO de los 5 activos principales del brief (v1.4)
# Las claves son las "claves internas" como aparecen en bias_scores/indicators.
PRINCIPAL_ASSETS_ORDER = [
    ("BTCUSDT",          "BTC",    "crypto"),
    ("S&P 500 (ES)",     "SP500",  "traditional"),
    ("Nasdaq 100 (NQ)",  "NASDAQ", "traditional"),
    ("Gold (XAUUSD)",    "GOLD",   "traditional"),
    ("Crude Oil (WTI)",  "OIL",    "traditional"),
]

# Activos macro_context — referencias, no análisis profundo
MACRO_CONTEXT_ORDER = [
    ("DXY",     "DXY",    "traditional"),
    ("VIX",     "VIX",    "traditional"),
    ("US10Y",   "US10Y",  "traditional"),
]

# Activos watchlist — bias dashboard, sin análisis profundo
WATCHLIST_ORDER = [
    ("ETHUSDT",         "ETH",     "crypto"),
    ("SOLUSDT",         "SOL",     "crypto"),
    ("Silver (XAGUSD)", "SILVER",  "traditional"),
    ("US02Y",           "US02Y",   "traditional"),
]


def _compute_principal_assets_summary(data: dict) -> list[dict]:
    """
    Devuelve los 5 activos principales (FIJOS) con sus bias scores
    precalculados. El LLM consume este orden para la sección "Top 5".
    """
    bias_scores = data.get("bias_scores", {})
    summary = []
    for internal_key, brief_key, category in PRINCIPAL_ASSETS_ORDER:
        b = (bias_scores.get(category) or {}).get(internal_key)
        if isinstance(b, dict) and "score" in b:
            summary.append({
                "asset_internal": internal_key,
                "asset_brief": brief_key,
                "score": int(b["score"]),
                "label": b.get("label", ""),
                "category": category,
                "components": b.get("components", {}),
            })
        else:
            summary.append({
                "asset_internal": internal_key,
                "asset_brief": brief_key,
                "score": None,
                "label": "N/A",
                "category": category,
            })
    return summary


def _append_indicator_lines(sections: list, vals: dict) -> None:
    """Helper para formatear bloque de indicadores de forma compacta."""
    keys_compact = [
        ("last_close", "precio"),
        ("ema10", "EMA10"),
        ("ema20", "EMA20"),
        ("ema55", "EMA55"),
        ("ema200", "EMA200"),
        ("price_vs_ema200_pct", "vs EMA200 %"),
        ("ema_alignment", "alineación"),
        ("rsi14", "RSI14"),
        ("macd_state", "MACD"),
        ("atr14_pct", "ATR %"),
        ("bb_percent", "BB%"),
        ("adx14", "ADX"),
        ("trend_strength", "fuerza"),
    ]
    parts = []
    for key, label in keys_compact:
        if key in vals and vals[key] is not None:
            parts.append(f"{label}={vals[key]}")
    # Pinta en 2 líneas si es largo
    chunked = [parts[i:i+6] for i in range(0, len(parts), 6)]
    for chunk in chunked:
        sections.append("    " + "  ".join(chunk))


_BIAS_WEIGHT_ORDER = (
    "trend", "momentum", "volatility", "positioning", "sentiment",
)
_BIAS_TRACE_FIELDS = (
    "weights_pre_adx", "missing", "adx14", "is_crypto", "components_raw",
)


def _format_bias_weights(weights) -> str:
    """Formatea pesos de bias en orden canónico: 'trend=30, momentum=25, ...'."""
    if not isinstance(weights, dict) or not weights:
        return "N/A"
    order = {k: i for i, k in enumerate(_BIAS_WEIGHT_ORDER)}
    items = sorted(weights.items(),
                   key=lambda kv: (order.get(kv[0], len(order)), str(kv[0])))
    return ", ".join(f"{k}={v}" for k, v in items)


def _bias_trace(b: dict) -> dict | None:
    """Extrae pesos y cobertura del bias si el bloque trae trazabilidad.

    Acepta un `bias_detail` anidado o los campos planos que devuelve
    `compute_bias` (`weights_pre_adx`, `missing`, `adx14`, `is_crypto`).
    Devuelve None para dicts legacy sin trazabilidad.
    """
    detail = b.get("bias_detail")
    source = detail if isinstance(detail, dict) else b
    if not any(k in source for k in _BIAS_TRACE_FIELDS):
        return None
    return {
        "weights": source.get("weights")
        if isinstance(source.get("weights"), dict) else None,
        "weights_pre_adx": source.get("weights_pre_adx")
        if isinstance(source.get("weights_pre_adx"), dict) else None,
        "missing": source.get("missing")
        if isinstance(source.get("missing"), list) else None,
        "adx14": source.get("adx14"),
        "is_crypto": source.get("is_crypto"),
    }


def _append_bias_trace_lines(sections: list, trace: dict) -> None:
    """Agrega pesos efectivos/pre-ADX y cobertura del bias al contexto."""
    if trace.get("weights") or trace.get("weights_pre_adx"):
        weights_txt = _format_bias_weights(trace.get("weights"))
        pre_txt = _format_bias_weights(trace.get("weights_pre_adx"))
        sections.append(
            f"      pesos efectivos: {weights_txt} | pre-ADX: {pre_txt}")

    parts = []
    missing = trace.get("missing")
    if isinstance(missing, list):
        if missing:
            missing_txt = ", ".join(str(x) for x in missing)
            parts.append(f"faltantes={missing_txt} (peso redistribuido)")
        else:
            parts.append("faltantes=ninguno")
    adx = trace.get("adx14")
    parts.append(f"ADX14={adx}" if adx is not None else "ADX14=N/A")
    is_crypto = trace.get("is_crypto")
    if is_crypto is True:
        parts.append("is_crypto=sí")
    elif is_crypto is False:
        parts.append("is_crypto=no")
    else:
        parts.append("is_crypto=N/A")
    sections.append("      cobertura: " + " | ".join(parts))


_NA_TOKENS = {"n/a", "n/d", "na", "none", "null", "", "error", "-"}


def _sanitize_node(node):
    """Convierte 'N/A'/'ERROR'/None en None para que el contexto del LLM
    nunca muestre marcadores de error como si fueran datos reales."""
    if isinstance(node, dict):
        return {k: _sanitize_node(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_sanitize_node(x) for x in node]
    if isinstance(node, str):
        s = node.strip()
        if s.lower() in _NA_TOKENS:
            return None
        return node
    return node


def format_data_context(data: dict) -> str:
    """
    Formatea los datos recolectados en un bloque de contexto
    legible para Claude.
    """
    data = _sanitize_node(data)
    sections = []

    # ── Header ──
    sections.append(f"📊 DATOS DE MERCADO RECOLECTADOS — {data['timestamp']}")
    sections.append("=" * 60)

    # ── QC determinista pre-LLM ──
    qc = data.get("data_quality")
    if isinstance(qc, dict) and qc:
        try:
            from modules.data_quality import quality_summary_lines
            qc_lines = quality_summary_lines(qc)
        except Exception:
            qc_lines = [f"  Estado QC: {qc.get('status', 'unknown')}"]
        if qc_lines:
            sections.append("\n▸ QC DETERMINISTA PRE-LLM (datos verificados)")
            sections.append("-" * 40)
            sections.extend(qc_lines)
            if qc.get("global_no_trade"):
                sections.append(
                    "  ⚠ Instrucción obligatoria: si falta dato crítico, "
                    "emite NO TRADE y no propongas entradas.")

    # ── Mercados Tradicionales ──
    sections.append("\n▸ MERCADOS TRADICIONALES (Yahoo Finance)")
    sections.append("-" * 40)
    for name, values in data.get("traditional_markets", {}).items():
        if "error" in values:
            sections.append(f"  {name}: ERROR — {values['error']}")
        else:
            lines = [f"  {name}:"]
            for key, val in values.items():
                if val is None:
                    continue
                lines.append(f"    • {key}: {val}")
            sections.append("\n".join(lines))

    # ── Crypto Derivados ──
    sections.append("\n▸ DERIVADOS CRYPTO (Binance Futures)")
    sections.append("-" * 40)
    for name, values in data.get("crypto_derivatives", {}).items():
        if "error" in values:
            sections.append(f"  {name}: ERROR — {values['error']}")
        else:
            lines = [f"  {name}:"]
            for key, val in values.items():
                if val is None:
                    continue
                if key.startswith("candles_") and isinstance(val, list):
                    if key in ("candles_4h_last5", "candles_1d_last5"):
                        lines.append(f"    • {key}: [últimas 5 velas incluidas]")
                        for i, candle in enumerate(val):
                            lines.append(
                                f"      Vela {i+1}: O={candle['open']} H={candle['high']} L={candle['low']} C={candle['close']} V={candle['volume']}")
                    else:
                        lines.append(
                            f"    • {key}: [últimas 2 velas] " +
                            " | ".join(
                                f"O={c['open']} H={c['high']} L={c['low']} "
                                f"C={c['close']} V={c['volume']}"
                                for c in val[-2:]))
                else:
                    lines.append(f"    • {key}: {val}")
            sections.append("\n".join(lines))

    # ── Fear & Greed ──
    sections.append("\n▸ FEAR & GREED INDEX")
    sections.append("-" * 40)
    fng = data.get("fear_greed_index", {})
    sections.append(
        f"  Valor: {fng.get('value', 'N/A')} — {fng.get('classification', 'N/A')}")

    # ── CoinMarketCap ──
    cmc = data.get("coinmarketcap", {})
    if cmc and "error" not in cmc:
        sections.append("\n▸ COINMARKETCAP (Métricas globales + por cripto)")
        sections.append("-" * 40)

        gm = cmc.get("global_metrics", {})
        if gm and "error" not in gm:
            sections.append("  Mercado Crypto Global:")
            for key, val in gm.items():
                if val is None:
                    continue
                sections.append(f"    • {key}: {val}")

        coins = cmc.get("coins", {})
        if coins and "error" not in coins:
            for symbol, coin_data in coins.items():
                lines = [f"  {symbol} (CoinMarketCap):"]
                for key, val in coin_data.items():
                    if val is None:
                        continue
                    lines.append(f"    • {key}: {val}")
                sections.append("\n".join(lines))

    # ── Datos de Correlación ──
    sections.append("\n▸ DATOS PARA CORRELACIONES (retornos diarios alineados, ventana 90d)")
    sections.append("-" * 40)
    corr_data = data.get("correlation_data", {}) or {}
    corr_meta = corr_data.get("_corr_meta") or {}
    if corr_meta:
        sections.append(
            f"  Ventana: {corr_meta.get('window_days')}d · "
            f"n_eff={corr_meta.get('n_eff')} retornos alineados"
            + (f" ({corr_meta.get('date_start')} → {corr_meta.get('date_end')})"
               if corr_meta.get("date_start") else ""))
    for name, values in corr_data.items():
        if name.startswith("_") or not isinstance(values, dict):
            continue
        if "error" in values:
            sections.append(f"  {name}: ERROR — {values['error']}")
        else:
            retornos = values.get("retornos_pct", [])
            n_eff = values.get("n_eff")
            sections.append(
                f"  {name}: {len(retornos)} retornos recientes mostrados"
                + (f" (n_eff={n_eff})" if n_eff is not None else ""))
            if retornos:
                sections.append(f"    Retornos: {retornos}")
    # Matriz de correlación (None = sin datos/varlanza; nunca NaN→0)
    cm = corr_data.get("_corr_matrix") or {}
    if cm and "error" not in cm:
        sections.append("\n  Matriz de correlación (Pearson, alineada por fecha):")
        labels = sorted(cm.keys())
        if labels:
            sections.append("    " + " ".join(f"{l:5s}" for l in labels))
            for lbl in labels:
                row = cm.get(lbl) or {}
                parts = []
                for l in labels:
                    v = row.get(l)
                    if isinstance(v, (int, float)):
                        parts.append(f"{v:5.2f}")
                    else:
                        parts.append("    —")
                sections.append(f"    {lbl:5s} " + " ".join(parts))
    elif isinstance(cm, dict) and cm.get("error"):
        sections.append(f"  Matriz de correlación: {cm['error']}")

    # ── Zonas de Liquidación (proxy) ──
    liq = data.get("liquidation_zones", {})
    if liq and "error" not in liq:
        sections.append("\n▸ LIQUIDACIONES 24h (proxy: wicks 1h ponderados por volumen)")
        sections.append("-" * 40)
        sections.append(f"  Símbolo: {liq.get('symbol', 'BTCUSDT')}  "
                        f"Método: {liq.get('proxy_metodo', '')}")
        short_zones = liq.get("top_short_squeeze_zones", [])
        long_zones = liq.get("top_long_liquidation_zones", [])
        if short_zones:
            sections.append("  Top zonas SHORT SQUEEZE (mecha superior dominante):")
            for z in short_zones:
                sections.append(
                    f"    • {z['precio']} ({z['wick_pct']}% wick) — {z['timestamp']}")
        if long_zones:
            sections.append("  Top zonas LONG LIQUIDATION (mecha inferior dominante):")
            for z in long_zones:
                sections.append(
                    f"    • {z['precio']} ({z['wick_pct']}% wick) — {z['timestamp']}")
        if not short_zones and not long_zones:
            sections.append("  Sin wicks anómalos detectados en 24h.")

    # ── Régimen de Funding ──
    fr = data.get("funding_regime", {})
    if fr and "error" not in fr:
        sections.append("\n▸ FUNDING REGIMEN (perpetuo BTCUSDT)")
        sections.append("-" * 40)
        sections.append(f"  Funding actual: {fr.get('funding_actual_pct')}%")
        sections.append(f"  Promedio 7d:    {fr.get('promedio_7d_pct')}%  "
                        f"(max {fr.get('max_7d_pct')}% / min {fr.get('min_7d_pct')}%)")
        sections.append(f"  Percentil 90d:  {fr.get('percentil_90d')}")
        sections.append(f"  Días consecutivos mismo signo: "
                        f"{fr.get('dias_consecutivos_mismo_signo')}")
        sections.append(f"  Régimen: {fr.get('regimen')}")

    # ── Indicadores Técnicos pre-calculados ──
    ind = data.get("indicators", {})
    if ind:
        sections.append("\n▸ INDICADORES TÉCNICOS PRE-CALCULADOS (verificados, NO inventar)")
        sections.append("-" * 40)
        sections.append("  ⚠ Usa estos valores como fuente primaria. Si citas un")
        sections.append("    nivel técnico, debe coincidir ±0.5% con estos datos.")

        crypto_ind = ind.get("crypto", {})
        if crypto_ind:
            sections.append("\n  -- CRYPTO --")
            for label, vals in crypto_ind.items():
                if "error" in vals:
                    sections.append(f"  {label}: ERROR — {vals['error']}")
                    continue
                sections.append(f"  {label}:")
                _append_indicator_lines(sections, vals)

        trad_ind = ind.get("traditional", {})
        if trad_ind:
            sections.append("\n  -- TRADICIONALES (1d) --")
            for label, vals in trad_ind.items():
                if "error" in vals:
                    sections.append(f"  {label}: ERROR — {vals['error']}")
                    continue
                sections.append(f"  {label}:")
                _append_indicator_lines(sections, vals)

    # ── Bias Scores ──
    bias_scores = data.get("bias_scores", {})
    if bias_scores:
        sections.append("\n▸ BIAS SCORES (motor numérico interno, -100 muy bajista / +100 muy alcista)")
        sections.append("-" * 40)
        sections.append("  Usa estos scores como ancla del sesgo. Justifícalos con los datos.")

        for category, scores in bias_scores.items():
            if not scores:
                continue
            sections.append(f"\n  -- {category.upper()} --")
            for asset, b in scores.items():
                if "error" in b:
                    continue
                comps = b.get("components", {})
                comp_str = ", ".join(f"{k}={v:+.2f}" for k, v in comps.items())
                sections.append(
                    f"  {asset}: {b['score']:+d} ({b['label']})  | {comp_str}")
                trace = _bias_trace(b)
                if trace:
                    _append_bias_trace_lines(sections, trace)

    # ── MÉTRICAS ADICIONALES (B2) ──
    try:
        idata = data.get("indicators", {})
    except Exception:
        idata = {}
    crypto_meta = idata.get("crypto", {}) if isinstance(idata, dict) else {}
    trad_meta = idata.get("traditional", {}) if isinstance(idata, dict) else {}
    metas = []
    for m in (crypto_meta, trad_meta):
        if isinstance(m, dict):
            metas.extend(m.values())
    add = {}
    for m in metas:
        if isinstance(m, dict):
            lab = m.get("label") or ""
            if m.get("vol_realized_30d_pct") is not None:
                add.setdefault(lab or "UNKNOWN", {})["vol_30d%"] = m.get("vol_realized_30d_pct")
            if m.get("max_drawdown_30d_pct") is not None:
                add.setdefault(lab or "UNKNOWN", {})["dd_30d%"] = m.get("max_drawdown_30d_pct")
            if m.get("z_score_30d") is not None:
                add.setdefault(lab or "UNKNOWN", {})["z30"] = m.get("z_score_30d")
    if add:
        sections.append("\n▸ MÉTRICAS ADICIONALES (30d): z-score, drawdown, volatilidad realizada")
        sections.append("-" * 40)
        for k, v in sorted(add.items()):
            sections.append(f"  {k}: " + ", ".join(f"{kk}={vv}" for kk, vv in v.items()))

    # ── TOP 5 PRINCIPALES (orden FIJO — usar para sección 5 del brief) ──
    principales = _compute_principal_assets_summary(data)
    sections.append("\n▸ TOP 5 PRINCIPALES (orden FIJO — análisis profundo en sección 5 del brief)")
    sections.append("-" * 40)
    for i, p in enumerate(principales, 1):
        score_str = f"{p['score']:+d}" if p['score'] is not None else "N/A"
        sections.append(
            f"  #{i}: {p['asset_brief']:6s}  score={score_str}  "
            f"({p['label']}, internal: {p['asset_internal']})")

    # ── MACRO CONTEXT ASSETS (referencias, no análisis profundo) ──
    bias_scores_all = data.get("bias_scores", {})
    sections.append("\n▸ MACRO CONTEXT (referencias para sección 4 del brief)")
    sections.append("-" * 40)
    for internal_key, brief_key, category in MACRO_CONTEXT_ORDER:
        b = (bias_scores_all.get(category) or {}).get(internal_key)
        if isinstance(b, dict) and "score" in b:
            sections.append(
                f"  {brief_key:6s}  score={b['score']:+d}  ({b.get('label', '')})")

    # ── WATCHLIST (solo Bias Dashboard, sin análisis profundo) ──
    sections.append("\n▸ WATCHLIST (incluir en Bias Dashboard, NO en Top 5)")
    sections.append("-" * 40)
    for internal_key, brief_key, category in WATCHLIST_ORDER:
        b = (bias_scores_all.get(category) or {}).get(internal_key)
        if isinstance(b, dict) and "score" in b:
            sections.append(
                f"  {brief_key:6s}  score={b['score']:+d}  ({b.get('label', '')})")

    # ── CONTEXTO MACRO: FRED + VIX TS + Sectores ──
    fred = data.get("fred_macro", {})
    if fred:
        sections.append("\n▸ CONTEXTO MACRO — FRED (curva yield + liquidez Fed)")
        sections.append("-" * 40)
        if "info" in fred:
            sections.append(f"  {fred['info']}")
        else:
            yc = fred.get("yield_curve", {})
            lq = fred.get("liquidity", {})
            if yc.get("spread_10y_2y") is not None:
                spread_date = yc.get("spread_date")
                spread_date_txt = f" ({spread_date})" if spread_date else ""
                sections.append(
                    f"  Spread 10Y-2Y{spread_date_txt}: "
                    f"{yc['spread_10y_2y']:+.2f} pp  "
                    f"(US10Y={yc.get('us10y')} / US2Y={yc.get('us2y')})")
                sections.append(
                    f"  Curva invertida: {yc.get('inverted')}  "
                    f"(observaciones diarias consecutivas en inversión: "
                    f"{yc.get('days_inverted_recent', 0)})")
            if lq.get("rrp_balance_billions") is not None:
                rrp_date = lq.get("rrp_date")
                rrp_date_txt = f" ({rrp_date})" if rrp_date else ""
                rrp_delta = lq.get("rrp_delta_7d_billions")
                rrp_delta_txt = (
                    f"  (Δ 7d: {rrp_delta:+.1f}B)" if rrp_delta is not None else ""
                )
                sections.append(
                    f"  RRP balance{rrp_date_txt}: "
                    f"${lq['rrp_balance_billions']:.1f}B{rrp_delta_txt}")
            if lq.get("tga_balance_billions") is not None:
                tga_date = lq.get("tga_date")
                tga_date_txt = f" ({tga_date})" if tga_date else ""
                tga_delta = lq.get("tga_delta_7d_billions")
                tga_delta_txt = (
                    f"  (Δ 7d: {tga_delta:+.1f}B)" if tga_delta is not None else ""
                )
                sections.append(
                    f"  TGA balance (prom. semanal){tga_date_txt}: "
                    f"${lq['tga_balance_billions']:.1f}B{tga_delta_txt}")
            if lq.get("fed_funds_rate") is not None:
                sections.append(f"  Fed Funds rate: {lq['fed_funds_rate']:.2f}%")
            for line in fred.get("interpretation", []):
                sections.append(f"  ⓘ {line}")

    # VIX Term Structure
    vt = data.get("vix_term", {})
    if vt and "error" not in vt:
        sections.append("\n▸ CONTEXTO MACRO — VIX TERM STRUCTURE")
        sections.append("-" * 40)
        sections.append(
            f"  VIX9D: {vt.get('vix9d')} | VIX: {vt.get('vix')} | "
            f"VIX3M: {vt.get('vix3m')} | VVIX: {vt.get('vvix')}")
        if vt.get("ratio_9d_vs_vix") is not None:
            sections.append(f"  Ratio VIX9D/VIX: {vt['ratio_9d_vs_vix']}")
        if vt.get("ratio_vix_vs_3m") is not None:
            sections.append(f"  Ratio VIX/VIX3M:  {vt['ratio_vix_vs_3m']}")
        sections.append(f"  Label: {vt.get('label', 'N/A')}")
        if vt.get("interpretation"):
            sections.append(f"  ⓘ {vt['interpretation']}")

    # Sector Rotation
    sr = data.get("sector_rotation", {})
    if sr and "error" not in sr:
        sections.append("\n▸ CONTEXTO MACRO — SECTOR ROTATION (USA)")
        sections.append("-" * 40)
        for entry in sr.get("perf_7d_ranking", []):
            sections.append(
                f"  {entry['sector']:22s}  7d: {entry['pct']:+.2f}%")
        sections.append(f"  Régimen: {sr.get('regime', 'N/A')}")
        if sr.get("interpretation"):
            sections.append(f"  ⓘ {sr['interpretation']}")

    # ── Options Flow BTC (Deribit) ──
    of = data.get("options_flow", {})
    if of and "error" not in of:
        sections.append("\n▸ OPTIONS FLOW BTC (Deribit)")
        sections.append("-" * 40)
        sections.append(f"  Spot: {of.get('spot')}")
        sections.append(f"  PC ratio global: {of.get('global_pc_ratio')}  "
                        f"(call OI {of.get('global_call_oi')}, "
                        f"put OI {of.get('global_put_oi')})")
        next_exp = of.get("next_expiry")
        if next_exp:
            sections.append(
                f"  Próximo expiry: {next_exp}  "
                f"(PC {of.get('next_expiry_pc_ratio')}, "
                f"calls {of.get('next_expiry_call_oi')}, "
                f"puts {of.get('next_expiry_put_oi')})")
        mp = of.get("max_pain")
        if mp is not None:
            sections.append(
                f"  Max pain: {mp:.0f}  ({of.get('max_pain_vs_spot_pct'):+.2f}% vs spot)")
        top = of.get("top_oi_strikes_near_spot", [])
        if top:
            sections.append("  Top 5 strikes con OI cerca del spot:")
            for s in top:
                sections.append(
                    f"    • {s['strike']:.0f} ({s['vs_spot_pct']:+.2f}%): "
                    f"total OI {s['total_oi']} (C {s['call_oi']} / P {s['put_oi']})")
        for line in of.get("interpretation", []):
            sections.append(f"  ⓘ {line}")

    # ── News & Sentiment ──
    news = data.get("news", {})
    if news:
        sections.append("\n▸ NEWS & SENTIMENT (últimas 24h)")
        sections.append("-" * 40)
        cp = news.get("crypto", {}) or {}
        if cp.get("items"):
            sections.append("  -- CRYPTO (CryptoPanic, top score) --")
            for it in cp["items"][:5]:
                sections.append(
                    f"    [{it['score']:+d}] {it['published']} "
                    f"({','.join(it.get('currencies') or [])}): "
                    f"{it['title']}")
        elif cp.get("info"):
            sections.append(f"  -- CRYPTO -- {cp['info']}")
        elif "error" in cp:
            sections.append(f"  -- CRYPTO -- ERROR: {cp['error']}")

        mc = news.get("macro", {}) or {}
        if mc.get("items"):
            sections.append("  -- MACRO/EQUITY (Finnhub, más recientes) --")
            for it in mc["items"][:5]:
                sections.append(
                    f"    {it['published']} [{it.get('source')}]: "
                    f"{it['headline']}")
        elif mc.get("info"):
            sections.append(f"  -- MACRO -- {mc['info']}")
        elif "error" in mc:
            sections.append(f"  -- MACRO -- ERROR: {mc['error']}")

    # ── COT Report ──
    cot = data.get("cot_report", {})
    if cot and "markets" in cot:
        sections.append("\n▸ COT REPORT (CFTC Legacy Futures-Only — smart money semanal)")
        sections.append("-" * 40)
        sections.append("  Convención: 'Commercials' = hedgers (suelen contrarian al precio).")
        for alias, d in cot["markets"].items():
            if "error" in d:
                sections.append(f"  {alias}: ERROR — {d['error']}")
                continue
            sections.append(
                f"  {alias} ({d.get('report_date', '')[:10]}): {d.get('summary', '')}")

    # ── Calendario Macro ──
    mc = data.get("macro_calendar", {})
    if mc and "error" not in mc:
        sections.append("\n▸ EVENTOS MACRO HOY (alto impacto)")
        sections.append("-" * 40)
        events = mc.get("events_today_high_impact", [])
        if events:
            for ev in events:
                sections.append(
                    f"  • {ev.get('hora', 'N/A')} [{ev.get('pais', '')}] "
                    f"{ev.get('evento', '')} — "
                    f"prev: {ev.get('previo', 'N/A')}  est: {ev.get('estimado', 'N/A')}")
        else:
            info = mc.get("info", "Sin eventos high-impact registrados.")
            sections.append(f"  {info}")

    return "\n".join(sections)


def build_full_prompt(data: dict, prompt_template: str, template_path: str = "",
                      feedback: str = "",
                      now_utc: datetime | None = None) -> str:
    """
    Construye el prompt final combinando:
    1. Instrucción del sistema
    2. Datos recolectados como contexto
    3. Template del briefing
    4. Feedback de rendimiento medido (opcional, al final para que pese)
    """

    data_context = format_data_context(data)

    today = _format_prompt_date(now_utc)

    try:
        from config import PROMPT_VERSION
    except Exception:
        PROMPT_VERSION = "unknown"

    # Detectar si es el Prompt Maestro (.md) para no duplicar esquema JSON.
    # El contrato JSON viaja dentro del propio .md (anexo técnico v2.0).
    is_maestro = (
        "Prompt Maestro" in template_path
        or "DAILY MARKET INTELLIGENCE" in template_path.upper()
        or template_path.endswith(".md")
    )

    full_prompt = f"""Fecha: {today}
Versión prompt: {PROMPT_VERSION}

## DATOS DE MERCADO (base — no inventes precios)

{data_context}

## INSTRUCCIONES DEL BRIEFING

{prompt_template}"""

    if not is_maestro:
        full_prompt += f"""

═══════════════════════════════════════════════════════════════════════
## ESQUEMA JSON OBLIGATORIO (sección 9 del brief)
═══════════════════════════════════════════════════════════════════════

REGLA CRÍTICA: el bloque ```json``` debe aparecer SIEMPRE, ANTES del cierre
narrativo (sección 10). Si te estás quedando sin presupuesto de tokens en
cualquier sección anterior, RECORTA esa sección — NUNCA omitas este bloque.
El logbook que mide tu hit rate depende de él.

Estructura exacta (sin texto adicional dentro del bloque, sin coma final):

```json
{{
  "fecha": "YYYY-MM-DD",
  "prompt_version": "{PROMPT_VERSION}",
  "ai_model": "gemini",
  "sesgo_global": "Alcista|Bajista|Neutral",
  "mercado_lider": "BTC|Nasdaq|SP500|Gold|Oil|DXY|VIX|Mixto",
  "principales": {{
    "BTC":    {{ "sesgo": "Alcista|Bajista|Neutral", "precio_referencia": 0, "soporte": 0, "resistencia": 0, "invalidacion": 0, "setup": "continuacion|reversion|sweep|none" }},
    "SP500":  {{ "sesgo": "...", "precio_referencia": 0, "soporte": 0, "resistencia": 0, "invalidacion": 0, "setup": "..." }},
    "NASDAQ": {{ "sesgo": "...", "precio_referencia": 0, "soporte": 0, "resistencia": 0, "invalidacion": 0, "setup": "..." }},
    "GOLD":   {{ "sesgo": "...", "precio_referencia": 0, "soporte": 0, "resistencia": 0, "invalidacion": 0, "setup": "..." }},
    "OIL":    {{ "sesgo": "...", "precio_referencia": 0, "soporte": 0, "resistencia": 0, "invalidacion": 0, "setup": "..." }}
  }},
  "macro_context": {{
    "DXY":    {{ "sesgo": "...", "nivel": 0 }},
    "VIX":    {{ "sesgo": "...", "nivel": 0 }},
    "US10Y":  {{ "sesgo": "...", "nivel": 0 }}
  }}
}}
```

Reglas:
- Precios coinciden con datos pre-calculados (±0.5%).
- Si un activo no tiene visibilidad clara, `"sesgo": "Neutral"` + `"setup": "none"`.
- `principales` SIEMPRE incluye las 5 claves (BTC, SP500, NASDAQ, GOLD, OIL).
- `macro_context.nivel` es el precio/nivel actual del activo (DXY nominal, VIX nominal, US10Y yield %).
- DESPUÉS del JSON ve la sección 11 (cierre, 1 frase) y termina.

═══════════════════════════════════════════════════════════════════════
## PRESUPUESTO DE TOKENS
═══════════════════════════════════════════════════════════════════════

Output objetivo total: 5500-7500 tokens (~22-30K caracteres). Distribución:

| Sección              | Tokens objetivo |
|----------------------|-----------------|
| 1. Header            | 30              |
| 2. Resumen Ejecutivo | 250             |
| 3. Bias Dashboard    | 700 (12 filas)  |
| 4. Contexto Macro    | 400 (FRED + VIX TS + Sectores + DXY + curva) |
| 5. Top 5 Principales | 2500 (5 × 500 c/u FIJOS: BTC, SP500, NASDAQ, GOLD, OIL) |
| 6. Intermarket Flash | 200             |
| 7. Catalizadores 24h | 500             |
| 8. Plan Operativo    | 700 (5-6 setups con R:R/tamaño/probabilidad) |
| 9. Riesgos / NO-trade| 350 (5-6 bullets) |
| 10. JSON estructurado| 400             |
| 11. Cierre           | 30              |

Si en cualquier punto sientes que te aproximas al límite de output,
recorta secciones 6-7 y 9 antes que TOP 5 (5) o JSON (10).

IMPORTANTE: incluye `**Versión prompt:** {PROMPT_VERSION}` en el header
justo después de `**IA de analisis:**`.

Web search: usar SOLO si la sección "EVENTOS MACRO HOY" está vacía o para
confirmar máx 1-2 titulares relevantes. NO buscar análisis técnico (ya lo
tienes pre-calculado).

Español, Markdown limpio."""

    if feedback:
        full_prompt += f"""

═══════════════════════════════════════════════════════════════════════
## FEEDBACK MEDIDO DEL SISTEMA (observaciones empíricas; no reglas duras)
═══════════════════════════════════════════════════════════════════════

{feedback}

Instrucciones sobre el feedback:
- Las métricas con muestra insuficiente (n<30) o IC95 amplio son evidencia
  débil: no las conviertas en reglas fijas.
- Si hay calibración con n>=30 e intervalo de Wilson informado, ajusta tus
  `probability` de forma coherente con ese rango observado; si no hay muestra
  suficiente, no asumas una tasa de acierto concreta.
- Usa las observaciones empíricas con n>=30 como contexto, pero no las apliques
  como reglas automáticas cuando la muestra sea pequeña o el intervalo amplio.
- Si no hay evidencia suficiente, prefiere prudencia / NO TRADE y dilo."""

    return full_prompt


_SYSTEM_PROMPT_LEGACY = """Eres Head of Trading + Quant Analyst de un hedge fund global.
Tu output es un INFORME PRE-MARKET para un trader profesional que ya
conoce los conceptos: NO expliques qué es RSI ni qué significa risk-on.

REGLAS:
- Datos pre-calculados son fuente primaria. NO inventes EMAs ni niveles.
- Niveles citados deben coincidir ±0.5% con los datos pre-calculados.
- Pensamiento probabilístico, no certezas. Probabilidades explícitas en
  los escenarios.
- Lenguaje denso y operativo. Cada frase debe agregar edge o acción.
- Si la data es ambigua o el bias_score está entre -25 y +25, declara
  "no hay edge claro" para ese activo. No fuerces sesgo.
- Cobertura: BTC, ETH, SOL, SP500, Nasdaq, Gold, Oil, DXY, VIX.
- Respeta el presupuesto de tokens por sección del template.
- El bloque ```json``` (sección 9) es OBLIGATORIO siempre, antes del cierre.
- Si te falta un dato, omite la línea — NO escribas "[DATA NO DISPONIBLE]"
  como relleno.
- Markdown limpio, español. Emojis SOLO 🟢🔴🟡⚠ y solo cuando aportan info."""


def get_system_prompt(template_path: str = "") -> str:
    """System prompt para el LLM — v2.0 por defecto, legacy para A/B."""
    name = (template_path or "").lower()
    if template_path and not (
        "daily market intelligence" in name
        or "trading opportunities" in name
    ):
        return _SYSTEM_PROMPT_LEGACY
    return """Eres un equipo de analistas financieros, macro, cuantitativos y
traders institucionales. Tu output es un INFORME DIARIO DE INTELIGENCIA
DE MERCADOS Y TRADING para un trader profesional que ya conoce los
conceptos: NO expliques qué es RSI, BOS ni risk-on.

REGLAS:
- Datos pre-calculados del contexto son la fuente primaria. NO inventes
  precios, EMAs, RSI, niveles, funding, OI, noticias ni URLs.
- Niveles citados deben coincidir ±0.5% con los datos pre-calculados.
- Si un dato no está disponible, escribe "Dato no disponible" o usa null
  en el JSON. Nunca rellenes con estimaciones silenciosas.
- La búsqueda web se permite SOLO para noticias, calendario y cotizaciones
  puntuales que falten; prohibido usarla para inventar niveles técnicos.
- Pensamiento probabilístico y escenarios condicionales, no certezas.
  No presentes una entrada como activa si su condición no se cumplió.
- Prioriza la calidad sobre la cantidad: si no hay edge, di
  "NO HAY OPORTUNIDAD DEL DÍA. NO OPERAR TAMBIÉN ES UNA DECISIÓN."
- Cobertura: BTC, ETH, SOL, XRP, SP500, Nasdaq, Dow, Gold, Silver, WTI,
  Brent, DXY, VIX, US2Y, US10Y.
- Sigue el orden exacto de las 14 secciones del prompt maestro.
- El bloque ```json``` del anexo técnico v2.0 es OBLIGATORIO siempre,
  al final, después de la sección 14. Es el contrato del logbook.
- Markdown limpio, español. Emojis SOLO 🟢🔴🟡⚠ y solo cuando aportan info."""
