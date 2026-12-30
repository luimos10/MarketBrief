"""
╔══════════════════════════════════════════════════════╗
║         LOGBOOK — Tracking de calls del brief         ║
║  Extrae el bloque JSON del brief y lo persiste       ║
║  en output/calls.jsonl (una línea por call).          ║
║  Permite medir hit rate, A/B testing de prompts.     ║
╚══════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone

from modules.bias_engine import bias_detail
from modules.session import session_slug

logger = logging.getLogger("MarketBrief")

SCHEMA_VERSION = 3  # logbook row schema (contrato JSON v2.0 del prompt)


# ═══════════════════════════════════════════════════════
# EXTRACCIÓN DEL BLOQUE JSON
# ═══════════════════════════════════════════════════════

_JSON_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def extract_json_block(brief_text: str) -> dict | None:
    """
    Busca un bloque ```json ... ``` en el brief y lo parsea.
    Retorna None si no se encuentra o no parsea.
    """
    matches = _JSON_RE.findall(brief_text)
    if not matches:
        return None
    # Tomar el último bloque (la salida estructurada va al final)
    raw = matches[-1].strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.warning(f"[logbook] JSON block no parsea: {e}")
        return None


def strip_json_block_from_md(brief_text: str) -> str:
    """
    Quita el bloque ```json``` del Markdown final que se entrega al usuario.
    Lo dejamos solo en el logbook + en el JSON sidecar.
    """
    text = _JSON_RE.sub("", brief_text)
    # Si el LLM tituló el contrato como sección ("## 12. ANEXO TÉCNICO...")
    # y el bloque era lo único que colgaba de ella, eliminar el encabezado
    # vacío para no dejar una sección fantasma en el informe.
    text = re.sub(
        r"\n#{1,3}\s*(?:\d+\.\s*)?ANEXO\s+T[EÉ]CNICO[^\n]*\s*$",
        "", text, flags=re.IGNORECASE)
    return text.rstrip() + "\n"


# ═══════════════════════════════════════════════════════
# PERSISTENCIA
# ═══════════════════════════════════════════════════════

def append_call(
    output_dir: str,
    structured: dict,
    *,
    market_snapshot: dict,
    metadata: dict,
    synthetic: bool = False,
    features: dict | None = None,
    shadow_signal: dict | None = None,
    shadow_structure: dict | None = None,
    now_utc: datetime | None = None,
) -> str:
    """
    Agrega una entrada al logbook `output/calls.jsonl`.

    Args:
        structured: el dict parseado del bloque JSON del LLM (o sintético).
        market_snapshot: precios y bias_scores al momento del brief
            (sirve como ground truth para luego evaluar el call).
        metadata: ai_label, prompt_version, etc.
        synthetic: si True, el JSON fue sintetizado por brief.py porque
            el LLM no lo produjo (fallback). Se marca en el logbook para
            poder filtrar/comparar luego.
        features: vector compacto por activo al momento del call
            (indicadores + geometría de niveles) para análisis posterior.
        shadow_signal: señal multi-TF en modo sombra (aditiva, solo
            observación; no interviene en prompt ni decisión).
        shadow_structure: estructura SMC/ICT determinista de BTCUSDT en
            modo sombra (aditiva, solo observación; no interviene en
            prompt ni decisión).
        now_utc: instante fijo de la corrida (sesión fijada al inicio).
    """
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "calls.jsonl")

    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    try:
        from modules.indicators import INDICATORS_VERSION
    except Exception:
        INDICATORS_VERSION = "unknown"
    try:
        from modules.bias_engine import BIAS_VERSION
    except Exception:
        BIAS_VERSION = "unknown"
    try:
        from modules.decision_engine import DECISION_ENGINE_VERSION
    except Exception:
        DECISION_ENGINE_VERSION = "unknown"
    entry = {
        "call_id": uuid.uuid4().hex[:16],
        "schema_version": SCHEMA_VERSION,
        "timestamp": now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "session": session_slug(now),
        "ai_label": metadata.get("ai_label"),
        "prompt_version": metadata.get("prompt_version"),
        "prompt_schema_version": metadata.get("prompt_schema_version"),
        "indicator_version": metadata.get(
            "indicator_version", INDICATORS_VERSION),
        "bias_version": metadata.get("bias_version", BIAS_VERSION),
        "decision_engine_version": metadata.get(
            "decision_engine_version", DECISION_ENGINE_VERSION),
        "versions": {
            "indicators": metadata.get("indicator_version", INDICATORS_VERSION),
            "bias_engine": metadata.get("bias_version", BIAS_VERSION),
            "decision_engine": metadata.get(
                "decision_engine_version", DECISION_ENGINE_VERSION),
            "prompt": metadata.get("prompt_version"),
            "prompt_schema": metadata.get("prompt_schema_version"),
        },
        "structured": structured,
        "snapshot": market_snapshot,
        "features": features or {},
        "synthetic": synthetic,
        "evaluated": False,  # se actualiza con evaluate_calls.py
    }
    if shadow_signal is not None:
        entry["shadow_signal"] = shadow_signal
    if shadow_structure is not None:
        entry["shadow_structure"] = shadow_structure
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")
    return path


# ═══════════════════════════════════════════════════════
# FALLBACK SINTÉTICO
# ═══════════════════════════════════════════════════════

# Mapeo de claves internas (como aparecen en bias_scores) a las claves del
# esquema JSON estructurado del brief.
_ASSET_KEY_MAP = {
    "BTCUSDT":           "BTC",
    "ETHUSDT":           "ETH",
    "SOLUSDT":           "SOL",
    "S&P 500 (ES)":      "SP500",
    "Nasdaq 100 (NQ)":   "NASDAQ",
    "Gold (XAUUSD)":     "GOLD",
    "Silver (XAGUSD)":   "SILVER",
    "Crude Oil (WTI)":   "OIL",
    "DXY":               "DXY",
    "VIX":               "VIX",
    "US10Y":             "US10Y",
    "US02Y":             "US02Y",
    # Activos extendidos v2.0 (sin feed propio en el pipeline; el prompt
    # puede marcarlos como "Dato no disponible").
    "XRPUSDT":           "XRP",
    "Brent (BZ)":        "BRENT",
    "Dow Jones (DJI)":   "DOW",
}

# v1.4: separación principales vs macro_context (orden FIJO)
_PRINCIPAL_KEYS = [
    ("BTCUSDT",         "BTC"),
    ("S&P 500 (ES)",    "SP500"),
    ("Nasdaq 100 (NQ)", "NASDAQ"),
    ("Gold (XAUUSD)",   "GOLD"),
    ("Crude Oil (WTI)", "OIL"),
]
_MACRO_CONTEXT_KEYS = [
    ("DXY",   "DXY"),
    ("VIX",   "VIX"),
    ("US10Y", "US10Y"),
]


def _label_to_sesgo(label: str) -> str:
    """Convierte el label cualitativo del bias engine al campo `sesgo` JSON."""
    if not label:
        return "Neutral"
    lo = label.lower()
    if "alcista" in lo:
        return "Alcista"
    if "bajista" in lo:
        return "Bajista"
    return "Neutral"


# ═══════════════════════════════════════════════════════
# NORMALIZACIÓN AL ESQUEMA RICO (Prompt Maestro .md)
# ═══════════════════════════════════════════════════════

# Claves JSON (alias) por tier. Tier P = principales, M = macro context,
# W = watchlist, E = extendidos v2.0. Se usan para ordenar/etiquetar en
# el dashboard/eval.
_ASSET_TIER = {
    "BTC": "P", "SP500": "P", "NASDAQ": "P", "GOLD": "P", "OIL": "P",
    "DXY": "M", "VIX": "M", "US10Y": "M", "US02Y": "M",
    "ETH": "W", "SOL": "W", "SILVER": "W",
    "XRP": "E", "BRENT": "E", "DOW": "E",
}

# Alias legacy -> nombre de ticker interno (snapshot) para evaluación.
_LEGACY_TO_INTERNAL = {
    "BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT",
    "SP500": "S&P 500 (ES)", "NASDAQ": "Nasdaq 100 (NQ)",
    "GOLD": "Gold (XAUUSD)", "SILVER": "Silver (XAGUSD)",
    "OIL": "Crude Oil (WTI)", "DXY": "DXY", "VIX": "VIX",
    "US10Y": "US10Y", "US02Y": "US02Y",
    "XRP": "XRPUSDT", "BRENT": "Brent (BZ)", "DOW": "Dow Jones (DJI)",
}

# Orden canónico de las 15 claves del contrato v2.0. El dashboard y el
# evaluador lo usan para completar/ordenar activos aunque el LLM omita uno.
CANONICAL_ASSETS = (
    "BTC", "SP500", "NASDAQ", "GOLD", "OIL", "DXY", "VIX", "US10Y",
    "ETH", "SOL", "SILVER", "US02Y", "XRP", "BRENT", "DOW",
)

_SCORE_QUALITY_BANDS = (
    (85, "A+"),
    (75, "A"),
    (70, "B"),
    (60, "C"),
)


def quality_from_score(score) -> str:
    """Clasificación canónica del setup score 0-100."""
    try:
        s = float(score)
    except (TypeError, ValueError):
        return "NO TRADE"
    for floor, label in _SCORE_QUALITY_BANDS:
        if s >= floor:
            return label
    return "NO TRADE"


def _to_num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def setup_quality_label(score) -> str:
    """Etiqueta Alta/Media/Baja que usa `best_setup.quality` en el contrato v2.0."""
    s = _to_num(score)
    if s is None:
        return ""
    if s >= 85:
        return "Alta"
    if s >= 70:
        return "Media"
    return "Baja"


def _first_num(*values):
    for v in values:
        n = _to_num(v)
        if n is not None:
            return n
    return None


def normalize_asset_entry(alias: str, d: dict) -> dict:
    """Normaliza un activo individual al contrato v2.0.

    Acepta tanto el esquema rico v1.5 (bias/confidence/signal_quality) como
    el v2.0 (setup_score/entry_low/entry_high/condition) y aliases legacy
    (sesgo, precio_referencia, invalidacion, setup).
    """
    if not isinstance(d, dict):
        d = {}

    setup_score = _first_num(d.get("setup_score"), d.get("score"))
    confidence = _first_num(d.get("confidence"), setup_score)
    bias = d.get("bias")
    if bias is None:
        bias = d.get("sesgo")
    if isinstance(bias, str):
        b = bias.strip().lower()
        if "alcista" in b or b in ("bull", "bullish"):
            bias = 50
        elif "bajista" in b or b in ("bear", "bearish"):
            bias = -50
        elif "neutral" in b:
            bias = 0

    entry = _first_num(d.get("entry"), d.get("soporte"))
    entry_low = _first_num(d.get("entry_low"))
    entry_high = _first_num(d.get("entry_high"))
    if entry is None and entry_low is not None and entry_high is not None:
        entry = round((entry_low + entry_high) / 2, 8)

    quality = d.get("signal_quality") or d.get("quality") or ""
    if not quality and setup_score is not None:
        quality = quality_from_score(setup_score)

    entry_dict = {
        "tier": d.get("tier") or _ASSET_TIER.get(alias, "W"),
        "data_available": d.get("data_available", True),
        "price": _first_num(
            d.get("price"), d.get("precio_referencia"), d.get("nivel")),
        "change_pct": _to_num(d.get("change_pct")),
        "direction": d.get("direction", ""),
        "bias": bias,
        "setup_score": setup_score,
        "confidence": confidence,
        "signal_quality": quality,
        "decision": d.get("decision"),
        "timeframe": d.get("timeframe", ""),
        "w1": d.get("w1", ""),
        "d1": d.get("d1", ""),
        "h4": d.get("h4", ""),
        "h1": d.get("h1", ""),
        "m15": d.get("m15", ""),
        "entry": entry,
        "entry_low": entry_low,
        "entry_high": entry_high,
        "condition": d.get("condition", ""),
        "stop": _first_num(d.get("stop"), d.get("sl"), d.get("invalidacion")),
        "tp1": _to_num(d.get("tp1")),
        "tp2": _to_num(d.get("tp2")),
        "rr": _to_num(d.get("rr")),
        "probability": _to_num(d.get("probability")),
        "ev_r": _to_num(d.get("ev_r")),
    }

    # Preservar campos legacy/extra por compatibilidad con el dashboard.
    for legacy_key in ("soporte", "resistencia", "invalidacion", "setup",
                       "_synthetic_source", "precio_referencia", "score"):
        if legacy_key in d and legacy_key not in entry_dict:
            entry_dict[legacy_key] = d[legacy_key]
    return entry_dict


def _empty_asset_entry(alias: str) -> dict:
    """Placeholder del contrato v2.0 para un activo sin datos."""
    entry = normalize_asset_entry(
        alias, {"data_available": False, "decision": "NO TRADE"})
    entry["signal_quality"] = "NO TRADE"
    return entry


def _decision_from(setup: str | None, bias: str | None = None) -> str:
    """Deriva la decisión operativa desde el setup legacy y el sesgo.

    `continuacion` opera a favor del sesgo; `reversion`, en contra. Sin sesgo
    direccional no hay trade: devolvemos WAIT en vez de asumir LONG.
    """
    s = (setup or "").strip().lower()
    if not s or s in ("none", "wait", "no trade", "no_trade"):
        return "WAIT"

    direction = _bias_to_sign(bias)
    if direction == 0:
        return "WAIT"

    if s in ("continuacion", "continuation", "breakout", "sweep"):
        return "LONG" if direction > 0 else "SHORT"
    if s in ("reversion", "reversión", "reversal"):
        return "SHORT" if direction > 0 else "LONG"
    return "WAIT"


def _bias_to_sign(bias) -> int:
    """+1 alcista, -1 bajista, 0 neutral/desconocido (acepta rich y legacy)."""
    if bias is None or isinstance(bias, bool):
        return 0
    if isinstance(bias, (int, float)):
        return 1 if bias > 0 else (-1 if bias < 0 else 0)
    b = str(bias).strip().lower()
    if b in ("alcista", "bull", "long", "a", "buy"):
        return 1
    if b in ("bajista", "bear", "short", "b", "sell"):
        return -1
    return 0


def normalize_structured(structured: dict | None) -> dict | None:
    """
    Convierte cualquier esquema del logbook al esquema RICO canónico
    (el del Prompt Maestro .md): {report, regime, aggregate, assets, ...}.

    Acepta:
      - Ricoh (nuevo): structured["assets"]  → se devuelve enriquecido.
      - Legacy v1.4: structured["principales"] + ["macro_context"], o
        v1.3: structured["activos"].
    Retorna None si no hay nada que normalizar (structured vacío).
    """
    if not structured:
        return None

    def _report_from(src: dict) -> dict:
        report = src.get("report")
        report = dict(report) if isinstance(report, dict) else {}
        report.setdefault("date", src.get("fecha", ""))
        report.setdefault("market_bias", src.get("sesgo_global", ""))
        report.setdefault("market_leader", src.get("mercado_lider", ""))
        report.setdefault("model", src.get("ai_model", ""))
        report.setdefault("prompt_version", src.get("prompt_version", ""))
        report.setdefault("analysis_time", src.get("analysis_time", ""))
        report.setdefault("timezone", src.get("timezone", ""))
        report.setdefault("environment", src.get("environment", ""))
        return report

    if structured.get("assets"):
        rich = dict(structured)
        rich["report"] = _report_from(structured)
        rich["assets"] = {
            alias: normalize_asset_entry(alias, d)
            for alias, d in structured["assets"].items()
        }
        # El contrato v2.0 exige las 15 claves. Si el LLM omitió alguna,
        # se marca como no disponible en vez de inventar análisis.
        pv = str(rich["report"].get("prompt_version")
                 or structured.get("prompt_version") or "")
        if pv.startswith("v2"):
            for alias in CANONICAL_ASSETS:
                if alias not in rich["assets"]:
                    rich["assets"][alias] = _empty_asset_entry(alias)
        rich.setdefault("scoring", structured.get("scoring"))
        rich.setdefault("top_news", structured.get("top_news", []))
        rich.setdefault("macro", structured.get("macro", {}))
        rich["_schema"] = "rich"
        return rich

    source = (structured.get("principales") or structured.get("activos") or {})
    if not source:
        return None

    assets = {}
    for alias, d in source.items():
        if not isinstance(d, dict):
            continue
        entry = normalize_asset_entry(alias, d)
        if not entry.get("decision"):
            entry["decision"] = _decision_from(d.get("setup"), d.get("sesgo"))
        # Preservar campos legacy por compatibilidad con el dashboard.
        for legacy_key in ("soporte", "resistencia", "invalidacion", "setup",
                           "_synthetic_source", "precio_referencia"):
            if legacy_key in d:
                entry[legacy_key] = d[legacy_key]
        assets[alias] = entry

    # Macro context legacy suelta -> pasa como assets tier M.
    for alias, d in (structured.get("macro_context") or {}).items():
        if not isinstance(d, dict) or alias in assets:
            continue
        entry = normalize_asset_entry(alias, d)
        if not entry.get("decision"):
            entry["decision"] = "WAIT"
        assets[alias] = entry

    return {
        "report": _report_from(structured),
        "regime": structured.get("regime") if structured.get("regime") else None,
        "aggregate": structured.get("aggregate"),
        "assets": assets,
        "scoring": structured.get("scoring"),
        "top_news": structured.get("top_news", []),
        "macro": structured.get("macro", {}),
        "intermarket": structured.get("intermarket"),
        "catalysts": structured.get("catalysts", []),
        "risks": structured.get("risks", []),
        "best_setup": structured.get("best_setup"),
        "no_trade_conditions": structured.get("no_trade_conditions", []),
        "_schema": "rich",
        "_note": structured.get("_note", ""),
    }


def _bias_to_entry(b: dict | None, precio: float) -> dict:
    """Crea una entrada del contrato v2.0 desde un bias engine."""
    sesgo = _label_to_sesgo(b.get("label", "")) if b else "Neutral"
    bias_num = b.get("score") if isinstance(b, dict) else None
    return {
        "tier": "P", "data_available": True, "price": precio,
        "change_pct": None, "direction": sesgo,
        "bias": bias_num if bias_num is not None else sesgo,
        "setup_score": None, "confidence": None,
        "signal_quality": "", "decision": "WAIT",
        "timeframe": "", "w1": "", "d1": "", "h4": "", "h1": "", "m15": "",
        "entry": None, "entry_low": None, "entry_high": None, "condition": "",
        "stop": None, "tp1": None, "tp2": None,
        "rr": None, "probability": None, "ev_r": None,
        "_synthetic_source": "bias_engine",
    }


def build_synthetic_structured(market_data: dict, prompt_version: str,
                               ai_model: str,
                               now_utc: datetime | None = None) -> dict:
    """
    Sintetiza un JSON mínimo cuando el LLM no produjo el bloque ```json```.
    Usa los bias_scores y precios snapshot que ya tenemos calculados.
    El logbook nunca queda vacío aunque el LLM falle el formato.

    Schema v1.4: { principales: {BTC,SP500,NASDAQ,GOLD,OIL},
                   macro_context: {DXY,VIX,US10Y} }
    """
    snapshot = build_market_snapshot(market_data)
    prices = snapshot.get("prices", {})
    bias_root = market_data.get("bias_scores", {})

    def _bias_for(internal_key: str):
        for cat in ("crypto", "traditional"):
            b = (bias_root.get(cat) or {}).get(internal_key)
            if b:
                return b
        return None

    def _price_for(internal_key: str) -> float:
        v = prices.get(internal_key)
        try:
            return float(v) if v is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    # Sesgo global: promedio de las 5 principales (no contar watchlist/macro)
    principal_scores = []
    for internal_key, _ in _PRINCIPAL_KEYS:
        b = _bias_for(internal_key)
        if b and "score" in b:
            principal_scores.append(int(b["score"]))

    if principal_scores:
        avg = sum(principal_scores) / len(principal_scores)
        if avg >= 25:
            sesgo_global = "Alcista"
        elif avg <= -25:
            sesgo_global = "Bajista"
        else:
            sesgo_global = "Neutral"
    else:
        sesgo_global = "Neutral"

    # Líder: el principal con mayor |score|
    leader = None
    for internal_key, json_key in _PRINCIPAL_KEYS:
        b = _bias_for(internal_key)
        if b and "score" in b:
            if leader is None or abs(int(b["score"])) > abs(leader[1]):
                leader = (json_key, int(b["score"]))
    mercado_lider = leader[0] if leader else "Mixto"

    # Todos los activos con bias calculado (principales + macro + watchlist)
    assets = {}
    asset_aliases = list(_PRINCIPAL_KEYS) + list(_MACRO_CONTEXT_KEYS)
    for internal_key, json_key in [
        ("ETHUSDT", "ETH"), ("SOLUSDT", "SOL"),
        ("Silver (XAGUSD)", "SILVER"),
    ]:
        if (bias_root.get("crypto") or bias_root.get("traditional") or {}).get(internal_key):
            asset_aliases.append((internal_key, json_key))

    for internal_key, json_key in asset_aliases:
        b = _bias_for(internal_key)
        precio = _price_for(internal_key)
        entry = _bias_to_entry(b, precio)
        entry["tier"] = _ASSET_TIER.get(json_key, entry["tier"])
        assets[json_key] = entry

    if str(prompt_version).startswith("v2"):
        for alias in CANONICAL_ASSETS:
            if alias not in assets:
                assets[alias] = _empty_asset_entry(alias)

    from modules.session import session_snapshot

    return {
        "report": {
            "date": session_snapshot(now_utc).get("date").isoformat(),
            "analysis_time": "",
            "timezone": "America/New_York",
            "market_bias": sesgo_global,
            "market_leader": mercado_lider,
            "environment": "",
            "model": ai_model,
            "prompt_version": prompt_version,
        },
        "regime": None,
        "aggregate": {
            "main_assets_average_bias": None,
            "main_assets_average_score": None,
            "decision": "",
        },
        "assets": assets,
        "scoring": None,
        "top_news": [],
        "macro": {},
        "intermarket": None,
        "catalysts": [],
        "risks": [],
        "best_setup": None,
        "no_trade_conditions": [],
        "_schema": "rich",
        "_note": "JSON sintetizado por brief.py — el LLM no produjo el bloque estructurado",
    }


def save_json_sidecar(output_dir: str, structured: dict,
                      session: str | None = None,
                      now_utc: datetime | None = None) -> str:
    """Guarda el JSON estructurado con fecha y sesión (no se sobrescribe)."""
    from modules.session import dated_name

    os.makedirs(output_dir, exist_ok=True)
    fname = dated_name("brief", "json", now_utc=now_utc)
    path = os.path.join(output_dir, fname)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(structured, f, indent=2, default=str, ensure_ascii=False)
    return path


# ═══════════════════════════════════════════════════════
# SNAPSHOT EXTRACTOR
# ═══════════════════════════════════════════════════════

def build_market_snapshot(market_data: dict) -> dict:
    """
    Extrae un snapshot compacto de precios + bias scores actuales y su
    detalle trazable (`bias_detail`), para usar como ground truth en la
    evaluación posterior y en el estudio de sensibilidad V2c.
    """
    snap = {
        "timestamp": market_data.get("timestamp"),
        "prices": {},
        "instruments": {},
        "sources": {},
        "bias": {},
        "bias_detail": {},
    }

    def _to_float(v):
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    # Precios crypto (+ instrumento/fuente para detectar mezcla spot/perp)
    for symbol_raw, sym_data in market_data.get("crypto_derivatives", {}).items():
        if isinstance(sym_data, dict) and "precio" in sym_data:
            snap["prices"][symbol_raw] = _to_float(sym_data.get("precio"))
            fallback = str(sym_data.get("_fallback_source") or "")
            source = (
                sym_data.get("_fallback_source")
                or sym_data.get("_futures_source")
                or sym_data.get("_ohlcv_source")
                or "binance_futures"
            )
            snap["instruments"][symbol_raw] = (
                "spot" if "spot" in fallback.lower() else "perp"
            )
            snap["sources"][symbol_raw] = str(source)

    # Precios tradicionales
    for name, vals in market_data.get("traditional_markets", {}).items():
        if isinstance(vals, dict) and "precio_actual" in vals:
            snap["prices"][name] = _to_float(vals.get("precio_actual"))

    # Bias scores + detalle trazable (componentes, pesos, ADX, faltantes)
    bs = market_data.get("bias_scores", {})
    for category, items in bs.items():
        for asset, b in items.items():
            if isinstance(b, dict) and "score" in b:
                snap["bias"][asset] = int(b["score"])
                detail = bias_detail(b)
                if detail:
                    snap["bias_detail"][asset] = detail

    return snap


# ═══════════════════════════════════════════════════════
# FEATURES POR CALL (aprendizaje posterior)
# ═══════════════════════════════════════════════════════

# alias del esquema rico -> (categoría, clave interna en indicators/bias_scores)
_FEATURE_INTERNAL = {
    "BTC":    ("crypto",      "BTCUSDT"),
    "ETH":    ("crypto",      "ETHUSDT"),
    "SOL":    ("crypto",      "SOLUSDT"),
    "SP500":  ("traditional", "S&P 500 (ES)"),
    "NASDAQ": ("traditional", "Nasdaq 100 (NQ)"),
    "GOLD":   ("traditional", "Gold (XAUUSD)"),
    "SILVER": ("traditional", "Silver (XAGUSD)"),
    "OIL":    ("traditional", "Crude Oil (WTI)"),
    "DXY":    ("traditional", "DXY"),
    "VIX":    ("traditional", "VIX"),
    "US10Y":  ("traditional", "US10Y"),
    "US02Y":  ("traditional", "US02Y"),
}

_FEATURE_IND_KEYS = (
    "rsi14", "atr14_pct", "vol_realized_30d_pct", "max_drawdown_30d_pct",
    "z_score_30d", "ema_alignment", "adx14", "trend_strength",
    "macd_state", "bb_percent", "price_vs_ema200_pct",
)


def build_feature_snapshot(market_data: dict, structured: dict | None) -> dict:
    """Vector compacto por activo para aprendizaje: indicadores pre-calculados
    al momento del call + geometría de los niveles propuestos + `bias_detail`
    trazable (componentes/pesos/faltantes/ADX del motor de bias).

    Se guarda en la entrada del logbook (`features`) y el evaluador copia
    las claves escalares a las filas de resultado para analizar qué
    condiciones tienen edge.
    """
    ind = market_data.get("indicators") or {}
    ind_crypto = ind.get("crypto") or {}
    ind_trad = ind.get("traditional") or {}
    bias_root = market_data.get("bias_scores") or {}
    assets = (structured or {}).get("assets") or {}

    def _flt(v):
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    features: dict[str, dict] = {}
    for alias, d in assets.items():
        if not isinstance(d, dict):
            continue
        cat, internal = _FEATURE_INTERNAL.get(alias, (None, None))
        f: dict = {}

        ind_dict = None
        if cat == "crypto":
            ind_dict = ind_crypto.get(f"{internal}_1d")
        elif cat == "traditional":
            ind_dict = ind_trad.get(internal)
        if isinstance(ind_dict, dict) and "error" not in ind_dict:
            for k in _FEATURE_IND_KEYS:
                if ind_dict.get(k) is not None:
                    f[k] = ind_dict[k]

        b = (bias_root.get(cat) or {}).get(internal) if cat else None
        if isinstance(b, dict) and "score" in b:
            f["bias_score"] = int(b["score"])
            f["engine_bias_score"] = int(b["score"])
            detail = bias_detail(b)
            if detail:
                f["bias_detail"] = detail
        if d.get("llm_bias") is not None:
            f["llm_bias"] = d.get("llm_bias")
        elif d.get("bias") is not None:
            f["llm_bias"] = d.get("bias")

        entry = _flt(d.get("entry"))
        entry_low = _flt(d.get("entry_low"))
        entry_high = _flt(d.get("entry_high"))
        if entry is None and entry_low is not None and entry_high is not None:
            entry = (entry_low + entry_high) / 2
        stop = _flt(d.get("stop"))
        tp1 = _flt(d.get("tp1"))
        price = _flt(d.get("price"))
        if entry and stop and entry != stop:
            risk_pct = abs(entry - stop) / entry * 100
            f["risk_pct"] = round(risk_pct, 2)
            atr_pct = _flt(f.get("atr14_pct"))
            if atr_pct and atr_pct > 0:
                f["risk_atr"] = round(risk_pct / atr_pct, 2)
            if tp1:
                f["tp1_rr"] = round(abs(tp1 - entry) / abs(entry - stop), 2)
        if entry and price:
            f["entry_vs_price_pct"] = round((entry - price) / price * 100, 2)
        if d.get("decision"):
            f["decision"] = d["decision"]
        if _flt(d.get("probability")) is not None:
            f["probability"] = _flt(d.get("probability"))
        if _flt(d.get("setup_score")) is not None:
            f["setup_score"] = _flt(d.get("setup_score"))
        if d.get("signal_quality"):
            f["signal_quality"] = d["signal_quality"]
        if entry_low is not None and entry_high is not None and entry:
            f["entry_zone_width_pct"] = round(
                (entry_high - entry_low) / entry * 100, 2)
        if d.get("condition"):
            f["condition"] = d["condition"]

        if f:
            features[alias] = f

    return features
