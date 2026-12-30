"""
╔══════════════════════════════════════════════════════╗
║   MARKET BRIEF — MOTOR DE DECISIÓN DETERMINISTA      ║
╚══════════════════════════════════════════════════════╝

El LLM redacta; la aritmética no se delega. Este módulo valida y
recalcula los campos cuantitativos del JSON estructurado antes de
guardarlo en el logbook/sidecar/dashboard:

  - `rr` y `ev_r` a partir de entry/stop/tp1/tp2 (no del LLM).
  - `rr_min_ok` (R:R >= 2:1) y `levels_valid` (geometría coherente).
  - `aggregate.main_assets_average_bias` y `aggregate.decision` desde
    los activos tier P que votan válidamente (datos, niveles, R:R y
    score >= 70).
  - `scoring.total` como suma de las 5 dimensiones; `null` si falta una.
  - `best_setup` solo si califica como oportunidad principal
    (levels_valid, R:R >= 2, score >= 85, scoring completo y sin QC).
  - `report.date` (ISO) y `report.model` (modelo real usado).
  - Marca `levels_valid=False` cuando los niveles son incoherentes
    (p.ej. TP de un LONG por debajo de la entrada).

Devuelve la lista de correcciones aplicadas para trazabilidad.
"""

from __future__ import annotations

from datetime import datetime, timezone

from modules.logbook import quality_from_score, setup_quality_label
from modules.validation import levels_valid, normalize_probability

MAIN_ASSETS = ("BTC", "SP500", "NASDAQ", "GOLD", "OIL")
RR_TOL = 0.05
DECISION_ENGINE_VERSION = "1.2"
# Reglas del Prompt Maestro (secciones 10 y 11):
# - oportunidad principal: score >= 85 y R:R mínimo 2:1
# - activo descartado si score < 70
MIN_RR = 2.0
MIN_VOTE_SCORE = 70.0
MIN_BEST_SCORE = 85.0
SCORING_CAPS = {
    "macro_fundamental": 20.0,
    "structure": 25.0,
    "indicators_volume": 20.0,
    "liquidity_positioning": 15.0,
    "rr_invalidation": 20.0,
}
# Tolerancia para validar el precio cotizado por el LLM contra el snapshot.
SNAPSHOT_PRICE_TOL = 0.005  # ±0.5 %
ASSET_INTERNAL = {
    "BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT",
    "SP500": "S&P 500 (ES)", "NASDAQ": "Nasdaq 100 (NQ)",
    "GOLD": "Gold (XAUUSD)", "SILVER": "Silver (XAGUSD)",
    "OIL": "Crude Oil (WTI)", "DXY": "DXY", "VIX": "VIX",
    "US10Y": "US10Y", "US02Y": "US02Y",
    "XRP": "XRPUSDT", "BRENT": "Brent (BZ)", "DOW": "Dow Jones (DJI)",
}


def _snapshot_price(snapshot: dict | None, name: str) -> float | None:
    """Busca el precio snapshot por alias o por clave interna."""
    if not isinstance(snapshot, dict):
        return None
    prices = snapshot.get("prices") or {}
    if not isinstance(prices, dict):
        return None
    for key in (name, ASSET_INTERNAL.get(name)):
        if key and key in prices:
            val = _f(prices.get(key))
            if val is not None and val > 0:
                return val
    return None


def _snapshot_engine_bias(snapshot: dict | None, name: str):
    if not isinstance(snapshot, dict):
        return None
    bias = snapshot.get("bias") or {}
    if not isinstance(bias, dict):
        return None
    for key in (name, ASSET_INTERNAL.get(name)):
        if key and key in bias:
            val = _f(bias.get(key))
            if val is not None:
                return int(round(val))
    return None


def _validate_price_against_snapshot(d: dict, name: str,
                                      snapshot: dict | None,
                                      corrections: list[str]) -> None:
    """Valida `price` (o `nivel`/`precio_referencia` legacy) vs snapshot ±0.5%."""
    snap_price = _snapshot_price(snapshot, name)
    declared = _f(d.get("price"))
    if declared is None:
        declared = _f(d.get("nivel"))
    if declared is None:
        declared = _f(d.get("precio_referencia"))
    if snap_price is None:
        if declared is not None:
            d["price"] = declared
            d.setdefault("price_source", "llm")
        return
    if declared is None:
        d["price"] = snap_price
        d["price_source"] = "snapshot"
        return
    diff = abs(declared - snap_price) / snap_price
    if diff > SNAPSHOT_PRICE_TOL:
        corrections.append(
            f"{name}: price {declared} → {snap_price} "
            f"({diff * 100:.2f}% vs snapshot > ±0.5%)")
        d["price_llm"] = declared
        d["price"] = snap_price
        d["price_source"] = "snapshot"
    else:
        d["price"] = declared
        d["price_source"] = "llm_validated"


def _separate_bias_fields(d: dict, name: str, snapshot: dict | None) -> None:
    """Conserva el bias del LLM y agrega el del motor (`engine_bias_score`)."""
    if "llm_bias" not in d:
        d["llm_bias"] = d.get("bias")
    engine_bias = _snapshot_engine_bias(snapshot, name)
    if engine_bias is not None:
        d["engine_bias_score"] = engine_bias
    else:
        d.setdefault("engine_bias_score", None)

_DECISION_ALIASES = {
    "LONG": "LONG", "BUY": "LONG", "COMPRA": "LONG",
    "SHORT": "SHORT", "SELL": "SHORT", "VENTA": "SHORT",
    "WAIT": "WAIT", "ESPERAR": "WAIT",
    "NO TRADE": "NO TRADE", "NO_TRADE": "NO TRADE", "NOTRADE": "NO TRADE",
}


def _f(v) -> float | None:
    """Convierte a float; None/bool/strings no numéricos → None."""
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalize_decision(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip().upper().replace("_", " ")
    return _DECISION_ALIASES.get(s)


def _bias_num(v) -> float | None:
    """Bias numérico o etiqueta cualitativa → -1/0/+1 escala."""
    n = _f(v)
    if n is not None:
        return n
    if isinstance(v, str):
        b = v.strip().lower()
        if "alcista" in b or b in ("bull", "bullish"):
            return 1.0
        if "bajista" in b or b in ("bear", "bearish"):
            return -1.0
        if "neutral" in b:
            return 0.0
    return None


def _rr(entry: float, stop: float, tp: float | None) -> float | None:
    risk = abs(entry - stop)
    if risk <= 0 or tp is None:
        return None
    return abs(tp - entry) / risk


def _prob_fraction(v, *, legacy: bool = False) -> float | None:
    pct, _ = normalize_probability(v, legacy=legacy)
    return None if pct is None else pct / 100.0


def _ev_r(p: float | None, rr: float | None) -> float | None:
    if p is None or rr is None:
        return None
    return round(p * rr - (1.0 - p), 2)


def _fix_levels(d: dict, direction: str, label: str,
                corrections: list[str],
                legacy_probability: bool = False) -> None:
    """Recalcula rr/ev_r de un bloque con entry/stop/tp1/tp2 (o sl)."""
    entry = _f(d.get("entry"))
    entry_low = _f(d.get("entry_low"))
    entry_high = _f(d.get("entry_high"))
    if entry is None and entry_low is not None and entry_high is not None:
        entry = (entry_low + entry_high) / 2
        d["entry"] = entry
    stop = _f(d.get("stop") if d.get("stop") is not None else d.get("sl"))
    tp1 = _f(d.get("tp1"))
    tp2 = _f(d.get("tp2"))
    if direction not in ("LONG", "SHORT"):
        return

    if not levels_valid(direction, entry, stop, tp1, tp2):
        if d.get("levels_valid") is not False:
            corrections.append(
                f"{label}: niveles inválidos para {direction} "
                f"(entry={entry}, stop={stop}, tp1={tp1}) — rr/ev_r anulados")
        d["levels_valid"] = False
        d["rr"] = None
        d["rr_min_ok"] = None
        d["ev_r"] = None
        d["ev_r_calibrated"] = False
        return

    d["levels_valid"] = True
    rr1 = _rr(entry, stop, tp1)
    rr2 = _rr(entry, stop, tp2)
    rr_eff = rr1 if rr1 is not None else rr2
    declared = _f(d.get("rr"))
    d["rr_tp1"] = round(rr1, 2) if rr1 is not None else None
    d["rr_tp2"] = round(rr2, 2) if rr2 is not None else None
    if rr_eff is not None:
        if declared is None or abs(declared - rr_eff) > RR_TOL:
            corrections.append(
                f"{label}: rr {declared} → {round(rr_eff, 2)} "
                f"(calculado de entry/stop/tp)")
        d["rr"] = round(rr_eff, 2)
    else:
        if declared is not None:
            corrections.append(
                f"{label}: rr {declared} → null (sin TP1/TP2)")
        d["rr"] = None
    # R:R mínimo 2:1 (Prompt Maestro §11) sobre el rr redondeado mostrado.
    d["rr_min_ok"] = (None if d["rr"] is None
                      else bool(d["rr"] >= MIN_RR))
    raw_p = d.get("probability")
    pct, prob_status = normalize_probability(
        raw_p, legacy=legacy_probability)
    if prob_status == "legacy_fraction_rescaled":
        corrections.append(
            f"{label}: probability {raw_p} → {pct} ({prob_status}; "
            f"fracción legacy rescalada a 0-100)")
        d["probability"] = pct
    elif prob_status in ("ambiguous_fraction", "out_of_range", "invalid"):
        if raw_p is not None:
            corrections.append(
                f"{label}: probability {raw_p} → null ({prob_status})")
        d["probability"] = None
    p = None if pct is None else pct / 100.0
    d["ev_r"] = _ev_r(p, d["rr"])
    # EV teórico (p*rr-(1-p)); sin calibración empírica de probability todavía.
    d["ev_r_calibrated"] = False


def _asset_score(d: dict) -> float | None:
    """Score 0-100 del activo (setup_score o, si falta, confidence)."""
    score = _f(d.get("setup_score"))
    if score is None:
        score = _f(d.get("confidence"))
    return score


def _vote_rejection(d: dict) -> str | None:
    """Motivo por el que un activo no cuenta como voto operable (None = válido).

    Un voto LONG/SHORT exige datos disponibles, niveles geométricamente
    válidos, R:R >= MIN_RR y score >= MIN_VOTE_SCORE.
    """
    dec = normalize_decision(d.get("decision"))
    if dec not in ("LONG", "SHORT"):
        return "sin decisión operativa"
    if d.get("data_available") is False:
        return "data_available=false"
    if d.get("levels_valid") is not True:
        return "niveles inválidos"
    if d.get("rr_min_ok") is not True:
        rr = _f(d.get("rr"))
        if rr is None:
            return "sin R:R calculable"
        return f"R:R {rr:g} < {MIN_RR:g}"
    score = _asset_score(d)
    if score is None:
        return "sin setup_score"
    if score < MIN_VOTE_SCORE:
        return f"setup_score {score:g} < {MIN_VOTE_SCORE:g}"
    return None


def _best_rejection(best: dict, assets: dict) -> str | None:
    """Motivo por el que best_setup no califica como oportunidad principal."""
    asset = best.get("asset")
    if not asset:
        return "sin activo"
    direction = normalize_decision(best.get("direction"))
    if direction not in ("LONG", "SHORT"):
        return "sin dirección operativa"
    ref = assets.get(asset)
    if not isinstance(ref, dict):
        ref = assets.get(str(asset).upper())
    if not isinstance(ref, dict):
        return f"activo {asset} no está en assets"
    ref_dec = normalize_decision(ref.get("decision"))
    if ref_dec != direction:
        return f"dirección {direction} ≠ decisión del activo {ref_dec}"
    if (ref.get("data_available") is False
            or best.get("data_available") is False):
        return "data_available=false"
    if best.get("levels_valid") is not True:
        return "niveles inválidos"
    if best.get("rr_min_ok") is not True:
        rr = _f(best.get("rr"))
        if rr is None:
            return "sin R:R calculable"
        return f"R:R {rr:g} < {MIN_RR:g}"
    score = _f(best.get("setup_score"))
    if score is None:
        score = _f(best.get("score"))
    if score is None:
        score = _f(best.get("confidence"))
    if score is None:
        return "sin setup_score"
    if score < MIN_BEST_SCORE:
        return f"setup_score {score:g} < {MIN_BEST_SCORE:g}"
    return None


def _aggregate(assets: dict, corrections: list[str],
               declared_decision: str | None = None) -> dict:
    biases = []
    scores = []
    longs = shorts = 0
    for name, d in assets.items():
        if not isinstance(d, dict):
            continue
        tier = d.get("tier") or ("P" if name in MAIN_ASSETS else "W")
        if tier != "P":
            continue
        b = _bias_num(d.get("bias"))
        if b is not None:
            biases.append(b)
        score = _asset_score(d)
        if score is not None:
            scores.append(score)
        dec = normalize_decision(d.get("decision"))
        reason = _vote_rejection(d)
        if reason is not None:
            if dec in ("LONG", "SHORT"):
                corrections.append(
                    f"{name}: voto {dec} ignorado en aggregate ({reason})")
            continue
        if dec == "LONG":
            longs += 1
        elif dec == "SHORT":
            shorts += 1

    avg = round(sum(biases) / len(biases), 1) if biases else None
    avg_score = round(sum(scores) / len(scores), 1) if scores else None
    if longs >= 2 and longs > shorts:
        decision = "LONG"
    elif shorts >= 2 and shorts > longs:
        decision = "SHORT"
    elif normalize_decision(declared_decision) == "NO TRADE":
        decision = "NO TRADE"
    else:
        decision = "WAIT"
    return {"main_assets_average_bias": avg,
            "main_assets_average_score": avg_score,
            "decision": decision, "_source": "decision_engine"}


def apply_decision_engine(structured: dict | None, ai_label: str | None = None,
                          prompt_version: str | None = None,
                          now: datetime | None = None,
                          *, snapshot: dict | None = None,
                          data_quality: dict | None = None
                          ) -> tuple[dict | None, list[str]]:
    """Aplica el motor determinista in-place. Devuelve (structured, correcciones).

    `snapshot` (logbook.build_market_snapshot) aporta precios/bias del motor
    para validar `price` ±0.5% y separar `llm_bias` vs `engine_bias_score`.
    `data_quality` (modules.data_quality) fuerza NO TRADE si falta dato crítico.
    """
    if not structured or not isinstance(structured, dict):
        return structured, []
    assets = structured.get("assets")
    if not isinstance(assets, dict):
        return structured, []

    corrections: list[str] = []
    qc_assets = (data_quality or {}).get("assets") or {}
    qc_global_no_trade = bool((data_quality or {}).get("global_no_trade"))
    qc_critical = (data_quality or {}).get("critical_missing") or []
    if isinstance(data_quality, dict) and data_quality:
        structured["data_quality"] = {
            "status": data_quality.get("status"),
            "global_no_trade": qc_global_no_trade,
            "no_trade_reason": data_quality.get("no_trade_reason", ""),
            "critical_missing": qc_critical,
            "issue_codes": [i.get("code") for i in
                            (data_quality.get("issues") or [])
                            if isinstance(i, dict)],
        }

    # ── report: fecha ISO y modelo real ──
    report = structured.get("report")
    if not isinstance(report, dict):
        report = {}
        structured["report"] = report
    report_date = str(report.get("date") or "")
    try:
        datetime.strptime(report_date[:10], "%Y-%m-%d")
        iso_ok = True
    except ValueError:
        iso_ok = False
    if not iso_ok:
        today = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        corrections.append(f"report.date '{report_date}' → '{today}' (ISO)")
        report["date"] = today
    if ai_label and report.get("model") != ai_label:
        corrections.append(
            f"report.model '{report.get('model')}' → '{ai_label}' (modelo real)")
        report["model"] = ai_label
    if prompt_version:
        report["prompt_version"] = prompt_version
    pv_text = str(report.get("prompt_version") or "").strip().lower()
    legacy_probability = pv_text.startswith("v1")

    # ── assets: decisión canónica + rr/ev_r deterministas ──
    for name, d in assets.items():
        if not isinstance(d, dict):
            continue
        raw_dec = d.get("decision")
        dec = normalize_decision(raw_dec)
        if raw_dec is not None and dec != str(raw_dec).strip().upper():
            corrections.append(f"{name}: decision '{raw_dec}' → '{dec}'")
        if dec is not None:
            d["decision"] = dec
        _validate_price_against_snapshot(d, name, snapshot, corrections)
        _separate_bias_fields(d, name, snapshot)
        qa = qc_assets.get(name) if isinstance(qc_assets, dict) else None
        if isinstance(qa, dict):
            d["data_quality_status"] = qa.get("status")
            if qa.get("missing_critical"):
                d["data_available"] = False
                if dec != "NO TRADE":
                    corrections.append(
                        f"{name}: decision {dec or raw_dec} → NO TRADE "
                        f"(QC: falta dato crítico)")
                dec = "NO TRADE"
                d["decision"] = dec
        if qc_global_no_trade and dec in ("LONG", "SHORT"):
            corrections.append(
                f"{name}: decision {dec} → NO TRADE "
                f"(QC: {data_quality.get('no_trade_reason', 'dato crítico')})")
            dec = "NO TRADE"
            d["decision"] = dec
        if d.get("data_available") is False and dec in ("LONG", "SHORT"):
            corrections.append(
                f"{name}: decision {dec} → NO TRADE (data_available=false)")
            dec = "NO TRADE"
            d["decision"] = dec
        _fix_levels(d, dec or "", name, corrections,
                    legacy_probability=legacy_probability)

        # Calidad: setup_score manda en la etiqueta; confidence es una escala
        # 0-100 propia del LLM y se conserva si viene (solo se rellena si falta).
        score = _f(d.get("setup_score"))
        declared_conf = _f(d.get("confidence"))
        if score is None:
            score = declared_conf
        if score is not None:
            score = round(min(max(score, 0.0), 100.0), 1)
            d["setup_score"] = score
            if declared_conf is not None:
                declared_conf = round(
                    min(max(declared_conf, 0.0), 100.0), 1)
                d["confidence"] = declared_conf
            else:
                d["confidence"] = score
            expected = quality_from_score(score)
            if d.get("signal_quality") != expected:
                if d.get("signal_quality"):
                    corrections.append(
                        f"{name}: signal_quality {d['signal_quality']} → "
                        f"{expected} (score {score})")
                d["signal_quality"] = expected

    # ── scoring: suma determinista de las 5 dimensiones (máx. 100) ──
    scoring = structured.get("scoring")
    scoring_incomplete = False
    scoring_total: float | None = None
    if isinstance(scoring, dict):
        vals = {k: _f(scoring.get(k)) for k in SCORING_CAPS}
        for k, cap in SCORING_CAPS.items():
            v = vals[k]
            if v is not None and (v < 0 or v > cap):
                fixed = round(min(max(v, 0.0), cap), 1)
                corrections.append(
                    f"scoring.{k} {v} fuera de rango → {fixed} (0-{cap:g})")
                vals[k] = fixed
                scoring[k] = fixed
        missing = [k for k, v in vals.items() if v is None]
        if missing:
            # Regla 4 del contrato: una dimensión sin puntuar deja total null.
            scoring_incomplete = True
            declared = _f(scoring.get("total"))
            if declared is not None:
                corrections.append(
                    f"scoring.total {declared} → null "
                    f"(faltan dimensiones: {', '.join(missing)})")
            scoring["total"] = None
        else:
            total = round(sum(vals.values()), 1)
            declared = _f(scoring.get("total"))
            if declared is None or abs(declared - total) > 0.5:
                corrections.append(f"scoring.total {declared} → {total} (suma)")
            scoring["total"] = total
            scoring_total = total
    scoring_low = (scoring_total is not None
                   and scoring_total < MIN_BEST_SCORE)

    # ── aggregate determinista ──
    old_agg = structured.get("aggregate") if isinstance(
        structured.get("aggregate"), dict) else {}
    old_avg = _f(old_agg.get("main_assets_average_bias"))
    old_dec = normalize_decision(old_agg.get("decision"))
    new_agg = _aggregate(assets, corrections, old_dec)
    if (old_avg != new_agg["main_assets_average_bias"]
            or old_dec != new_agg["decision"]):
        corrections.append(
            f"aggregate: bias {old_avg}→{new_agg['main_assets_average_bias']}, "
            f"decision {old_dec}→{new_agg['decision']}")
    merged = dict(old_agg)
    merged.update(new_agg)
    structured["aggregate"] = merged

    # ── best_setup: oportunidad principal solo si cumple las reglas ──
    best = structured.get("best_setup")
    if not isinstance(best, dict):
        best = {}
        structured["best_setup"] = best
    if qc_global_no_trade and best:
        corrections.append(
            "best_setup → vacío (QC: falta dato crítico; NO TRADE)")
        best.clear()
    best_asset = best.get("asset") if isinstance(best, dict) else None
    if best_asset:
        qa_best = qc_assets.get(best_asset) if isinstance(qc_assets, dict) else None
        ref_best = assets.get(best_asset)
        if ((isinstance(qa_best, dict) and qa_best.get("missing_critical"))
                or (isinstance(ref_best, dict)
                    and normalize_decision(ref_best.get("decision"))
                    not in ("LONG", "SHORT"))):
            corrections.append(
                f"best_setup {best_asset} → vacío "
                "(activo sin decisión operativa / dato crítico)")
            best.clear()

    def _best_has_setup(b: dict) -> bool:
        return bool(
            b.get("asset")
            and normalize_decision(b.get("direction")) in ("LONG", "SHORT")
            and _f(b.get("entry")) is not None
            and _f(b.get("stop") if b.get("stop") is not None else b.get("sl"))
            is not None
            and _f(b.get("tp1")) is not None
        )

    # Resolver dirección, zona de entrada y alias stop/sl antes de validar.
    raw_dec = best.get("direction")
    dec = normalize_decision(raw_dec)
    if dec is not None:
        best["direction"] = dec
    if _f(best.get("entry")) is None:
        low = _f(best.get("entry_low"))
        high = _f(best.get("entry_high"))
        if low is not None and high is not None:
            best["entry"] = round((low + high) / 2, 8)
    if best.get("stop") is None and best.get("sl") is not None:
        best["stop"] = best["sl"]
    if best.get("sl") is None and best.get("stop") is not None:
        best["sl"] = best["stop"]

    # Niveles deterministas y calidad coherente con el score /100.
    _fix_levels(best, normalize_decision(best.get("direction")) or "",
                "best_setup", corrections,
                legacy_probability=legacy_probability)
    score = _f(best.get("setup_score"))
    if score is None:
        score = _f(best.get("score"))
    if score is None:
        score = _f(best.get("confidence"))
    if score is None and best.get("asset"):
        ref = assets.get(best["asset"]) or assets.get(
            str(best["asset"]).upper())
        if isinstance(ref, dict):
            score = _f(ref.get("setup_score"))
            if score is None:
                score = _f(ref.get("confidence"))
    if score is not None:
        score = round(min(max(score, 0.0), 100.0), 1)
        best["setup_score"] = score
        if _f(best.get("confidence")) is None:
            best["confidence"] = score
        expected_quality = setup_quality_label(score)
        if best.get("quality") != expected_quality:
            if best.get("quality"):
                corrections.append(
                    f"best_setup.quality {best['quality']} → "
                    f"{expected_quality} (score {score})")
            best["quality"] = expected_quality

    # Rechazar la oportunidad principal si es incoherente: niveles, R:R
    # mínimo 2:1, score <85, activo sin decisión operativa o scoring
    # incompleto (regla 4 del contrato: sin dimensión no hay oportunidad).
    if best:
        reason = _best_rejection(best, assets)
        if reason is None and scoring_incomplete:
            reason = "scoring incompleto (falta dimensión)"
        if reason is None and scoring_low:
            reason = f"scoring.total {scoring_total:g} < {MIN_BEST_SCORE:g}"
        if reason is not None:
            corrections.append(
                f"best_setup {best.get('asset') or '?'} → vacío ({reason})")
            best.clear()

    # Fallback determinista: si no hay best_setup válido, usar el mejor
    # activo elegible (mismas reglas: niveles, R:R>=2, score>=85, datos).
    if (not best and not scoring_incomplete and not scoring_low
            and not qc_global_no_trade):
        candidates = []
        for name, d in assets.items():
            if not isinstance(d, dict):
                continue
            if _vote_rejection(d) is not None:
                continue
            score = _asset_score(d)
            if score is None or score < MIN_BEST_SCORE:
                continue
            dec = normalize_decision(d.get("decision"))
            entry = _f(d.get("entry"))
            stop = _f(d.get("stop"))
            tp1 = _f(d.get("tp1"))
            if entry is None or stop is None or tp1 is None:
                continue
            candidates.append((score, name, d, dec))
        if candidates:
            score, name, d, dec = max(candidates, key=lambda x: x[0])
            best.update({
                "asset": name,
                "direction": dec,
                "quality": setup_quality_label(score),
                "setup_score": round(score, 1),
                "confidence": (
                    round(_f(d.get("confidence")), 1)
                    if _f(d.get("confidence")) is not None
                    else round(score, 1)
                ),
                "entry": d.get("entry"),
                "entry_low": d.get("entry_low"),
                "entry_high": d.get("entry_high"),
                "condition": d.get("condition", ""),
                "sl": d.get("stop"),
                "stop": d.get("stop"),
                "tp1": d.get("tp1"),
                "tp2": d.get("tp2"),
                "rr": d.get("rr"),
                "probability": d.get("probability"),
                "ev_r": d.get("ev_r"),
                "invalidation": (
                    f"Stop en {d.get('stop')}" if d.get("stop") is not None else ""
                ),
            })
            corrections.append(
                f"best_setup vacío → {name} {dec} (mejor setup activo)")
            _fix_levels(best, dec, "best_setup", corrections,
                        legacy_probability=legacy_probability)

    # Regla del contrato: sin setup válido no hay oportunidad del día.
    if not _best_has_setup(best):
        if best:
            corrections.append(
                "best_setup → vacío (setup incompleto sin elegibilidad)")
            best.clear()
        merged = dict(structured.get("aggregate") or {})
        if normalize_decision(merged.get("decision")) != "NO TRADE":
            corrections.append(
                f"aggregate.decision {merged.get('decision')} → NO TRADE "
                f"(sin setup activo)")
            merged["decision"] = "NO TRADE"
            structured["aggregate"] = merged
        ntc = structured.get("no_trade_conditions")
        if not isinstance(ntc, list):
            ntc = []
            structured["no_trade_conditions"] = ntc
        phrase = ("NO HAY OPORTUNIDAD DEL DÍA. "
                  "NO OPERAR TAMBIÉN ES UNA DECISIÓN.")
        if not any(phrase in str(x) for x in ntc):
            ntc.append(phrase)

    structured["_decision_engine"] = {
        "corrections": corrections,
        "applied_at": (now or datetime.now(timezone.utc)).isoformat(),
    }
    return structured, corrections
