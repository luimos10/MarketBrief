"""Señal multi-TF determinista en modo sombra (S1).

Calcula un score por temporalidad (4H/1H/15M) a partir de los indicadores ya
computados sobre velas cerradas y los agrega en una señal `LONG`/`SHORT`/
`NEUTRAL`. Es solo observación: no se inyecta al prompt, no modifica el motor
de decisión ni el evaluador.

Fórmula:
- Por TF: `raw = clamp(0.6 * trend + 0.4 * momentum, -1, 1)`, reutilizando
  `_trend_score` y `_momentum_score` de `bias_engine`.
- Si `ADX14 < 15` (rango): `score = raw * 0.5`; si falta ADX, no se atenúa.
- Agregado: `composite = 0.50*4h + 0.30*1h + 0.20*15m`.
- Dirección: `LONG` si `composite >= 0.20`; `SHORT` si `<= -0.20`; si no,
  `NEUTRAL`. Si falta o falla cualquier TF: `status="incomplete"` y
  `direction=None`.
"""

from __future__ import annotations

from modules.bias_engine import _adx_value, _momentum_score, _trend_score

SHADOW_SIGNAL_VERSION = "1.0"

SHADOW_TIMEFRAMES = ("4h", "1h", "15m")
SHADOW_WEIGHTS = {"4h": 0.50, "1h": 0.30, "15m": 0.20}
SHADOW_DIRECTION_THRESHOLD = 0.20
ADX_RANGE_CUT = 15.0
ADX_RANGE_DAMPING = 0.5
TREND_WEIGHT = 0.6
MOMENTUM_WEIGHT = 0.4


def score_timeframe(indicators: dict | None) -> dict:
    """Puntúa un TF en [-1, +1] con trend+momentum y atenuación por ADX."""
    if not isinstance(indicators, dict) or not indicators:
        return {"available": False, "reason": "missing"}
    if "error" in indicators:
        return {
            "available": False,
            "reason": f"error: {indicators.get('error')}",
        }
    trend = float(_trend_score(indicators))
    momentum = float(_momentum_score(indicators))
    raw = max(-1.0, min(
        1.0, TREND_WEIGHT * trend + MOMENTUM_WEIGHT * momentum))
    adx = _adx_value(indicators)
    damped = adx is not None and adx < ADX_RANGE_CUT
    score = raw * ADX_RANGE_DAMPING if damped else raw
    score = max(-1.0, min(1.0, score))
    return {
        "available": True,
        "trend": round(trend, 4),
        "momentum": round(momentum, 4),
        "score_raw": round(raw, 4),
        "score": round(score, 4),
        "adx14": round(adx, 2) if adx is not None else None,
        "adx_damped": damped,
    }


def direction_from_composite(composite: float) -> str:
    """Clasifica el composite agregado en LONG/SHORT/NEUTRAL."""
    if composite >= SHADOW_DIRECTION_THRESHOLD:
        return "LONG"
    if composite <= -SHADOW_DIRECTION_THRESHOLD:
        return "SHORT"
    return "NEUTRAL"


def compute_shadow_signal(crypto_indicators: dict | None,
                          symbol: str = "BTCUSDT") -> dict:
    """Calcula la señal sombra multi-TF para `symbol`.

    `crypto_indicators` es el dict de indicadores crypto con claves
    `f"{symbol}_{tf}"` (p. ej. `BTCUSDT_4h`). No muta la entrada.
    """
    source = crypto_indicators if isinstance(crypto_indicators, dict) else {}
    details: dict[str, dict] = {}
    for tf in SHADOW_TIMEFRAMES:
        key = f"{symbol}_{tf}"
        details[tf] = score_timeframe(source.get(key))
    all_available = all(d.get("available") for d in details.values())
    if all_available:
        composite = round(sum(
            SHADOW_WEIGHTS[tf] * details[tf]["score"]
            for tf in SHADOW_TIMEFRAMES
        ), 4)
        direction = direction_from_composite(composite)
        scores = [details[tf]["score"] for tf in SHADOW_TIMEFRAMES]
        aligned = (all(s > 0 for s in scores)
                   or all(s < 0 for s in scores))
    else:
        composite = None
        direction = None
        aligned = None
    return {
        "version": SHADOW_SIGNAL_VERSION,
        "symbol": symbol,
        "status": "ok" if all_available else "incomplete",
        "direction": direction,
        "composite": composite,
        "aligned": aligned,
        "threshold": SHADOW_DIRECTION_THRESHOLD,
        "weights": dict(SHADOW_WEIGHTS),
        "timeframes": details,
    }


def build_shadow_signal(market_data: dict | None,
                        symbol: str = "BTCUSDT") -> dict:
    """Extrae los indicadores crypto del `market_data` y calcula la señal."""
    indicators = (
        market_data.get("indicators")
        if isinstance(market_data, dict) else {}
    )
    crypto = (
        indicators.get("crypto") if isinstance(indicators, dict) else {}
    )
    return compute_shadow_signal(
        crypto if isinstance(crypto, dict) else None, symbol=symbol)
