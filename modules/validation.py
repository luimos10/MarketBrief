"""Validaciones puras compartidas entre motor de decisión y evaluador."""

from __future__ import annotations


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
