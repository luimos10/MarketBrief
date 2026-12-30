"""Validaciones puras compartidas entre motor de decisión y evaluador."""

from __future__ import annotations

import math


def _num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def levels_valid(direction: str | None, entry, stop,
                 tp1=None, tp2=None) -> bool:
    """Coherencia geométrica única de niveles para LONG/SHORT.

    - `direction` debe ser LONG o SHORT.
    - `entry` y `stop` no nulos, positivos y distintos.
    - LONG: `stop < entry`; si hay `tp1`: `tp1 > entry`; si hay `tp2`:
      `tp2 > entry`; si ambos: `tp2 > tp1` estricto.
    - SHORT simétrico (`stop > entry`, `tp1 < entry`, `tp2 < entry`,
      `tp2 < tp1`).
    """
    if direction not in ("LONG", "SHORT"):
        return False
    e = _num(entry)
    s = _num(stop)
    t1 = _num(tp1)
    t2 = _num(tp2)
    if e is None or s is None or e <= 0 or s <= 0 or e == s:
        return False
    if direction == "LONG":
        if s >= e:
            return False
        if t1 is not None and t1 <= e:
            return False
        if t2 is not None and t2 <= e:
            return False
        if t1 is not None and t2 is not None and t2 <= t1:
            return False
    else:
        if s <= e:
            return False
        if t1 is not None and t1 >= e:
            return False
        if t2 is not None and t2 >= e:
            return False
        if t1 is not None and t2 is not None and t2 >= t1:
            return False
    return True


def normalize_probability(value,
                          *, legacy: bool = False) -> tuple[float | None, str]:
    """Normaliza `probability` al contrato v2 en porcentaje 0–100.

    Reglas explícitas:
    - `None`/bool → `(None, "missing")`.
    - No numérico/NaN/inf → `(None, "invalid")`.
    - `<0` o `>100` → `(None, "out_of_range")`.
    - `0 < p <= 1`:
      - `legacy=True` (compatibilidad v1): se interpreta como fracción y se
        devuelve `p*100` con estado `"legacy_fraction_rescaled"`.
      - `legacy=False` (v2): valor ambiguo (¿0.5 % o 50 %?) → `(None,
        "ambiguous_fraction")`.
    - Resto (0 o `(1, 100]`) → `(p, "ok")` en porcentaje.
    """
    if value is None or isinstance(value, bool):
        return None, "missing"
    try:
        p = float(value)
    except (TypeError, ValueError):
        return None, "invalid"
    if not math.isfinite(p):
        return None, "invalid"
    if p < 0 or p > 100:
        return None, "out_of_range"
    if 0 < p <= 1:
        if legacy:
            return round(p * 100, 2), "legacy_fraction_rescaled"
        return None, "ambiguous_fraction"
    return round(p, 2), "ok"


def row_probability_pct(row: dict) -> float | None:
    """Extrae `probability` normalizada (0–100) de una fila de evaluación.

    Usa `probability_pct` (filas nuevas) o `probability_declared` (histórico)
    aplicando la política legacy v1 vs v2.
    """
    if not isinstance(row, dict):
        return None
    pct = row.get("probability_pct")
    if pct is not None:
        val, _ = normalize_probability(pct, legacy=False)
        return val
    raw = row.get("probability_declared")
    if raw is None:
        return None
    pv = str(row.get("prompt_version") or "").strip().lower()
    legacy = not pv.startswith("v2")
    val, _ = normalize_probability(raw, legacy=legacy)
    return val
