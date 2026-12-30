"""Estructura SMC/ICT determinista para BTCUSDT en modo sombra (S2).

Observación pura sobre velas cerradas (4H/1H/15M): swings fractales, tendencia
estructural, último BOS/CHoCH, order block, FVG y barridos de liquidez. No se
inyecta al prompt ni modifica el motor de decisión, el evaluador o los
entregables.

Definiciones:
- Swing: fractal con `SWING_WING=2` velas estrictamente menores/mayores a cada
  lado (`high` o `low`); solo cuenta si sus velas derechas ya cerraron.
- Tendencia: alcista si los dos últimos swing highs y lows son crecientes;
  bajista si ambos son decrecientes; si no, `ranging`.
- Último evento: último cierre (últimas `EVENT_LOOKBACK=20` velas) que rompe
  causalmente el último swing high/low confirmado antes de esa vela. Es `BOS`
  si el swing roto no cambia la dirección respecto al swing previo del mismo
  lado (high roto >= anterior; low roto <= anterior); si no, `CHoCH`.
- Order block: última vela opuesta antes del evento (hasta `OB_LOOKBACK=10`
  velas atrás); zona `[low, high]`, `mitigated` si alguna vela posterior la
  solapa.
- FVG: patrón de 3 velas: alcista si `low[i] > high[i-2]` (zona
  `[high[i-2], low[i]]`); bajista si `high[i] < low[i-2]` (zona
  `[high[i], low[i-2]]`). Se devuelven hasta `FVG_LIMIT=3` no mitigados más
  recientes (más reciente primero).
- Sweep: en las últimas `SWEEP_LOOKBACK=5` velas, mecha que supera el swing
  confirmado disponible en esa vela (sin look-ahead) y cierre dentro.
"""

from __future__ import annotations

import math

SMC_STRUCTURE_VERSION = "1.0"

SMC_TIMEFRAMES = ("4h", "1h", "15m")
MAX_BARS = 300
MIN_BARS = 10
SWING_WING = 2
EVENT_LOOKBACK = 20
OB_LOOKBACK = 10
FVG_LIMIT = 3
SWEEP_LOOKBACK = 5
PRICE_DECIMALS = 8


def _round_price(value: float) -> float:
    return round(float(value), PRICE_DECIMALS)


def _parse_bars(rows) -> list[dict]:
    """Normaliza filas OHLCV (lista o dict) a dicts numéricos finitos."""
    bars: list[dict] = []
    for row in rows or []:
        try:
            if isinstance(row, dict):
                o = float(row.get("open"))
                h = float(row.get("high"))
                l = float(row.get("low"))
                c = float(row.get("close"))
            else:
                o = float(row[1])
                h = float(row[2])
                l = float(row[3])
                c = float(row[4])
        except (TypeError, ValueError, IndexError):
            continue
        if not all(math.isfinite(v) for v in (o, h, l, c)):
            continue
        bars.append({"open": o, "high": h, "low": l, "close": c})
    return bars[-MAX_BARS:]


def _find_swings(bars: list[dict], wing: int = SWING_WING
                 ) -> tuple[list[dict], list[dict]]:
    """Devuelve (swings_high, swings_low) con índice y precio, en orden."""
    highs: list[dict] = []
    lows: list[dict] = []
    n = len(bars)
    for i in range(wing, n - wing):
        hi = bars[i]["high"]
        lo = bars[i]["low"]
        left = range(i - wing, i)
        right = range(i + 1, i + wing + 1)
        if (all(hi > bars[j]["high"] for j in left)
                and all(hi > bars[j]["high"] for j in right)):
            highs.append({"index": i, "price": hi})
        if (all(lo < bars[j]["low"] for j in left)
                and all(lo < bars[j]["low"] for j in right)):
            lows.append({"index": i, "price": lo})
    return highs, lows


def _confirmed_swings(swings: list[dict], bar_index: int,
                      wing: int = SWING_WING) -> list[dict]:
    """Swings cuyo lado derecho ya cerró en o antes de `bar_index`."""
    return [s for s in swings if s["index"] + wing <= bar_index]


def _serialize_swings(swings: list[dict], n: int) -> list[dict]:
    recent = swings[-2:][::-1]
    return [
        {"price": _round_price(s["price"]), "bars_ago": n - 1 - s["index"]}
        for s in recent
    ]


def _find_last_event(bars: list[dict], highs: list[dict], lows: list[dict],
                     wing: int = SWING_WING) -> dict | None:
    """Último BOS/CHoCH causal en las últimas `EVENT_LOOKBACK` velas."""
    n = len(bars)
    start = max(0, n - EVENT_LOOKBACK)
    last: dict | None = None
    for b in range(start, n):
        close = bars[b]["close"]
        conf_highs = _confirmed_swings(highs, b, wing)
        conf_lows = _confirmed_swings(lows, b, wing)
        if conf_highs:
            broken = conf_highs[-1]
            if close > broken["price"]:
                prev_price = (
                    conf_highs[-2]["price"] if len(conf_highs) >= 2 else None
                )
                kind = (
                    "BOS" if prev_price is None
                    or broken["price"] >= prev_price else "CHoCH"
                )
                last = {
                    "bar_index": b,
                    "kind": kind,
                    "direction": "up",
                    "level": broken["price"],
                }
        if conf_lows:
            broken = conf_lows[-1]
            if close < broken["price"]:
                prev_price = (
                    conf_lows[-2]["price"] if len(conf_lows) >= 2 else None
                )
                kind = (
                    "BOS" if prev_price is None
                    or broken["price"] <= prev_price else "CHoCH"
                )
                last = {
                    "bar_index": b,
                    "kind": kind,
                    "direction": "down",
                    "level": broken["price"],
                }
    return last


def _order_block(bars: list[dict], event: dict | None) -> dict | None:
    """Order block previo al último evento (zona low/high + mitigación)."""
    if event is None:
        return None
    b = event["bar_index"]
    up = event["direction"] == "up"
    start = max(0, b - OB_LOOKBACK)
    for j in range(b - 1, start - 1, -1):
        bar = bars[j]
        opposite = (bar["close"] < bar["open"] if up
                    else bar["close"] > bar["open"])
        if not opposite:
            continue
        low, high = bar["low"], bar["high"]
        mitigated = any(
            bars[k]["low"] <= high and bars[k]["high"] >= low
            for k in range(b + 1, len(bars))
        )
        return {
            "direction": "bullish" if up else "bearish",
            "low": _round_price(low),
            "high": _round_price(high),
            "bars_ago": len(bars) - 1 - j,
            "mitigated": mitigated,
        }
    return None


def _fvgs(bars: list[dict]) -> list[dict]:
    """Últimos FVG no mitigados (hasta `FVG_LIMIT`, más reciente primero)."""
    n = len(bars)
    found: list[dict] = []
    for i in range(2, n):
        low, high = None, None
        direction = None
        if bars[i]["low"] > bars[i - 2]["high"]:
            direction = "bullish"
            low, high = bars[i - 2]["high"], bars[i]["low"]
        elif bars[i]["high"] < bars[i - 2]["low"]:
            direction = "bearish"
            low, high = bars[i]["high"], bars[i - 2]["low"]
        if direction is None:
            continue
        mitigated = any(
            bars[k]["low"] <= high and bars[k]["high"] >= low
            for k in range(i + 1, n)
        )
        if mitigated:
            continue
        found.append({
            "direction": direction,
            "low": _round_price(low),
            "high": _round_price(high),
            "bars_ago": n - 1 - i,
        })
    return found[-FVG_LIMIT:][::-1]


def _sweeps(bars: list[dict], highs: list[dict], lows: list[dict],
            wing: int = SWING_WING) -> dict:
    """Barridos recientes del último swing confirmado (sin look-ahead)."""
    n = len(bars)
    out = {
        "high": {"active": False, "level": None, "bars_ago": None},
        "low": {"active": False, "level": None, "bars_ago": None},
    }
    start = max(wing, n - SWEEP_LOOKBACK)
    for b in range(start, n):
        bar = bars[b]
        conf_highs = _confirmed_swings(highs, b, wing)
        conf_lows = _confirmed_swings(lows, b, wing)
        if conf_highs:
            level = conf_highs[-1]["price"]
            if bar["high"] > level and bar["close"] < level:
                out["high"] = {
                    "active": True,
                    "level": _round_price(level),
                    "bars_ago": n - 1 - b,
                }
        if conf_lows:
            level = conf_lows[-1]["price"]
            if bar["low"] < level and bar["close"] > level:
                out["low"] = {
                    "active": True,
                    "level": _round_price(level),
                    "bars_ago": n - 1 - b,
                }
    return out


def compute_timeframe_structure(rows, timeframe: str = "15m") -> dict:
    """Estructura SMC/ICT de un TF sobre velas cerradas."""
    bars = _parse_bars(rows)
    if not bars:
        return {
            "timeframe": timeframe,
            "available": False,
            "reason": "missing",
            "bars_used": 0,
        }
    if len(bars) < MIN_BARS:
        return {
            "timeframe": timeframe,
            "available": False,
            "reason": f"datos insuficientes ({len(bars)} velas)",
            "bars_used": len(bars),
        }
    n = len(bars)
    highs, lows = _find_swings(bars)
    trend = "ranging"
    if len(highs) >= 2 and len(lows) >= 2:
        hh = highs[-1]["price"] > highs[-2]["price"]
        hl = lows[-1]["price"] > lows[-2]["price"]
        lh = highs[-1]["price"] < highs[-2]["price"]
        ll = lows[-1]["price"] < lows[-2]["price"]
        if hh and hl:
            trend = "bullish"
        elif lh and ll:
            trend = "bearish"
    event = _find_last_event(bars, highs, lows)
    last_event = None
    if event is not None:
        last_event = {
            "kind": event["kind"],
            "direction": event["direction"],
            "level": _round_price(event["level"]),
            "bars_ago": n - 1 - event["bar_index"],
        }
    return {
        "timeframe": timeframe,
        "available": True,
        "bars_used": n,
        "last_close": _round_price(bars[-1]["close"]),
        "trend": trend,
        "swings": {
            "highs": _serialize_swings(highs, n),
            "lows": _serialize_swings(lows, n),
        },
        "last_event": last_event,
        "order_block": _order_block(bars, event),
        "fvgs": _fvgs(bars),
        "sweeps": _sweeps(bars, highs, lows),
    }


def compute_smc_structure(ohlcv_by_tf: dict | None,
                          symbol: str = "BTCUSDT") -> dict:
    """Estructura SMC/ICT para `symbol` en `SMC_TIMEFRAMES`.

    `ohlcv_by_tf` es `{"4h": rows, "1h": rows, "15m": rows}` con velas
    cerradas (listas OHLCV o dicts). No muta la entrada.
    """
    source = ohlcv_by_tf if isinstance(ohlcv_by_tf, dict) else {}
    details: dict[str, dict] = {}
    for tf in SMC_TIMEFRAMES:
        details[tf] = compute_timeframe_structure(source.get(tf), tf)
    available = sum(1 for d in details.values() if d.get("available"))
    if available == len(SMC_TIMEFRAMES):
        status = "ok"
    elif available == 0:
        status = "incomplete"
    else:
        status = "partial"
    return {
        "version": SMC_STRUCTURE_VERSION,
        "symbol": symbol,
        "status": status,
        "timeframes": details,
    }
