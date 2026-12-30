"""
╔══════════════════════════════════════════════════════════════╗
║        EVALUATOR v2 — Evaluación honesta del logbook          ║
║                                                                ║
║   Cambios clave vs v1:                                         ║
║   · Dirección medida con el close en call_ts + horizon, no con ║
║     el último precio disponible.                               ║
║   · Sólo se evalúan calls accionables (decision LONG/SHORT).   ║
║     El sesgo se mide aparte como `bias_hit` (informativo).     ║
║   · Fill obligatorio: sin tocar la entrada no hay trade.       ║
║   · TP/SL conservador: si stop y TP tocan la misma vela, gana  ║
║     el stop. Sin runner: el primer target cierra la posición.  ║
║   · R real calculado desde niveles + costos por activo.        ║
║   · Calibración usa `probability` (no `confidence`) y Brier.   ║
║   · Umbral direccional por activo (no 0.5% fijo).              ║
╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import logging
import math
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import requests
import yfinance as yf

from modules.logbook import normalize_structured

logger = logging.getLogger("MarketBrief")

# v4 (2026-12-30): las operaciones llenadas que no tocan stop ni TP se cierran
# a mercado al final del horizonte (outcome="none", exit_reason="horizon_close").
# v5 (2026-12-30): clasificación direccional win/loss/flat con banda simétrica
# (direction_result) y universos direction_all / direction_filled.
EVAL_VERSION = 5

# Estadística agregada (Wilson 95 %, muestra mínima y líneas base). No cambia
# las fórmulas por fila, por eso no sube EVAL_VERSION.
STATS_VERSION = 1
WILSON_Z = 1.959963984540054  # z para IC 95 %
MIN_SAMPLE_N = 30

# Config por activo: ticker de historia, umbral direccional (% relativo) y
# costo round-trip asumido (% del precio). Los umbrales reflejan la vol
# típica de cada activo para que un "acierto" no sea ruido.
ASSET_EVAL_CONFIG = {
    "BTC":    {"binance": "BTCUSDT", "yf_fallback": "BTC-USD",
               "threshold_pct": 1.00, "cost_pct": 0.10, "max_move_pct": 25},
    "ETH":    {"binance": "ETHUSDT", "yf_fallback": "ETH-USD",
               "threshold_pct": 1.20, "cost_pct": 0.12, "max_move_pct": 30},
    "SOL":    {"binance": "SOLUSDT", "yf_fallback": "SOL-USD",
               "threshold_pct": 1.50, "cost_pct": 0.15, "max_move_pct": 35},
    "SP500":  {"yf": "ES=F",      "threshold_pct": 0.40, "cost_pct": 0.05, "max_move_pct": 10},
    "NASDAQ": {"yf": "NQ=F",      "threshold_pct": 0.50, "cost_pct": 0.05, "max_move_pct": 12},
    "GOLD":   {"yf": "GC=F",      "threshold_pct": 0.50, "cost_pct": 0.06, "max_move_pct": 12},
    "SILVER": {"yf": "SI=F",      "threshold_pct": 0.70, "cost_pct": 0.08, "max_move_pct": 20},
    "OIL":    {"yf": "CL=F",      "threshold_pct": 0.80, "cost_pct": 0.08, "max_move_pct": 20},
    "DXY":    {"yf": "DX-Y.NYB",  "threshold_pct": 0.25, "cost_pct": 0.05, "max_move_pct": 5},
    "VIX":    {"yf": "^VIX",      "threshold_pct": 3.00, "cost_pct": 0.10, "max_move_pct": 100},
    # Yields: se miden en puntos porcentuales (pp), no en % relativo.
    "US10Y":  {"yf": "^TNX", "interval": "1d", "unit": "pp",
               "threshold_pp": 0.05, "cost_pp": 0.01, "max_pp": 0.50},
    "US02Y":  {"yf": "2YY=F", "interval": "1d", "unit": "pp",
               "threshold_pp": 0.05, "cost_pp": 0.01, "max_pp": 0.50},
    # Activos extendidos del contrato v2.0. El pipeline no los alimenta,
    # pero si el LLM aporta niveles verificados se pueden evaluar.
    "XRP":    {"binance": "XRPUSDT", "yf_fallback": "XRP-USD",
               "threshold_pct": 1.50, "cost_pct": 0.15, "max_move_pct": 35},
    "BRENT":  {"yf": "BZ=F",      "threshold_pct": 0.80, "cost_pct": 0.08, "max_move_pct": 20},
    "DOW":    {"yf": "^DJI",      "threshold_pct": 0.40, "cost_pct": 0.05, "max_move_pct": 10},
}

# Features del logbook que se copian a la fila de evaluación (prefijo f_)
# para poder analizar qué condiciones (RSI, ATR, sesgo, distancia de stop…)
# tienen edge, no sólo el resultado.
_FEATURE_COPY_KEYS = (
    "rsi14", "atr14_pct", "vol_realized_30d_pct", "max_drawdown_30d_pct",
    "z_score_30d", "ema_alignment", "adx14", "trend_strength", "macd_state",
    "bb_percent", "price_vs_ema200_pct", "bias_score", "risk_pct",
    "risk_atr", "tp1_rr", "entry_vs_price_pct", "setup_score",
    "entry_zone_width_pct",
)

BINANCE_HISTORY_PAIRS = {
    alias: cfg["binance"]    for alias, cfg in ASSET_EVAL_CONFIG.items()
    if cfg.get("binance")
}
YF_HISTORY_TICKERS = {
    alias: cfg["yf"]
    for alias, cfg in ASSET_EVAL_CONFIG.items()
    if cfg.get("yf")
}

DEFAULT_THRESHOLD_PCT = 0.50
DEFAULT_COST_PCT = 0.05

BINANCE_HOSTS = (
    "https://api.binance.com",
    "https://data-api.binance.vision",
)

ACTIONABLE = ("LONG", "SHORT")

_tier_order = {"P": 0, "M": 1, "W": 2}


def _to_float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _asset_cfg(asset: str) -> dict:
    return ASSET_EVAL_CONFIG.get(asset.upper(), {})


# ═══════════════════════════════════════════════════════
# HISTORIA DE PRECIOS (para validar niveles/TP/SL)
# ═══════════════════════════════════════════════════════

def _binance_klines(asset: str, start: datetime, end: datetime) -> list[dict]:
    pair = BINANCE_HISTORY_PAIRS[asset]
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    rows = []
    cursor = start_ms

    while cursor < end_ms:
        payload = None
        for host in BINANCE_HOSTS:
            try:
                r = requests.get(
                    f"{host}/api/v3/klines",
                    params={
                        "symbol": pair,
                        "interval": "1h",
                        "startTime": cursor,
                        "endTime": end_ms,
                        "limit": 1000,
                    },
                    timeout=15,
                )
                if r.status_code == 200:
                    payload = r.json()
                    break
            except Exception:
                continue
        if not payload:
            break
        for k in payload:
            rows.append({
                "ts": datetime.fromtimestamp(k[0] / 1000, tz=timezone.utc),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
            })
        cursor = payload[-1][0] + 1

    rows.sort(key=lambda r: r["ts"])
    return rows


def _yf_klines(ticker: str, start: datetime, end: datetime,
               interval: str = "1h") -> list[dict]:
    # yfinance trata `end` como exclusivo: sumamos un día para incluir el cierre.
    end_inclusive = (end + timedelta(days=1)).strftime("%Y-%m-%d")
    df = yf.download(
        ticker,
        interval=interval,
        start=start.strftime("%Y-%m-%d"),
        end=end_inclusive,
        progress=False,
        auto_adjust=True,
        group_by="ticker",
        threads=False,
    )
    if df is None or df.empty:
        return []

    if hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(-1)

    rows = []
    for idx, row in df.iterrows():
        try:
            ts = idx.to_pydatetime()
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            high = float(row["High"])
            low = float(row["Low"])
            close = float(row["Close"])
        except (TypeError, ValueError, KeyError):
            continue
        if any(v != v for v in (high, low, close)):  # NaN
            continue
        rows.append({"ts": ts, "high": high, "low": low, "close": close})

    rows.sort(key=lambda r: r["ts"])
    return rows


def fetch_history(asset: str, start: datetime, end: datetime) -> list[dict]:
    """Devuelve velas horarias (ts, high, low, close) entre start y end."""
    asset = asset.upper().strip()
    cfg = _asset_cfg(asset)

    if asset in BINANCE_HISTORY_PAIRS:
        try:
            rows = _binance_klines(asset, start, end)
            if rows:
                return rows
        except Exception as e:
            logger.warning(f"  [eval] Sin historia Binance para {asset}: {e}")
        fallback = cfg.get("yf_fallback")
        if fallback:
            try:
                return _yf_klines(fallback, start, end)
            except Exception as e:
                logger.warning(f"  [eval] Sin fallback yfinance para {asset}: {e}")
        return []

    if asset in YF_HISTORY_TICKERS:
        try:
            return _yf_klines(
                YF_HISTORY_TICKERS[asset], start, end,
                interval=cfg.get("interval", "1h"),
            )
        except Exception as e:
            logger.warning(f"  [eval] Sin historia yfinance para {asset}: {e}")
            return []

    return []


# ═══════════════════════════════════════════════════════
# NORMALIZACIÓN
# ═══════════════════════════════════════════════════════

def _bias_to_direction(bias) -> str | None:
    """Normaliza el sesgo del activo al esquema rich (numérico) o legacy (string)."""
    if bias is None or isinstance(bias, bool):
        return None
    if isinstance(bias, (int, float)):
        if bias > 0:
            return "alcista"
        if bias < 0:
            return "bajista"
        return "neutral"
    b = str(bias).strip().lower()
    if b in ("alcista", "bull", "long", "a"):
        return "alcista"
    if b in ("bajista", "bear", "short", "b"):
        return "bajista"
    if b in ("neutral", "mixto", "n", ""):
        return "neutral"
    return None


def normalize_decision(value) -> str | None:
    if value is None:
        return None
    s = str(value).strip().upper().replace("_", " ").replace("-", " ")
    s = " ".join(s.split())
    if s in ("LONG", "BUY", "COMPRA", "ALCISTA"):
        return "LONG"
    if s in ("SHORT", "SELL", "VENTA", "BAJISTA"):
        return "SHORT"
    if s in ("WAIT", "ESPERAR", "NEUTRAL", ""):
        return "WAIT"
    if s in ("NO TRADE", "NO TRADING", "NO OPERAR", "SIN TRADE"):
        return "NO TRADE"
    return None


def infer_direction(decision, entry: float | None, stop: float | None) -> str | None:
    """Dirección operativa. `decision` manda; si falta, se infiere del stop."""
    d = normalize_decision(decision)
    if d in ACTIONABLE:
        return d
    if d in ("WAIT", "NO TRADE"):
        return None
    if entry is not None and stop is not None:
        if stop < entry:
            return "LONG"
        if stop > entry:
            return "SHORT"
    return None


def _levels_for(direction: str, entry: float, stop: float,
                tp1: float | None, tp2: float | None) -> tuple[bool, str]:
    """Valida que los niveles sean coherentes con la dirección."""
    if entry <= 0 or stop <= 0:
        return False, "entry/stop inválidos"
    if direction == "LONG":
        if stop >= entry:
            return False, "LONG con stop >= entry"
        if tp1 is not None and tp1 <= entry:
            return False, "LONG con tp1 <= entry"
        if tp1 is not None and tp2 is not None and tp2 < tp1:
            return False, "LONG con tp2 < tp1"
    else:
        if stop <= entry:
            return False, "SHORT con stop <= entry"
        if tp1 is not None and tp1 >= entry:
            return False, "SHORT con tp1 >= entry"
        if tp1 is not None and tp2 is not None and tp2 > tp1:
            return False, "SHORT con tp2 > tp1"
    return True, ""


def _rr(entry: float, stop: float, tp: float | None) -> float | None:
    if tp is None:
        return None
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    reward = abs(tp - entry)
    if (tp - entry) * (entry - stop) <= 0:
        return None
    return reward / risk


def _classify_direction(direction: str | None, move: float,
                        band: float) -> str | None:
    """Clasifica el movimiento neto de un call direccional en win/loss/flat.

    `band = threshold + cost` (misma banda simétrica que el hit legacy).
    """
    if direction == "LONG":
        if move > band:
            return "win"
        if move < -band:
            return "loss"
        return "flat"
    if direction == "SHORT":
        if move < -band:
            return "win"
        if move > band:
            return "loss"
        return "flat"
    return None


# ═══════════════════════════════════════════════════════
# EVALUACIÓN DE UN CALL
# ═══════════════════════════════════════════════════════

def evaluate_asset_call(asset: str, call: dict, snapshot_price: float | None,
                        bars_window: list[dict] | None = None,
                        complete: bool = True,
                        horizon_hours: int = 24) -> dict:
    """Evalúa dirección (sesgo + decisión) y ejecución de niveles."""
    cfg = _asset_cfg(asset)
    unit = cfg.get("unit", "pct")
    if unit == "pp":
        threshold = float(cfg.get("threshold_pp", 0.05))
        cost = float(cfg.get("cost_pp", 0.01))
        max_move = float(cfg.get("max_pp", 0.50))
    else:
        threshold = float(cfg.get("threshold_pct", DEFAULT_THRESHOLD_PCT))
        cost = float(cfg.get("cost_pct", DEFAULT_COST_PCT))
        max_move = float(cfg.get("max_move_pct", 50.0))
    band = threshold + cost

    raw_bias = call.get("bias")
    if raw_bias is None:
        raw_bias = call.get("sesgo")
    bias = _bias_to_direction(raw_bias)
    entry_low = _to_float(call.get("entry_low"))
    entry_high = _to_float(call.get("entry_high"))
    if (entry_low is not None and entry_high is not None
            and entry_low > entry_high):
        entry_low, entry_high = entry_high, entry_low
    entry = _to_float(call.get("entry") or call.get("soporte")
                      or call.get("precio_referencia"))
    if entry is None and entry_low is not None and entry_high is not None:
        entry = (entry_low + entry_high) / 2
    stop = _to_float(call.get("stop") or call.get("invalidacion"))
    tp1 = _to_float(call.get("tp1"))
    tp2 = _to_float(call.get("tp2"))
    decision = normalize_decision(call.get("decision"))
    direction = infer_direction(decision, entry, stop)

    result = {
        "asset": asset,
        "decision": decision or "UNKNOWN",
        "direction": direction,
        "horizon_hours": horizon_hours,
        "complete": complete,
        "unit": unit,
        "threshold": threshold,
        "cost": cost,
        "band": band,
        "hit": None,
        "direction_result": None,
        "move_raw": None,
        "filled": False,
        "bias_hit": None,
        "reason": None,
    }

    if snapshot_price:
        result["snapshot_price"] = snapshot_price
    if entry is not None:
        result["entry_used"] = entry
    if entry_low is not None and entry_high is not None:
        result["entry_zone"] = [entry_low, entry_high]

    # ── 1) Movimiento al cierre del horizonte ──
    exit_price = None
    if bars_window:
        if complete:
            exit_price = bars_window[-1]["close"]
        else:
            result["reason"] = "ventana incompleta"
    else:
        result["reason"] = "sin velas en la ventana"

    if snapshot_price and exit_price:
        if unit == "pp":
            move = exit_price - snapshot_price
        else:
            move = (exit_price - snapshot_price) / snapshot_price * 100

        result["exit_price"] = exit_price
        result["move_raw"] = move
        if unit == "pp":
            result["move_pp"] = round(move, 3)
        else:
            result["move_pct"] = round(move, 2)

        if abs(move) > max_move:
            # Salto imposible para el activo: mezcla de instrumentos (ej. el
            # viejo US02Y=^IRX vs 2YY=F) o dato corrupto. No se puntúa.
            result["reason"] = "movimiento anómalo (posible cambio de instrumento)"
            return result

        # Sesgo: métrica informativa, independiente de la decisión.
        if bias == "alcista":
            result["bias_hit"] = move > threshold
        elif bias == "bajista":
            result["bias_hit"] = move < -threshold
        elif bias == "neutral":
            result["bias_hit"] = abs(move) <= threshold

        # Decisión: sólo LONG/SHORT son calls operables. `direction_result`
        # separa win/loss/flat con la banda simétrica `threshold + cost`.
        # `hit` se conserva como alias legacy (True solo en win).
        if direction in ("LONG", "SHORT"):
            dr = _classify_direction(direction, move, band)
            result["direction_result"] = dr
            result["hit"] = dr == "win"
        elif complete:
            result["reason"] = "sin decisión operativa (WAIT/NO TRADE)"
    elif complete and result["reason"] is None:
        result["reason"] = "sin precio de referencia"

    # Calibración: sólo `probability` es una probabilidad declarada.
    # `confidence` mide convicción del setup, no P(acierto), y mezclarlas
    # sesga el Brier score.
    declared_p = _to_float(call.get("probability"))
    if declared_p is not None:
        result["probability_declared"] = declared_p

    # ── 2) Ejecución: entry/stop/tp1/tp2 sobre velas post-call ──
    if not bars_window or direction is None:
        return result

    if entry is None or stop is None:
        result["execution_reason"] = "sin entry/stop"
        return result

    valid, why = _levels_for(direction, entry, stop, tp1, tp2)
    result["levels_valid"] = valid
    if not valid:
        result["execution_reason"] = why
        result["level_hit"] = None
        return result

    risk = abs(entry - stop)
    rr_tp1 = _rr(entry, stop, tp1)
    rr_tp2 = _rr(entry, stop, tp2)
    if rr_tp1 is not None:
        result["rr_calc_tp1"] = round(rr_tp1, 2)
    if rr_tp2 is not None:
        result["rr_calc_tp2"] = round(rr_tp2, 2)
    declared_rr = _to_float(call.get("rr"))
    if declared_rr is not None:
        result["rr_declared"] = declared_rr

    if unit == "pp":
        cost_r = cost / risk if risk > 0 else 0.0
    else:
        cost_r = (entry * cost / 100) / risk if risk > 0 else 0.0
    result["cost_r"] = round(cost_r, 3)

    filled = False
    outcome = None
    for bar in bars_window:
        hi, lo = bar["high"], bar["low"]

        if not filled:
            # Fill si el precio operó la zona de entrada (o el nivel único).
            if entry_low is not None and entry_high is not None:
                in_zone = (lo <= entry_high and hi >= entry_low)
            else:
                in_zone = (lo <= entry <= hi)
            if in_zone:
                filled = True
            else:
                continue

        # Conservador: si stop y target tocan la misma vela, gana el stop.
        if direction == "LONG":
            if lo <= stop:
                outcome = "stop"
                break
            if tp1 is not None and hi >= tp1:
                outcome = "tp1"
                break
            if tp2 is not None and hi >= tp2:
                outcome = "tp2"
                break
        else:
            if hi >= stop:
                outcome = "stop"
                break
            if tp1 is not None and lo <= tp1:
                outcome = "tp1"
                break
            if tp2 is not None and lo <= tp2:
                outcome = "tp2"
                break

    if not filled:
        result["outcome"] = "no_fill"
        result["level_hit"] = None
        result["r_realized"] = None
        return result

    result["filled"] = True
    if outcome is None:
        if not complete:
            result["outcome"] = "pending"
            result["level_hit"] = None
            result["r_realized"] = None
            return result
        # v4: operación llenada que no tocó stop ni TP. Se cierra a mercado con
        # el close de la última vela de la ventana (exit_price) y se resta el
        # costo round-trip (cost_r), igual que en stop/TP.
        result["outcome"] = "none"
        result["exit_reason"] = "horizon_close"
        result["level_hit"] = None
        if exit_price is None:
            result["r_realized"] = None
            return result
        raw_r = (
            (exit_price - entry) / risk
            if direction == "LONG"
            else (entry - exit_price) / risk
        )
        result["r_realized"] = round(raw_r - cost_r, 3)
        return result

    result["outcome"] = outcome
    if outcome == "stop":
        result["level_hit"] = False
        result["r_realized"] = round(-1.0 - cost_r, 3)
    else:
        result["level_hit"] = True
        base_rr = rr_tp2 if outcome == "tp2" else rr_tp1
        result["r_realized"] = (
            round(base_rr - cost_r, 3) if base_rr is not None else None
        )

    return result


def evaluate_call(entry: dict, histories: dict, horizon_hours: int = 24,
                  latest_prices: dict = None) -> dict:
    """Evalúa todas las entradas de activos de un call del logbook."""
    structured = normalize_structured(entry.get("structured"))
    assets = (structured or {}).get("assets") or {}
    snap = entry.get("snapshot") or {}
    snap_prices = snap.get("prices", {})
    ts = entry.get("timestamp", "")
    call_id = entry.get("call_id")

    try:
        call_ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if call_ts.tzinfo is None:
            call_ts = call_ts.replace(tzinfo=timezone.utc)
    except Exception:
        call_ts = datetime.now(timezone.utc)

    window_start = call_ts
    window_end = call_ts + timedelta(hours=horizon_hours)
    complete = datetime.now(timezone.utc) >= window_end

    internal_names = {
        "BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT",
        "SP500": "S&P 500 (ES)", "NASDAQ": "Nasdaq 100 (NQ)",
        "GOLD": "Gold (XAUUSD)", "SILVER": "Silver (XAGUSD)",
        "OIL": "Crude Oil (WTI)",
    }

    evals = []
    features_root = entry.get("features") or {}
    if not isinstance(features_root, dict):
        features_root = {}

    for alias, call in assets.items():
        if not isinstance(call, dict):
            continue

        internal = internal_names.get(alias, alias)
        sp = (snap_prices.get(alias)
              or snap_prices.get(internal)
              or call.get("price")
              or call.get("precio_referencia"))
        sp = _to_float(sp) if sp not in (None, "", 0) else None

        bars_window = None
        hist = histories.get(alias.upper())
        if hist:
            bars_window = [b for b in hist
                           if window_start <= b["ts"] < window_end]

        r = evaluate_asset_call(
            alias.upper(), call, sp, bars_window,
            complete=complete, horizon_hours=horizon_hours,
        )
        r["timestamp"] = ts
        r["call_id"] = call_id
        r["session"] = entry.get("session", "unknown")
        r["prompt_version"] = entry.get("prompt_version", "unknown")
        r["eval_version"] = EVAL_VERSION

        conf = _to_float(call.get("confidence"))
        if conf is None:
            conf = _to_float(call.get("setup_score"))
        if conf is not None:
            r["confidence_declared"] = conf
        if call.get("signal_quality"):
            r["signal_quality"] = call["signal_quality"]
        if call.get("setup_score") is not None:
            r["setup_score_declared"] = _to_float(call.get("setup_score"))

        feat = features_root.get(alias) or {}
        if isinstance(feat, dict):
            for k in _FEATURE_COPY_KEYS:
                v = feat.get(k)
                if v is not None:
                    r[f"f_{k}"] = v

        evals.append(r)

    return evals


# ═══════════════════════════════════════════════════════
# AGREGACIÓN + PERF PAYLOAD
# ═══════════════════════════════════════════════════════

def _empty_stats() -> dict:
    return {"hit": 0, "miss": 0, "skip": 0}


def _add(stats: dict, value) -> None:
    if value is True:
        stats["hit"] += 1
    elif value is False:
        stats["miss"] += 1
    else:
        stats["skip"] += 1


def _rate(stats: dict) -> float | None:
    total = stats["hit"] + stats["miss"]
    return round(stats["hit"] / total * 100, 1) if total else None


def _direction_rates(win: float, loss: float, flat: float) -> dict:
    n = win + loss + flat

    def _pct(num: float, den: float) -> float | None:
        return round(num / den * 100, 1) if den else None

    return {
        "win": win,
        "loss": loss,
        "flat": flat,
        "n": n,
        "win_rate": _pct(win, n),
        "loss_rate": _pct(loss, n),
        "flat_rate": _pct(flat, n),
        "win_rate_non_flat": _pct(win, win + loss),
    }


def _direction_stats(outcomes: list[str]) -> dict:
    """Cuenta win/loss/flat y tasas sobre n = win + loss + flat."""
    return _direction_rates(
        outcomes.count("win"),
        outcomes.count("loss"),
        outcomes.count("flat"),
    )


def _wilson_ci(wins: float, n: int, z: float = WILSON_Z) -> list[float] | None:
    """Intervalo de confianza de Wilson al 95 % para una proporción.

    Devuelve [lim_inf, lim_sup] en porcentaje (0-100, round 1) o None si n<=0.
    `wins` puede ser fraccionario para la línea base analítica del azar.
    """
    if n <= 0:
        return None
    p = wins / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (
        z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n) / denom
    )
    lo = max(0.0, center - half)
    hi = min(1.0, center + half)
    return [round(lo * 100, 1), round(hi * 100, 1)]


def _row_direction_outcome(r: dict) -> str | None:
    """Dirección efectiva de una fila; fallback legacy para filas v2-v4."""
    dr = r.get("direction_result")
    if dr in ("win", "loss", "flat"):
        return dr
    hit = r.get("hit")
    if hit is True:
        return "win"
    if hit is False:
        return "loss"
    return None


def _is_filled_row(r: dict) -> bool:
    """True si la operación tuvo fill (v5 explícito; legacy por outcome)."""
    filled = r.get("filled")
    if filled is True:
        return True
    if filled is False:
        return False
    return r.get("outcome") in ("tp1", "tp2", "stop", "none")


def _row_move_band(r: dict) -> tuple[float, float] | None:
    """Extrae (move, band) de una fila; v5 usa move_raw/band, legacy aproxima."""
    move = _to_float(r.get("move_raw"))
    if move is None:
        unit = r.get("unit", "pct")
        move = _to_float(r.get("move_pp" if unit == "pp" else r.get("move_pct")))
    band = _to_float(r.get("band"))
    if band is None:
        threshold = _to_float(r.get("threshold"))
        cost = _to_float(r.get("cost"))
        if threshold is not None and cost is not None:
            band = threshold + cost
    if move is None or band is None:
        return None
    return move, band


def _compute_previous_directions(rows: list[dict]) -> dict[int, str | None]:
    """Mapea id(fila) → dirección accionable del call anterior del mismo activo."""
    by_asset = defaultdict(list)
    for idx, r in enumerate(rows):
        if not isinstance(r, dict):
            continue
        asset = r.get("asset", "?")
        ts = str(r.get("timestamp") or "")
        by_asset[asset].append((ts, idx, r))

    prev_map: dict[int, str | None] = {}
    for _, items in by_asset.items():
        items.sort(key=lambda item: (item[0], item[1]))
        last_dir = None
        for _, _, r in items:
            prev_map[id(r)] = last_dir
            direction = r.get("direction")
            if direction not in ("LONG", "SHORT"):
                direction = normalize_decision(r.get("decision"))
            if direction in ("LONG", "SHORT"):
                last_dir = direction
    return prev_map


def _with_ci_and_flag(stats: dict) -> dict:
    stats["win_ci95"] = _wilson_ci(stats["win"], stats["n"])
    stats["sample_insufficient"] = stats["n"] < MIN_SAMPLE_N
    return stats


def _build_baselines(rows: list[dict],
                     prev_map: dict[int, str | None]) -> dict:
    """Líneas base sobre las mismas filas/ventanas de un universo."""
    always_long_outcomes: list[str] = []
    prev_outcomes: list[str] = []
    n_up = n_down = n_flat = 0

    for r in rows:
        mb = _row_move_band(r)
        if mb is None:
            continue
        move, band = mb
        always_long_outcomes.append(
            _classify_direction("LONG", move, band))
        if move > band:
            n_up += 1
        elif move < -band:
            n_down += 1
        else:
            n_flat += 1
        prev_dir = prev_map.get(id(r))
        if prev_dir in ("LONG", "SHORT"):
            prev_outcomes.append(
                _classify_direction(prev_dir, move, band))

    always_long = _with_ci_and_flag(_direction_stats(always_long_outcomes))
    previous_direction = _with_ci_and_flag(_direction_stats(prev_outcomes))

    n_random = n_up + n_down + n_flat
    win_random = (n_up + n_down) / 2.0
    random_stats = _direction_rates(win_random, win_random, n_flat)
    random_stats["win"] = round(random_stats["win"], 2)
    random_stats["loss"] = round(random_stats["loss"], 2)
    _with_ci_and_flag(random_stats)

    return {
        "always_long": always_long,
        "previous_direction": previous_direction,
        "random": random_stats,
    }


def _direction_block(rows: list[dict],
                     prev_map: dict[int, str | None]) -> dict:
    """Estadística direccional completa (n, Wilson 95 %, muestra y baselines)."""
    outcomes = []
    for r in rows:
        dr = _row_direction_outcome(r)
        if dr is not None:
            outcomes.append(dr)
    stats = _with_ci_and_flag(_direction_stats(outcomes))
    stats["baselines"] = _build_baselines(rows, prev_map)
    return stats


def _normalize_probability(value) -> float | None:
    p = _to_float(value)
    if p is None:
        return None
    if p > 1:
        p /= 100
    if not 0 <= p <= 1:
        return None
    return p


def _bucket_probability(value) -> str:
    p = _normalize_probability(value)
    if p is None:
        return "n/d"
    if p < 0.50:
        return "<50%"
    if p < 0.60:
        return "50-60%"
    if p < 0.70:
        return "60-70%"
    return ">=70%"


def _bucket_confidence(value) -> str:
    c = _to_float(value)
    if c is None:
        return "n/d"
    if c <= 1:
        c *= 100
    if c < 50:
        return "<50"
    if c < 60:
        return "50-60"
    if c < 70:
        return "60-70"
    return ">=70"


def _bucket_risk_atr(value) -> str:
    x = _to_float(value)
    if x is None:
        return "n/d"
    if x < 0.8:
        return "<0.8 ATR"
    if x < 1.5:
        return "0.8-1.5 ATR"
    if x < 2.5:
        return "1.5-2.5 ATR"
    return ">=2.5 ATR"


def _bucket_bias(value) -> str:
    x = _to_float(value)
    if x is None:
        return "n/d"
    if x < -25:
        return "bajista (<-25)"
    if x > 25:
        return "alcista (>25)"
    return "neutral (-25..25)"


def _bucket_setup_score(value) -> str:
    """Buckets del sistema de puntuación 0-100 del prompt v2.0."""
    x = _to_float(value)
    if x is None:
        return "n/d"
    if x >= 85:
        return "85-100 (A+)"
    if x >= 75:
        return "75-84 (A)"
    if x >= 70:
        return "70-74 (B)"
    return "<70 (descartar)"


def _aggregate_perf_rows(results: list[dict], by_version: bool = True) -> dict:
    """Agrega filas de evaluación ya filtradas (por eval_version)."""
    overall = _empty_stats()
    bias_overall = _empty_stats()
    by_asset = defaultdict(_empty_stats)
    by_prompt_version = defaultdict(_empty_stats)
    by_session = defaultdict(_empty_stats)
    by_decision = defaultdict(_empty_stats)
    by_probability = defaultdict(_empty_stats)
    by_confidence = defaultdict(_empty_stats)
    by_quality = defaultdict(_empty_stats)
    by_setup_score = defaultdict(_empty_stats)
    by_risk_atr = defaultdict(_empty_stats)
    by_bias = defaultdict(_empty_stats)
    asset_exec = defaultdict(
        lambda: {"tp1": 0, "tp2": 0, "stop": 0,
                 "no_fill": 0, "pending": 0, "none": 0})
    asset_r = defaultdict(list)
    execution = {"tp1": 0, "tp2": 0, "stop": 0,
                 "no_fill": 0, "pending": 0, "none": 0}
    r_values = []
    probs = []
    brier_terms = []
    valid_rows = [r for r in results if isinstance(r, dict)]
    prev_map = _compute_previous_directions(valid_rows)
    direction_all_rows: list[dict] = []
    direction_filled_rows: list[dict] = []
    asset_direction_all_rows = defaultdict(list)
    asset_direction_filled_rows = defaultdict(list)

    for r in valid_rows:
        asset = r.get("asset", "?")
        version = r.get("prompt_version") or "unknown"
        session = r.get("session") or "unknown"
        decision = r.get("decision") or "UNKNOWN"

        dr = _row_direction_outcome(r)
        if dr is not None:
            direction_all_rows.append(r)
            asset_direction_all_rows[asset].append(r)
            if _is_filled_row(r):
                direction_filled_rows.append(r)
                asset_direction_filled_rows[asset].append(r)

        _add(overall, r.get("hit"))
        _add(bias_overall, r.get("bias_hit"))
        _add(by_asset[asset], r.get("hit"))
        _add(by_prompt_version[version], r.get("hit"))
        _add(by_session[session], r.get("hit"))
        _add(by_decision[decision], r.get("hit"))
        _add(by_probability[_bucket_probability(
            r.get("probability_declared"))], r.get("hit"))
        _add(by_confidence[_bucket_confidence(
            r.get("confidence_declared"))], r.get("hit"))
        _add(by_quality[r.get("signal_quality") or "n/d"], r.get("hit"))
        _add(by_setup_score[_bucket_setup_score(
            r.get("setup_score_declared"))], r.get("hit"))
        _add(by_risk_atr[_bucket_risk_atr(
            r.get("f_risk_atr"))], r.get("hit"))
        _add(by_bias[_bucket_bias(r.get("f_bias_score"))], r.get("hit"))

        outcome = r.get("outcome")
        if outcome:
            execution[outcome] = execution.get(outcome, 0) + 1
            asset_exec[asset][outcome] = asset_exec[asset].get(outcome, 0) + 1

        r_realized = _to_float(r.get("r_realized"))
        if r_realized is not None:
            r_values.append(r_realized)
            asset_r[asset].append(r_realized)

        p = _normalize_probability(r.get("probability_declared"))
        if p is not None and r.get("hit") is not None:
            probs.append(p)
            y = 1.0 if r.get("hit") is True else 0.0
            brier_terms.append((p - y) ** 2)

    calibration = None
    if probs:
        calibration = {
            "probability": round(sum(probs) / len(probs) * 100, 1),
            "actual": _rate(overall),
            "brier": round(sum(brier_terms) / len(brier_terms), 4),
            "n": len(probs),
        }
    overall["calibration"] = calibration
    overall["hit_rate"] = _rate(overall)
    bias_overall["hit_rate"] = _rate(bias_overall)

    asset_payload = {}
    for asset, stats in by_asset.items():
        stats["hit_rate"] = _rate(stats)
        ex = asset_exec.get(asset)
        if ex and any(v for v in ex.values()):
            rs = asset_r.get(asset) or []
            ex["r_mean"] = round(sum(rs) / len(rs), 3) if rs else None
            ex["n_r"] = len(rs)
            stats["execution"] = ex
        stats["direction_all"] = _direction_block(
            asset_direction_all_rows.get(asset, []), prev_map)
        stats["direction_filled"] = _direction_block(
            asset_direction_filled_rows.get(asset, []), prev_map)
        asset_payload[asset] = stats

    execution["r_sum"] = round(sum(r_values), 2) if r_values else None
    execution["r_mean"] = (
        round(sum(r_values) / len(r_values), 3) if r_values else None
    )
    execution["n_r"] = len(r_values)

    def _buckets(source):
        return {k: {**v, "hit_rate": _rate(v)} for k, v in source.items()}

    return {
        "overall": overall,
        "bias": bias_overall,
        "direction_all": _direction_block(direction_all_rows, prev_map),
        "direction_filled": _direction_block(direction_filled_rows, prev_map),
        "by_asset": asset_payload,
        "by_version": _buckets(by_prompt_version) if by_version else {},
        "by_session": _buckets(by_session),
        "by_decision": _buckets(by_decision),
        "by_probability": _buckets(by_probability),
        "by_confidence": _buckets(by_confidence),
        "by_quality": _buckets(by_quality),
        "by_setup_score": _buckets(by_setup_score),
        "by_risk_atr": _buckets(by_risk_atr),
        "by_bias": _buckets(by_bias),
        "execution": execution,
    }


def _eval_version_counts(results: list[dict]) -> dict[str, int]:
    counts = defaultdict(int)
    for r in results:
        if isinstance(r, dict) and r.get("eval_version") is not None:
            counts[str(r.get("eval_version"))] += 1
    return dict(sorted(counts.items()))


def build_perf_payload(results: list[dict], by_version: bool = True,
                       eval_version: int | None = EVAL_VERSION) -> dict:
    """Convierte registros de eval en el payload agregado del dashboard.

    Filtra explícitamente por `eval_version` (default: versión actual del
    evaluador) para no mezclar métricas de reglas distintas. `by_eval_version`
    incluye el desglose separado de cada versión presente en `results`.
    """
    all_rows = [r for r in results if isinstance(r, dict)]
    if eval_version is None:
        selected_rows = all_rows
    else:
        selected_rows = [
            r for r in all_rows if r.get("eval_version") == eval_version
        ]

    aggregated = _aggregate_perf_rows(selected_rows, by_version=by_version)

    versions = sorted({
        r.get("eval_version") for r in all_rows
        if r.get("eval_version") is not None
    })
    breakdown = {}
    for version in versions:
        version_rows = [
            r for r in all_rows if r.get("eval_version") == version
        ]
        version_agg = _aggregate_perf_rows(
            version_rows, by_version=by_version)
        breakdown[str(version)] = {
            "rows": len(version_rows),
            "overall": version_agg["overall"],
            "bias": version_agg["bias"],
            "direction_all": version_agg["direction_all"],
            "direction_filled": version_agg["direction_filled"],
            "execution": version_agg["execution"],
        }
    aggregated["by_eval_version"] = breakdown

    return {
        "schema_version": EVAL_VERSION,
        "stats_version": STATS_VERSION,
        "eval_version": eval_version,
        "row_count": len(selected_rows),
        "available_eval_versions": _eval_version_counts(all_rows),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "aggregated": aggregated,
    }


# ═══════════════════════════════════════════════════════
# PERSISTENCIA
# ═══════════════════════════════════════════════════════

def _atomic_write(path: str, content: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".jsonl")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _merge_eval_rows_for_entry(existing_rows: list[dict] | None,
                               new_rows: list[dict]) -> list[dict]:
    """Conserva filas de otras `eval_version` y reemplaza las de `new_rows`."""
    new = [r for r in new_rows if isinstance(r, dict)]
    new_versions = {r.get("eval_version") for r in new}
    preserved = [
        r for r in (existing_rows or [])
        if isinstance(r, dict) and r.get("eval_version") not in new_versions
    ]
    return preserved + new


def write_back_calls(path: str, entries: list[dict], results: list[dict]) -> None:
    """Actualiza `evaluated` y `eval` en calls.jsonl (escritura atómica).

    Conserva en `eval[]` las filas de otras `eval_version`; solo reemplaza las
    de las versiones presentes en `results`.
    """
    by_key = defaultdict(list)
    for r in results:
        key = r.get("call_id") or r.get("timestamp")
        by_key[key].append(r)

    lines_out = []
    for e in entries:
        key = e.get("call_id") or e.get("timestamp")
        if key in by_key:
            e["evaluated"] = True
            e["eval"] = _merge_eval_rows_for_entry(
                e.get("eval"), by_key[key])
        lines_out.append(json.dumps(e, default=str, ensure_ascii=False))

    _atomic_write(path, "\n".join(lines_out) + "\n")


def load_eval_results(path: str) -> list[dict]:
    """Carga filas v2/v3 (las v1 tenían el bug de horizonte).

    Se conservan las v2 y v3 para no perder el histórico; cada consumidor debe
    separar/filtrar por `eval_version` (ver `build_perf_payload`).
    """
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("eval_version") in (2, EVAL_VERSION):
                rows.append(r)
    return rows


def merge_eval_results(existing: list[dict], new: list[dict]) -> list[dict]:
    """Fusiona por (call_id|timestamp, asset, eval_version) sin pisar versiones."""
    merged = {}
    for r in existing + new:
        key = (
            r.get("call_id") or r.get("timestamp"),
            r.get("asset"),
            r.get("eval_version"),
        )
        merged[key] = r
    return sorted(
        merged.values(),
        key=lambda r: (
            r.get("timestamp") or "",
            r.get("asset") or "",
            r.get("eval_version") or 0,
        ),
    )


def write_eval_results(path: str, rows: list[dict]) -> None:
    payload = "\n".join(
        json.dumps(r, default=str, ensure_ascii=False) for r in rows
    )
    _atomic_write(path, payload + ("\n" if payload else ""))
