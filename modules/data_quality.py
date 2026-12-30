"""QC determinista pre-LLM de los datos recolectados.

Comprueba rangos, saltos anómalos, huecos de velas, antigüedad de la
recolección y fuente de cada activo. Si falta un dato crítico (por defecto
BTC: precio válido + indicadores diarios), marca `global_no_trade=True` para
que `decision_engine` fuerce NO TRADE aunque el LLM proponga una entrada.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from modules.indicators import BARS_PER_DAY

# Activos cuya ausencia de datos críticos bloquea cualquier setup global.
DEFAULT_CRITICAL_ASSETS = ("BTC",)

MAX_COLLECTION_AGE_MINUTES = 240.0
JUMP_24H_PCT = {"crypto": 35.0, "traditional": 20.0}
REQUIRED_CRYPTO_TIMEFRAMES = ("1w", "1d", "4h", "1h", "15m")
REQUIRED_TRAD_TIMEFRAMES = ("1d", "1w")

ALIAS_TO_INTERNAL = {
    "BTC": "BTCUSDT",
    "ETH": "ETHUSDT",
    "SOL": "SOLUSDT",
    "SP500": "S&P 500 (ES)",
    "NASDAQ": "Nasdaq 100 (NQ)",
    "GOLD": "Gold (XAUUSD)",
    "SILVER": "Silver (XAGUSD)",
    "OIL": "Crude Oil (WTI)",
    "DXY": "DXY",
    "VIX": "VIX",
    "US10Y": "US10Y",
    "US02Y": "US02Y",
    "XRP": "XRPUSDT",
    "BRENT": "Brent (BZ)",
    "DOW": "Dow Jones (DJI)",
}

# Activos con feed propio (XRP/BRENT/DOW son extendidos sin feed).
TRACKED_ALIASES = (
    "BTC", "ETH", "SOL", "SP500", "NASDAQ", "GOLD", "SILVER", "OIL",
    "DXY", "VIX", "US10Y", "US02Y",
)


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def detect_crypto_gaps(rows: list, timeframe: str,
                       now_utc: datetime | None = None) -> list[dict]:
    """Detecta huecos en velas crypto (mercado 24/7) en la ventana reciente."""
    if not rows or len(rows) < 5:
        return []
    secs = BARS_PER_DAY.get(timeframe)
    if not secs or timeframe == "1w":
        return []
    interval_s = (1.0 / secs) * 86400.0
    # Revisar las últimas 24 h de la serie (o toda si es más corta).
    end_ms = float(rows[-1][0])
    start_ms = end_ms - 24 * 3600 * 1000.0
    recent = [float(r[0]) for r in rows if float(r[0]) >= start_ms]
    if len(recent) < 2:
        return []
    interval_ms = interval_s * 1000.0
    gaps = []
    for a, b in zip(recent, recent[1:]):
        missing = int(round((b - a) / interval_ms)) - 1
        if missing > 0:
            gaps.append({"timeframe": timeframe, "missing_bars": missing})
    if not gaps:
        return []
    missing_total = sum(g["missing_bars"] for g in gaps)
    expected = max(1, int(round(24 * 3600 * 1000.0 / interval_ms)))
    severity = "critical" if missing_total / expected > 0.25 else "warning"
    return [{
        "code": "gap",
        "severity": severity,
        "detail": (
            f"{timeframe}: {missing_total} velas faltantes en últimas 24h "
            f"({len(gaps)} huecos)"),
    }]


def _add_issue(issues: list, code: str, severity: str, detail: str) -> None:
    issues.append({"code": code, "severity": severity, "detail": detail})


def _asset_source(sym_data: dict) -> str:
    if not isinstance(sym_data, dict):
        return "none"
    if sym_data.get("_fallback_source"):
        return str(sym_data["_fallback_source"])
    if sym_data.get("_futures_source"):
        return str(sym_data["_futures_source"])
    if sym_data.get("_ohlcv_source"):
        return str(sym_data["_ohlcv_source"])
    if "error" in sym_data:
        return "error"
    return "binance_futures"


def _check_crypto(alias: str, symbol: str, consolidated: dict,
                  now: datetime, issues: list) -> dict:
    sym = (consolidated.get("crypto_derivatives") or {}).get(symbol)
    ind_crypto = (consolidated.get("indicators") or {}).get("crypto") or {}
    source = _asset_source(sym) if isinstance(sym, dict) else "missing"
    price = _num(sym.get("precio")) if isinstance(sym, dict) else None
    price_ok = price is not None and price > 0
    if not price_ok:
        _add_issue(issues, "price_missing", "critical",
                   f"{alias}: precio crypto ausente/inválido")

    change = _num(sym.get("cambio_24h_pct")) if isinstance(sym, dict) else None
    if change is not None and abs(change) > JUMP_24H_PCT["crypto"]:
        _add_issue(issues, "jump", "warning",
                   f"{alias}: cambio 24h anómalo {change:+.2f}%")

    missing_tfs = []
    for tf in REQUIRED_CRYPTO_TIMEFRAMES:
        ind = ind_crypto.get(f"{symbol}_{tf}")
        if not isinstance(ind, dict) or "error" in ind:
            missing_tfs.append(tf)
    if missing_tfs:
        sev = "critical" if "1d" in missing_tfs else "warning"
        _add_issue(issues, "gap", sev,
                   f"{alias}: faltan indicadores {','.join(missing_tfs)}")

    # Rangos de indicadores clave (1d)
    ind_1d = ind_crypto.get(f"{symbol}_1d")
    if isinstance(ind_1d, dict) and "error" not in ind_1d:
        rsi = _num(ind_1d.get("rsi14"))
        if rsi is not None and not (0.0 <= rsi <= 100.0):
            _add_issue(issues, "range", "critical",
                       f"{alias}: RSI fuera de rango ({rsi})")
        atr_pct = _num(ind_1d.get("atr14_pct"))
        if atr_pct is not None and (atr_pct < 0 or atr_pct > 100):
            _add_issue(issues, "range", "warning",
                       f"{alias}: ATR% fuera de rango ({atr_pct})")
        if _num(ind_1d.get("last_close")) is None:
            _add_issue(issues, "range", "warning",
                       f"{alias}: last_close no numérico")

    if "spot" in source.lower():
        _add_issue(issues, "source_mismatch", "critical",
                   f"{alias}: fuente spot en activo perp ({source})")
    if source in ("error", "missing"):
        _add_issue(issues, "source", "critical",
                   f"{alias}: sin fuente de datos ({source})")

    critical = any(i["severity"] == "critical" for i in issues)
    status = "critical" if critical else ("warning" if issues else "ok")
    # critical solo cuenta issues de este activo (las issues son locales aquí)
    return {
        "asset": alias, "kind": "crypto", "internal": symbol,
        "source": source, "price_ok": price_ok,
        "missing_critical": critical,
        "status": status,
        "issues": issues,
    }


def _check_traditional(alias: str, name: str, consolidated: dict,
                       now: datetime, issues: list) -> dict:
    sym = (consolidated.get("traditional_markets") or {}).get(name)
    ind_trad = (consolidated.get("indicators") or {}).get("traditional") or {}
    source = "yfinance"
    price = _num(sym.get("precio_actual")) if isinstance(sym, dict) else None
    if sym is None:
        source = "missing"
    elif isinstance(sym, dict) and "error" in sym:
        source = "error"
    price_ok = price is not None and price > 0
    if not price_ok:
        _add_issue(issues, "price_missing", "critical",
                   f"{alias}: precio tradicional ausente/inválido")

    change = _num(sym.get("cambio_24h_pct")) if isinstance(sym, dict) else None
    if change is not None and abs(change) > JUMP_24H_PCT["traditional"]:
        _add_issue(issues, "jump", "warning",
                   f"{alias}: cambio 24h anómalo {change:+.2f}%")

    missing_tfs = []
    for tf in REQUIRED_TRAD_TIMEFRAMES:
        key = name if tf == "1d" else f"{name}__{tf}"
        ind = ind_trad.get(key)
        if not isinstance(ind, dict) or "error" in ind:
            missing_tfs.append(tf)
    if missing_tfs:
        sev = "critical" if "1d" in missing_tfs else "warning"
        _add_issue(issues, "gap", sev,
                   f"{alias}: faltan indicadores {','.join(missing_tfs)}")

    ind_1d = ind_trad.get(name)
    if isinstance(ind_1d, dict) and "error" not in ind_1d:
        rsi = _num(ind_1d.get("rsi14"))
        if rsi is not None and not (0.0 <= rsi <= 100.0):
            _add_issue(issues, "range", "critical",
                       f"{alias}: RSI fuera de rango ({rsi})")

    critical = any(i["severity"] == "critical" for i in issues)
    status = "critical" if critical else ("warning" if issues else "ok")
    return {
        "asset": alias, "kind": "traditional", "internal": name,
        "source": source, "price_ok": price_ok,
        "missing_critical": critical,
        "status": status,
        "issues": issues,
    }


def assess_data_quality(consolidated: dict,
                        now_utc: datetime | None = None,
                        critical_assets: tuple = DEFAULT_CRITICAL_ASSETS
                        ) -> dict:
    """Devuelve un reporte QC determinista (nunca lanza excepción)."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)

    global_issues: list[dict] = []
    ts = _parse_ts(consolidated.get("timestamp"))
    age_min = None
    if ts is None:
        _add_issue(global_issues, "stale", "warning",
                   "timestamp de recolección ausente")
    else:
        age_min = round((now - ts).total_seconds() / 60.0, 1)
        if age_min > MAX_COLLECTION_AGE_MINUTES:
            _add_issue(global_issues, "stale", "critical",
                       f"datos con {age_min:.0f} min de antigüedad "
                       f"(>{MAX_COLLECTION_AGE_MINUTES:.0f})")
        elif age_min < -5:
            _add_issue(global_issues, "stale", "warning",
                       f"timestamp en el futuro ({age_min:.0f} min)")

    # Gaps detectados al recolectar (se pasan en consolidated["_qc_gaps"]).
    for sym, gap_list in (consolidated.get("_qc_gaps") or {}).items():
        for g in gap_list or []:
            _add_issue(global_issues, g.get("code", "gap"),
                       g.get("severity", "warning"),
                       f"{sym}: {g.get('detail', 'hueco')}")

    assets = {}
    crypto_data = consolidated.get("crypto_derivatives") or {}
    trad_data = consolidated.get("traditional_markets") or {}
    for alias, internal in ALIAS_TO_INTERNAL.items():
        if internal in crypto_data:
            issues: list[dict] = []
            info = _check_crypto(alias, internal, consolidated, now, issues)
            assets[alias] = info
        elif internal in trad_data:
            issues = []
            info = _check_traditional(alias, internal, consolidated, now, issues)
            assets[alias] = info
        elif alias in TRACKED_ALIASES:
            issues = [{
                "code": "price_missing", "severity": "critical",
                "detail": f"{alias}: sin datos recolectados",
            }, {
                "code": "gap", "severity": "critical",
                "detail": f"{alias}: faltan indicadores 1d",
            }]
            assets[alias] = {
                "asset": alias, "kind": "missing",
                "internal": internal, "source": "missing",
                "price_ok": False, "missing_critical": True,
                "status": "critical", "issues": issues,
            }

    # Global no-trade si falta un dato crítico de un activo crítico.
    critical_missing = []
    for alias in critical_assets:
        info = assets.get(alias)
        if not info or info.get("missing_critical"):
            critical_missing.append(alias)
    global_no_trade = bool(critical_missing)
    no_trade_reason = ""
    if global_no_trade:
        no_trade_reason = (
            "falta dato crítico para " + ", ".join(critical_missing))

    all_issues = list(global_issues)
    for info in assets.values():
        all_issues.extend(info.get("issues") or [])
    if any(i.get("severity") == "critical" for i in all_issues):
        status = "critical"
    elif all_issues:
        status = "warning"
    else:
        status = "ok"

    return {
        "status": status,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "timestamp_age_minutes": age_min,
        "critical_assets": list(critical_assets),
        "global_no_trade": global_no_trade,
        "no_trade_reason": no_trade_reason,
        "critical_missing": critical_missing,
        "assets": assets,
        "issues": all_issues,
    }


def quality_summary_lines(qc: dict, max_issues: int = 12) -> list[str]:
    """Líneas compactas para el contexto del LLM."""
    if not isinstance(qc, dict) or not qc:
        return []
    lines = [
        f"  Estado QC: {str(qc.get('status', 'unknown')).upper()} "
        f"(edad datos: {qc.get('timestamp_age_minutes')} min)"
    ]
    if qc.get("global_no_trade"):
        lines.append(
            "  ⚠ DATO CRÍTICO FALTANTE → NO TRADE OBLIGATORIO: "
            f"{qc.get('no_trade_reason', '')}")
    issues = qc.get("issues") or []
    for issue in issues[:max_issues]:
        lines.append(
            f"    - [{issue.get('severity', '?')}] {issue.get('code', '?')}: "
            f"{issue.get('detail', '')}")
    if len(issues) > max_issues:
        lines.append(f"    … y {len(issues) - max_issues} avisos más")
    return lines
