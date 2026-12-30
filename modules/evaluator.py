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
from modules.validation import (
    levels_valid as _shared_levels_valid,
    normalize_probability,
    row_probability_pct,
)

logger = logging.getLogger("MarketBrief")

# v4 (2026-12-30): las operaciones llenadas que no tocan stop ni TP se cierran
# a mercado al final del horizonte (outcome="none", exit_reason="horizon_close").
# v5 (2026-12-30): clasificación direccional win/loss/flat con banda simétrica
# (direction_result) y universos direction_all / direction_filled.
# v6 (2026-12-30): ventana exacta sin look-ahead (velas cerradas <= window_end),
# cobertura mínima, historia de perpetuos Binance→Bybit→OKX→yfinance spot
# marcada con history_source/instrument_type y basis_warning.
# v7 (2026-12-30): orden intravela conservador (stop primero; en la vela de
# fill no se evalúa TP; TP2 informativo y fuera de la contabilidad).
# v8 (2026-12-30): resolución intravela 15m con fallback a 1h/1d; cada fila
# guarda bar_interval y el R se desglosa por resolución (by_bar_interval).
# v9 (2026-12-30): dirección solo si `decision` es accionable (inferencia por
# entry/stop únicamente en esquemas legacy explícitos) y `levels_valid`
# compartido con el motor de decisión.
# v10 (2026-12-30): calibración sobre el mismo subconjunto n que declaró
# probability; contrato probability 0-100 (fracción solo legacy); confidence
# original sin sobrescribir en decision_engine.
EVAL_VERSION = 10

# Estadística agregada (Wilson 95 %, muestra mínima, líneas base y muestra no
# solapada por activo). No cambia las fórmulas por fila, por eso no sube
# EVAL_VERSION.
# v2 (2026-12-30): añade estimación no solapada (greedy por activo) con n_eff.
STATS_VERSION = 2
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

BINANCE_FUTURES_BASE = "https://fapi.binance.com"
BYBIT_BASE = "https://api.bybit.com"
OKX_BASE = "https://www.okx.com"

# Cobertura mínima para activos 24/7 (cripto) sobre la ventana exacta.
MIN_COVERAGE_RATIO = 0.85

ACTIONABLE = ("LONG", "SHORT")

_tier_order = {"P": 0, "M": 1, "W": 2}


def _to_float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _asset_cfg(asset: str) -> dict:
    return ASSET_EVAL_CONFIG.get(asset.upper(), {})


def _interval_delta(interval: str | None) -> timedelta:
    """Duración de una vela tipo '1h', '15m', '1d'."""
    text = (interval or "1h").strip().lower()
    try:
        if text.endswith("m"):
            return timedelta(minutes=int(text[:-1]))
        if text.endswith("h"):
            return timedelta(hours=int(text[:-1]))
        if text.endswith("d"):
            return timedelta(days=int(text[:-1]))
    except ValueError:
        pass
    return timedelta(hours=1)


def _bybit_interval(interval: str) -> str:
    text = (interval or "1h").strip().lower()
    return {"1h": "60", "4h": "240", "1d": "D", "15m": "15", "5m": "5"}.get(
        text, "60"
    )


def _okx_bar(interval: str) -> str:
    text = (interval or "1h").strip().lower()
    return {"1h": "1H", "4h": "4H", "1d": "1D", "15m": "15m", "5m": "5m"}.get(
        text, "1H"
    )


def _okx_swap_inst(asset: str) -> str:
    base = BINANCE_HISTORY_PAIRS[asset]
    if base.endswith("USDT"):
        base = base[:-4]
    return f"{base}-USDT-SWAP"


def _yf_instrument_type(asset: str, cfg: dict) -> str:
    ticker = cfg.get("yf", "")
    if cfg.get("unit") == "pp":
        return "yield_index" if ticker.startswith("^") else "yield_future"
    if ticker.endswith("=F"):
        return "futures"
    if ticker.startswith("^") or ticker == "DX-Y.NYB":
        return "index"
    return "unknown"


def _binance_futures_klines(asset: str, start: datetime,
                            end: datetime, interval: str = "1h") -> list[dict]:
    """Klines de Binance USDⓈ-M Futures (perp) con paginación."""
    pair = BINANCE_HISTORY_PAIRS[asset]
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    delta = _interval_delta(interval)
    rows = []
    cursor = start_ms

    while cursor < end_ms:
        r = requests.get(
            f"{BINANCE_FUTURES_BASE}/fapi/v1/klines",
            params={
                "symbol": pair,
                "interval": interval,
                "startTime": cursor,
                "endTime": end_ms,
                "limit": 1000,
            },
            timeout=15,
        )
        if r.status_code != 200:
            raise RuntimeError(f"binance futures HTTP {r.status_code}")
        payload = r.json()
        if not payload:
            break
        last_open = cursor
        for k in payload:
            open_ms = int(k[0])
            open_ts = datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
            rows.append({
                "ts": open_ts,
                "close_ts": open_ts + delta,
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
            })
            last_open = max(last_open, open_ms)
        if last_open < cursor:
            break
        cursor = last_open + 1

    rows.sort(key=lambda r: r["ts"])
    return rows


def _bybit_klines(asset: str, start: datetime, end: datetime,
                  interval: str = "1h") -> list[dict]:
    """Klines de Bybit linear perpetual (USDT) con paginación."""
    symbol = BINANCE_HISTORY_PAIRS[asset]
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    delta = _interval_delta(interval)
    rows_by_ts = {}
    cursor = start_ms

    while cursor < end_ms:
        r = requests.get(
            f"{BYBIT_BASE}/v5/market/kline",
            params={
                "category": "linear",
                "symbol": symbol,
                "interval": _bybit_interval(interval),
                "start": cursor,
                "end": end_ms,
                "limit": 1000,
            },
            timeout=15,
        )
        if r.status_code != 200:
            raise RuntimeError(f"bybit HTTP {r.status_code}")
        data = (r.json().get("result") or {}).get("list") or []
        if not data:
            break
        max_open = cursor
        for item in data:
            open_ms = int(item[0])
            if open_ms < start_ms or open_ms > end_ms:
                continue
            open_ts = datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
            rows_by_ts[open_ms] = {
                "ts": open_ts,
                "close_ts": open_ts + delta,
                "high": float(item[2]),
                "low": float(item[3]),
                "close": float(item[4]),
            }
            max_open = max(max_open, open_ms)
        if max_open < cursor or max_open >= end_ms:
            break
        cursor = max_open + 1

    rows = sorted(rows_by_ts.values(), key=lambda r: r["ts"])
    return rows


def _okx_swap_klines(asset: str, start: datetime, end: datetime,
                     interval: str = "1h") -> list[dict]:
    """Klines de OKX USDT Swap via history-candles (paginado hacia atrás)."""
    inst = _okx_swap_inst(asset)
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    delta = _interval_delta(interval)
    rows_by_ts = {}
    cursor = end_ms

    for _ in range(200):
        r = requests.get(
            f"{OKX_BASE}/api/v5/market/history-candles",
            params={
                "instId": inst,
                "bar": _okx_bar(interval),
                "after": cursor,
                "limit": 100,
            },
            timeout=15,
        )
        if r.status_code != 200:
            raise RuntimeError(f"okx HTTP {r.status_code}")
        data = r.json().get("data") or []
        if not data:
            break
        min_open = cursor
        for item in data:
            open_ms = int(item[0])
            if open_ms < start_ms or open_ms > end_ms:
                continue
            open_ts = datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
            rows_by_ts[open_ms] = {
                "ts": open_ts,
                "close_ts": open_ts + delta,
                "high": float(item[2]),
                "low": float(item[3]),
                "close": float(item[4]),
            }
            min_open = min(min_open, open_ms)
        if min_open >= cursor or min_open <= start_ms:
            break
        cursor = min_open

    return sorted(rows_by_ts.values(), key=lambda r: r["ts"])


def _yf_klines(ticker: str, start: datetime, end: datetime,
               interval: str = "1h") -> list[dict]:
    # yfinance trata `end` como exclusivo: sumamos un día para incluir el cierre.
    end_inclusive = (end + timedelta(days=1)).strftime("%Y-%m-%d")
    delta = _interval_delta(interval)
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
        rows.append({
            "ts": ts, "close_ts": ts + delta,
            "high": high, "low": low, "close": close,
        })

    rows.sort(key=lambda r: r["ts"])
    return rows


def fetch_history(asset: str, start: datetime, end: datetime,
                  *, interval: str | None = None, return_meta: bool = False):
    """Devuelve velas (ts, close_ts, high, low, close) entre start y end.

    `interval` por defecto es el de `ASSET_EVAL_CONFIG` (`1h`, o `1d` yields).
    Prioridad cripto: Binance Futures (perp) → Bybit linear perp → OKX USDT
    Swap → yfinance spot (último recurso, se marca `instrument_type="spot"`).
    Tradicionales: yfinance (fuente `yfinance`, instrumento según ticker).
    Con `return_meta=True` devuelve `(rows, {"source", "instrument_type"})`.
    """
    asset = asset.upper().strip()
    cfg = _asset_cfg(asset)
    interval = interval or cfg.get("interval", "1h")

    def _result(rows, source, instrument):
        if return_meta:
            return rows, {"source": source, "instrument_type": instrument}
        return rows

    if asset in BINANCE_HISTORY_PAIRS:
        for source, instrument, fetcher in (
            ("binance_futures", "perp",
             lambda: _binance_futures_klines(asset, start, end, interval)),
            ("bybit_linear", "perp",
             lambda: _bybit_klines(asset, start, end, interval)),
            ("okx_swap", "perp",
             lambda: _okx_swap_klines(asset, start, end, interval)),
        ):
            try:
                rows = fetcher()
                if rows:
                    return _result(rows, source, instrument)
            except Exception as e:
                logger.warning(f"  [eval] Sin historia {source} para {asset}: {e}")
        fallback = cfg.get("yf_fallback")
        if fallback:
            try:
                rows = _yf_klines(fallback, start, end, interval=interval)
                if rows:
                    return _result(rows, "yfinance_spot", "spot")
            except Exception as e:
                logger.warning(f"  [eval] Sin fallback yfinance para {asset}: {e}")
        return _result([], "none", None)

    if asset in YF_HISTORY_TICKERS:
        try:
            rows = _yf_klines(
                YF_HISTORY_TICKERS[asset], start, end, interval=interval,
            )
            if rows:
                return _result(
                    rows, "yfinance", _yf_instrument_type(asset, cfg))
        except Exception as e:
            logger.warning(f"  [eval] Sin historia yfinance para {asset}: {e}")
        return _result([], "none", None)

    return _result([], "none", None)


def _bar_close_ts(bar: dict, delta: timedelta) -> datetime | None:
    cts = bar.get("close_ts")
    if isinstance(cts, datetime):
        return cts
    ts = bar.get("ts")
    if isinstance(ts, datetime):
        return ts + delta
    return None


def _select_window_bars(hist: list[dict] | None, window_start: datetime,
                        window_end: datetime, cfg: dict,
                        is_crypto: bool,
                        interval: str | None = None
                        ) -> tuple[list[dict], float, bool]:
    """Selecciona velas completamente cerradas dentro de la ventana exacta.

    - TF intradía (1h/15m): solo velas con `ts >= window_start` y
      `close_ts <= window_end` (excluye barras parciales al inicio y al final).
    - TF diario (1d): velas cuyo cierre cae dentro de (window_start, window_end]
      y abren antes de window_end (limitación del TF diario para yields).
    - Cobertura: para cripto 24/7 exige `coverage >= MIN_COVERAGE_RATIO`;
      para tradicionales basta al menos una vela cerrada (los cierres por
      sesión/festivo no se penalizan; ver docs/FORMULAS.md).
    """
    delta = _interval_delta(interval or cfg.get("interval", "1h"))
    window_seconds = (window_end - window_start).total_seconds()
    window_bars: list[dict] = []
    for bar in hist or []:
        if not isinstance(bar, dict):
            continue
        ts = bar.get("ts")
        cts = _bar_close_ts(bar, delta)
        if not isinstance(ts, datetime) or cts is None:
            continue
        if delta >= timedelta(days=1):
            in_window = (cts <= window_end and cts > window_start
                         and ts < window_end)
        else:
            in_window = (ts >= window_start and cts <= window_end)
        if in_window:
            row = dict(bar)
            row["close_ts"] = cts
            window_bars.append(row)

    window_bars.sort(key=lambda b: b["ts"])
    if window_seconds > 0:
        covered = sum(
            (_bar_close_ts(b, delta) - b["ts"]).total_seconds()
            for b in window_bars
        )
        coverage = min(1.0, covered / window_seconds)
    else:
        coverage = 0.0

    if is_crypto:
        coverage_ok = bool(window_bars) and coverage >= MIN_COVERAGE_RATIO
    else:
        coverage_ok = bool(window_bars)
    return window_bars, round(coverage, 3), coverage_ok


def _choose_window_history(candidates: dict, window_start: datetime,
                           window_end: datetime, cfg: dict,
                           is_crypto: bool) -> tuple[list[dict], float, bool, dict, str]:
    """Elige la mejor resolución disponible para la ventana de un call.

    `candidates` está en orden de preferencia: `{interval: (hist, meta)}`.
    Devuelve `(bars, coverage, coverage_ok, meta, interval)`. Si ninguna
    resolución alcanza `coverage_ok`, devuelve la de mayor cobertura para
    reportar el motivo.
    """
    best = None
    for interval, value in (candidates or {}).items():
        if isinstance(value, (tuple, list)) and len(value) == 2:
            hist, meta = value
        else:
            hist, meta = value, {}
        bars, coverage, coverage_ok = _select_window_bars(
            hist, window_start, window_end, cfg, is_crypto,
            interval=interval)
        candidate = (bars, coverage, coverage_ok, meta or {}, interval)
        if coverage_ok:
            return candidate
        if best is None or coverage > best[1]:
            best = candidate
    if best is not None:
        return best
    return [], 0.0, False, {}, cfg.get("interval", "1h")


def _basis_warning(history_instrument: str | None,
                   snapshot_instrument: str | None) -> bool:
    """True si historia y snapshot mezclan spot con perp/futuros sin etiquetar."""
    hist = (history_instrument or "").lower()
    snap = (snapshot_instrument or "").lower()
    if not hist or hist == "unknown":
        return False
    if hist == "spot":
        return snap != "spot"
    if snap == "spot":
        return True
    if snap and snap not in ("unknown",):
        return hist != snap
    return False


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


def infer_direction(decision, entry: float | None, stop: float | None,
                    *, legacy_schema: bool = False) -> str | None:
    """Dirección operativa.

    `decision` normalizada manda: solo LONG/SHORT son accionables;
    WAIT/NO TRADE o cualquier texto libre (p.ej. "sit on hands") devuelven
    None. La inferencia por `entry`/`stop` queda restringida a esquemas
    legacy explícitos (`legacy_schema=True`) y a decision ausente/vacía.
    """
    raw_empty = decision is None or (
        isinstance(decision, str) and not decision.strip()
    )
    d = normalize_decision(decision)
    if d in ACTIONABLE:
        return d
    if raw_empty and legacy_schema and entry is not None and stop is not None:
        if stop < entry:
            return "LONG"
        if stop > entry:
            return "SHORT"
    return None


def _is_legacy_direction_call(entry: dict, call: dict) -> bool:
    """True solo para esquemas legacy identificados explícitamente."""
    pv = str(entry.get("prompt_version") or "").strip().lower()
    psv = str(entry.get("prompt_schema_version") or "").strip()
    schema = entry.get("schema_version")
    if pv.startswith("v2") or psv.startswith("2"):
        return False
    if pv.startswith("v1"):
        return True
    if isinstance(schema, int) and schema < 3:
        return True
    setup = call.get("setup")
    return bool(isinstance(setup, str) and setup.strip() and not pv)


def _levels_for(direction: str, entry: float, stop: float,
                tp1: float | None, tp2: float | None) -> tuple[bool, str]:
    """Valida niveles con la función pura compartida; devuelve motivo legible."""
    if _shared_levels_valid(direction, entry, stop, tp1, tp2):
        return True, ""
    if entry is None or stop is None or entry <= 0 or stop <= 0:
        return False, "entry/stop inválidos"
    if direction == "LONG":
        if stop >= entry:
            return False, "LONG con stop >= entry"
        if tp1 is not None and tp1 <= entry:
            return False, "LONG con tp1 <= entry"
        if tp2 is not None and tp2 <= entry:
            return False, "LONG con tp2 <= entry"
        return False, "LONG con tp2 <= tp1"
    if stop <= entry:
        return False, "SHORT con stop <= entry"
    if tp1 is not None and tp1 >= entry:
        return False, "SHORT con tp1 >= entry"
    if tp2 is not None and tp2 >= entry:
        return False, "SHORT con tp2 >= entry"
    return False, "SHORT con tp2 >= tp1"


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
                        horizon_hours: int = 24,
                        legacy_direction_inference: bool = False) -> dict:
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
    direction = infer_direction(
        call.get("decision"), entry, stop,
        legacy_schema=legacy_direction_inference,
    )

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
        just_filled = False

        if not filled:
            # Fill si el precio operó la zona de entrada (o el nivel único).
            if entry_low is not None and entry_high is not None:
                in_zone = (lo <= entry_high and hi >= entry_low)
            else:
                in_zone = (lo <= entry <= hi)
            if in_zone:
                filled = True
                just_filled = True
            else:
                continue

        # v7 (conservador, sin orden intravela):
        # 1) El stop se comprueba primero y gana cualquier empate en la vela.
        # 2) En la vela de fill no se evalúa TP1: su toque pudo ser anterior a
        #    la entrada (orden high/low desconocido). El objetivo solo cuenta en
        #    velas posteriores al fill.
        # 3) TP2 es informativo (rr_calc_tp2); la posición cierra 100 % en TP1.
        if direction == "LONG":
            if lo <= stop:
                outcome = "stop"
                break
            if not just_filled and tp1 is not None and hi >= tp1:
                outcome = "tp1"
                break
        else:
            if hi >= stop:
                outcome = "stop"
                break
            if not just_filled and tp1 is not None and lo <= tp1:
                outcome = "tp1"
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
        result["r_realized"] = (
            round(rr_tp1 - cost_r, 3) if rr_tp1 is not None else None
        )

    return result


def evaluate_call(entry: dict, histories: dict, horizon_hours: int = 24,
                  latest_prices: dict = None,
                  histories_meta: dict | None = None,
                  histories_by_interval: dict | None = None) -> list[dict]:
    """Evalúa todas las entradas de activos de un call del logbook."""
    structured = normalize_structured(entry.get("structured"))
    assets = (structured or {}).get("assets") or {}
    snap = entry.get("snapshot") or {}
    snap_prices = snap.get("prices", {})
    instruments_snap = snap.get("instruments") or {}
    histories_meta = histories_meta or {}
    histories_by_interval = histories_by_interval or {}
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
    complete_clock = datetime.now(timezone.utc) >= window_end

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

        alias_upper = alias.upper()
        hist = histories.get(alias_upper)
        cfg = _asset_cfg(alias)
        is_crypto = alias_upper in BINANCE_HISTORY_PAIRS
        candidates = histories_by_interval.get(alias_upper)
        if candidates:
            window_bars, coverage, coverage_ok, meta, bar_interval = (
                _choose_window_history(
                    candidates, window_start, window_end, cfg, is_crypto)
            )
        else:
            bar_interval = cfg.get("interval", "1h")
            window_bars, coverage, coverage_ok = _select_window_bars(
                hist, window_start, window_end, cfg, is_crypto,
                interval=bar_interval)
            meta = histories_meta.get(alias_upper) or {}
        complete = complete_clock and coverage_ok

        r = evaluate_asset_call(
            alias_upper, call, sp, window_bars,
            complete=complete, horizon_hours=horizon_hours,
            legacy_direction_inference=_is_legacy_direction_call(entry, call),
        )
        if complete_clock and (hist or candidates) and not coverage_ok:
            if is_crypto:
                r["reason"] = (
                    "cobertura insuficiente en la ventana "
                    f"({coverage:.2f} < {MIN_COVERAGE_RATIO}, {bar_interval})"
                )
            else:
                r["reason"] = "sin velas cerradas en la ventana"
        r["bar_interval"] = bar_interval

        history_instrument = meta.get("instrument_type")
        snapshot_instrument = (
            instruments_snap.get(alias)
            or instruments_snap.get(internal)
            or "unknown"
        )
        basis_warning = (
            _basis_warning(history_instrument, snapshot_instrument)
            if is_crypto else False
        )
        r["history_source"] = meta.get("source")
        r["history_instrument"] = history_instrument
        r["snapshot_instrument"] = snapshot_instrument
        r["basis_warning"] = basis_warning
        r["coverage"] = coverage
        r["window_start"] = window_start.isoformat()
        r["window_end"] = window_end.isoformat()
        if basis_warning:
            r["execution_excluded"] = "basis_warning"
            r["r_realized"] = None

        r["timestamp"] = ts
        r["call_id"] = call_id
        r["session"] = entry.get("session", "unknown")
        r["prompt_version"] = entry.get("prompt_version", "unknown")
        r["eval_version"] = EVAL_VERSION

        legacy_flag = _is_legacy_direction_call(entry, call)
        pct, pstatus = normalize_probability(
            call.get("probability"), legacy=legacy_flag)
        r["probability_status"] = pstatus
        if pct is not None:
            r["probability_pct"] = pct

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


def _row_ts_utc(r: dict) -> datetime | None:
    value = r.get("timestamp")
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _select_non_overlapping_rows(rows: list[dict]) -> list[dict]:
    """Greedy cronológico para UN activo: ventana [ts, ts+horizon).

    Selecciona una fila si su `timestamp` es >= fin de la última ventana
    seleccionada (horizonte de la fila, default 24h). Filas sin timestamp
    válido se excluyen de la muestra no solapada.
    """
    indexed = []
    for idx, r in enumerate(rows):
        ts = _row_ts_utc(r)
        if ts is not None:
            indexed.append((ts, idx, r))
    indexed.sort(key=lambda item: (item[0], item[1]))

    selected = []
    last_end = None
    for ts, _, r in indexed:
        if last_end is not None and ts < last_end:
            continue
        selected.append(r)
        horizon = _to_float(r.get("horizon_hours")) or 24.0
        last_end = ts + timedelta(hours=horizon)
    return selected


def _select_non_overlapping_by_asset(rows: list[dict]) -> list[dict]:
    by_asset = defaultdict(list)
    for r in rows:
        by_asset[r.get("asset", "?")].append(r)
    selected = []
    for asset_rows in by_asset.values():
        selected.extend(_select_non_overlapping_rows(asset_rows))
    return selected


def _non_overlap_block(rows: list[dict], prev_map: dict[int, str | None],
                       rule: str, per_asset: bool = False) -> dict:
    selected = (
        _select_non_overlapping_by_asset(rows)
        if per_asset else _select_non_overlapping_rows(rows)
    )
    block = _direction_block(selected, prev_map)
    block["rule"] = rule
    block["n_calls"] = len(rows)
    block["n_eff"] = block["n"]
    return block


def _bucket_probability_pct(pct: float | None) -> str:
    if pct is None:
        return "n/d"
    if pct < 50:
        return "<50%"
    if pct < 60:
        return "50-60%"
    if pct < 70:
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
        lambda: {"tp1": 0, "stop": 0,
                 "no_fill": 0, "pending": 0, "none": 0})
    asset_r = defaultdict(list)
    execution = {"tp1": 0, "stop": 0,
                 "no_fill": 0, "pending": 0, "none": 0}
    bar_exec = defaultdict(
        lambda: {"tp1": 0, "stop": 0,
                 "no_fill": 0, "pending": 0, "none": 0})
    bar_r = defaultdict(list)
    r_values = []
    probs = []
    brier_terms = []
    cal_hits = 0
    cal_misses = 0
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
        prob_pct = row_probability_pct(r)
        _add(by_probability[_bucket_probability_pct(prob_pct)], r.get("hit"))
        _add(by_confidence[_bucket_confidence(
            r.get("confidence_declared"))], r.get("hit"))
        _add(by_quality[r.get("signal_quality") or "n/d"], r.get("hit"))
        _add(by_setup_score[_bucket_setup_score(
            r.get("setup_score_declared"))], r.get("hit"))
        _add(by_risk_atr[_bucket_risk_atr(
            r.get("f_risk_atr"))], r.get("hit"))
        _add(by_bias[_bucket_bias(r.get("f_bias_score"))], r.get("hit"))

        bar_interval = r.get("bar_interval") or "unknown"
        outcome = r.get("outcome")
        if outcome:
            execution[outcome] = execution.get(outcome, 0) + 1
            asset_exec[asset][outcome] = asset_exec[asset].get(outcome, 0) + 1
            bar_exec[bar_interval][outcome] = (
                bar_exec[bar_interval].get(outcome, 0) + 1
            )

        r_realized = _to_float(r.get("r_realized"))
        if r_realized is not None:
            r_values.append(r_realized)
            asset_r[asset].append(r_realized)
            bar_r[bar_interval].append(r_realized)

        if prob_pct is not None and r.get("hit") is not None:
            p = prob_pct / 100.0
            probs.append(p)
            y = 1.0 if r.get("hit") is True else 0.0
            brier_terms.append((p - y) ** 2)
            if r.get("hit") is True:
                cal_hits += 1
            else:
                cal_misses += 1

    calibration = None
    if probs:
        cal_total = cal_hits + cal_misses
        calibration = {
            "probability": round(sum(probs) / len(probs) * 100, 1),
            "actual": (
                round(cal_hits / cal_total * 100, 1) if cal_total else None
            ),
            "brier": round(sum(brier_terms) / len(brier_terms), 4),
            "n": len(probs),
            "n_hits": cal_hits,
            "n_misses": cal_misses,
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
        asset_all = _direction_block(
            asset_direction_all_rows.get(asset, []), prev_map)
        asset_all["non_overlap"] = _non_overlap_block(
            asset_direction_all_rows.get(asset, []), prev_map,
            "greedy_no_overlap_by_asset")
        stats["direction_all"] = asset_all
        asset_filled = _direction_block(
            asset_direction_filled_rows.get(asset, []), prev_map)
        asset_filled["non_overlap"] = _non_overlap_block(
            asset_direction_filled_rows.get(asset, []), prev_map,
            "greedy_no_overlap_by_asset")
        stats["direction_filled"] = asset_filled
        asset_payload[asset] = stats

    execution["r_sum"] = round(sum(r_values), 2) if r_values else None
    execution["r_mean"] = (
        round(sum(r_values) / len(r_values), 3) if r_values else None
    )
    execution["n_r"] = len(r_values)

    by_bar = {}
    for bar_interval, counts in sorted(bar_exec.items()):
        rs = bar_r.get(bar_interval) or []
        entry = dict(counts)
        entry["r_sum"] = round(sum(rs), 2) if rs else None
        entry["r_mean"] = round(sum(rs) / len(rs), 3) if rs else None
        entry["n_r"] = len(rs)
        by_bar[bar_interval] = entry
    execution["by_bar_interval"] = by_bar

    def _buckets(source):
        return {k: {**v, "hit_rate": _rate(v)} for k, v in source.items()}

    dir_all = _direction_block(direction_all_rows, prev_map)
    dir_all["non_overlap"] = _non_overlap_block(
        direction_all_rows, prev_map,
        "union_greedy_no_overlap_by_asset", per_asset=True)
    dir_filled = _direction_block(direction_filled_rows, prev_map)
    dir_filled["non_overlap"] = _non_overlap_block(
        direction_filled_rows, prev_map,
        "union_greedy_no_overlap_by_asset", per_asset=True)

    return {
        "overall": overall,
        "bias": bias_overall,
        "direction_all": dir_all,
        "direction_filled": dir_filled,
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
    """Carga filas con eval_version >= 2 (las v1 tenían el bug de horizonte).

    Conserva todas las versiones históricas (v2, v3, …, EVAL_VERSION) para no
    perder datos; cada consumidor debe filtrar por `eval_version`.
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
            version = r.get("eval_version")
            if (isinstance(version, (int, float))
                    and not isinstance(version, bool)
                    and int(version) >= 2):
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
