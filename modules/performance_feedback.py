"""
╔══════════════════════════════════════════════════════╗
║  MARKET BRIEF — FEEDBACK DE RENDIMIENTO AL PROMPT    ║
╚══════════════════════════════════════════════════════╝

Resume el rendimiento real medido (eval_results.jsonl) en un bloque
compacto que se inyecta al prompt del LLM, para que calibre sus
probabilidades y deje de repetir patrones perdedores.

La ventana por defecto son los últimos 14 días; si hay pocos datos en
la ventana se usa todo el historial disponible (indicándolo).
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from modules.evaluator import (
    EVAL_VERSION,
    MIN_SAMPLE_N,
    _is_filled_row,
    _row_direction_outcome,
    _wilson_ci,
)
from modules.validation import row_probability_pct

MAX_BLOCK_CHARS = 2200


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts
    except (ValueError, TypeError):
        return None


def load_results(output_dir: str,
                 eval_version: int = EVAL_VERSION) -> list[dict]:
    """Lee de eval_results.jsonl solo las filas de `eval_version` (default: actual)."""
    path = os.path.join(output_dir, "eval_results.jsonl")
    rows = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(r, dict) and r.get("eval_version") == eval_version:
                    rows.append(r)
    except FileNotFoundError:
        return []
    return rows


def _rate(hit: int, miss: int) -> float | None:
    total = hit + miss
    return round(hit / total * 100, 1) if total else None


def build_feedback_rows(results: list[dict], days: int = 14) -> tuple[list[dict], str]:
    """Filtra por ventana; si hay pocos datos usa todo el historial."""
    if not results:
        return [], ""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    recent = [r for r in results if (_parse_ts(r.get("timestamp")) or cutoff) >= cutoff]
    if len(recent) >= 50:
        return recent, f"últimos {days} días"
    return results, "historial completo (pocos datos recientes)"


def _direction_summary(rows: list[dict]) -> dict:
    """Cuenta win/loss/flat de las filas que tienen direction_result legacy."""
    counts = {"win": 0, "loss": 0, "flat": 0}
    for r in rows:
        dr = _row_direction_outcome(r)
        if dr in counts:
            counts[dr] += 1
    n = sum(counts.values())
    return {**counts, "n": n}


def _fmt_dir_feedback(label: str, st: dict) -> str:
    n = st.get("n", 0)
    win_rate = round(st["win"] / n * 100, 1) if n else None
    line = (f"- Dirección ({label}): win={st['win']} loss={st['loss']} "
            f"flat={st['flat']} n={n}")
    if win_rate is not None:
        ci = _wilson_ci(st["win"], n)
        line += f" · win_rate={win_rate}% IC95={ci}%"
    if n < MIN_SAMPLE_N:
        line += f" · MUESTRA INSUFICIENTE (n<{MIN_SAMPLE_N})"
    return line


def build_feedback_block(output_dir: str, days: int = 14,
                         min_asset_n: int = 10) -> str:
    """Genera un bloque de observaciones empíricas (no reglas duras).

    Lee solo la `eval_version` activa. Reporta n e IC de Wilson; las
    observaciones solo se emiten con muestra suficiente (n >= MIN_SAMPLE_N) y
    evidencia estadística; las muestras pequeñas se marcan como insuficientes.
    """
    results, window_label = build_feedback_rows(load_results(output_dir), days)
    if not results:
        return ""

    closed = {"tp1": 0, "stop": 0}
    no_fill = none_filled = 0
    r_values = []
    probs = []
    brier_terms = []
    cal_hits = 0
    cal_misses = 0
    by_asset = defaultdict(lambda: {"win": 0, "n": 0})
    dir_all_rows = []
    dir_filled_rows = []
    bar_r = defaultdict(list)

    for r in results:
        dr = _row_direction_outcome(r)
        if dr is not None:
            dir_all_rows.append(r)
            if _is_filled_row(r):
                dir_filled_rows.append(r)
                asset = r.get("asset") or "?"
                by_asset[asset]["n"] += 1
                if dr == "win":
                    by_asset[asset]["win"] += 1

        outcome = r.get("outcome")
        if outcome in closed:
            closed[outcome] += 1
        elif outcome == "no_fill":
            no_fill += 1
        elif outcome == "none":
            none_filled += 1

        rv = r.get("r_realized")
        try:
            rv = float(rv) if rv is not None else None
        except (TypeError, ValueError):
            rv = None
        if rv is not None:
            r_values.append(rv)
            bar_r[r.get("bar_interval") or "unknown"].append(rv)

        h = r.get("hit")
        prob_pct = row_probability_pct(r)
        if prob_pct is not None and h is not None:
            p = prob_pct / 100.0
            probs.append(p)
            brier_terms.append((p - (1.0 if h else 0.0)) ** 2)
            if h is True:
                cal_hits += 1
            else:
                cal_misses += 1

    dir_all = _direction_summary(dir_all_rows)
    dir_filled = _direction_summary(dir_filled_rows)
    calibr_n = len(probs)
    cal_actual = _rate(cal_hits, cal_misses)
    cal_ci = _wilson_ci(cal_hits, cal_misses) if calibr_n else None

    lines = [f"RENDIMIENTO MEDIDO — {window_label} ({len(results)} filas):"]
    if dir_filled["n"]:
        lines.append(_fmt_dir_feedback("fills", dir_filled))
    if dir_all["n"]:
        lines.append(_fmt_dir_feedback("todos, incl. no_fill", dir_all))

    closed_n = sum(closed.values())
    if closed_n or r_values:
        r_mean = round(sum(r_values) / len(r_values), 2) if r_values else None
        exec_line = (f"- Ejecución de niveles: TP1 {closed['tp1']} · "
                     f"Stop {closed['stop']} · no-fill {no_fill} · "
                     f"cerrado a horizonte sin tocar {none_filled}")
        if r_mean is not None:
            exec_line += f" · R medio {r_mean}R (n={len(r_values)})"
        lines.append(exec_line)
        if len(bar_r) > 1 or (bar_r and next(iter(bar_r)) != "unknown"):
            parts = []
            for bi, rs in sorted(bar_r.items()):
                if rs:
                    parts.append(
                        f"{bi}: R medio {sum(rs)/len(rs):+.2f}R (n={len(rs)})")
            if parts:
                lines.append("- R por resolución (no mezclar): " + " · ".join(parts))

    asset_parts = []
    for asset, st in sorted(by_asset.items(),
                            key=lambda kv: -kv[1]["n"]):
        n = st["n"]
        if n >= min_asset_n:
            asset_parts.append(
                f"{asset} {st['win']/n*100:.1f}% (n={n})")
    if asset_parts:
        lines.append("- Win rate fills por activo: " + " · ".join(asset_parts[:8]))

    if calibr_n:
        if calibr_n < MIN_SAMPLE_N:
            lines.append(
                f"- Calibración: MUESTRA INSUFICIENTE (n={calibr_n}<{MIN_SAMPLE_N}); "
                f"sin lectura de calibración")
        else:
            avg_p = round(sum(probs) / len(probs) * 100, 1)
            brier = round(sum(brier_terms) / len(brier_terms), 3)
            gap = round(avg_p - (cal_actual or 0), 1)
            lines.append(
                f"- Calibración: probability media {avg_p}% vs acierto real "
                f"{cal_actual}% en el mismo subconjunto (n={calibr_n}, "
                f"IC95={cal_ci}%, gap {gap:+.1f}pp, Brier {brier})")

    # ── Observaciones empíricas: SOLO con muestra y evidencia suficientes ──
    observations = []
    if closed_n >= MIN_SAMPLE_N:
        stop_share = closed["stop"] / closed_n
        lo, _ = _wilson_fraction(closed["stop"], closed_n)
        if stop_share >= 0.70 and lo > 0.50:
            observations.append(
                f"El {stop_share*100:.0f}% de los trades cerrados terminó en "
                f"stop (n={closed_n}, IC95={_wilson_ci(closed['stop'], closed_n)}%); "
                "con esta muestra conviene revisar stops muy ajustados.")
    attempts = no_fill + none_filled + closed_n
    if attempts >= MIN_SAMPLE_N:
        nofill_share = no_fill / attempts
        lo, _ = _wilson_fraction(no_fill, attempts)
        if nofill_share >= 0.50 and lo > 0.50:
            observations.append(
                f"El {nofill_share*100:.0f}% de los niveles no se llenó "
                f"(n={attempts}, IC95={_wilson_ci(no_fill, attempts)}%); "
                "revisa planes que dependen de un retroceso exacto.")
    if dir_filled["n"] >= MIN_SAMPLE_N:
        win_rate = dir_filled["win"] / dir_filled["n"]
        _, hi = _wilson_fraction(dir_filled["win"], dir_filled["n"])
        if win_rate < 0.45 and hi < 0.50:
            observations.append(
                f"Win rate de fills {win_rate*100:.1f}% "
                f"(n={dir_filled['n']}, IC95={_wilson_ci(dir_filled['win'], dir_filled['n'])}%): "
                "la dirección no muestra edge en esta muestra.")
    if calibr_n >= MIN_SAMPLE_N and cal_actual is not None:
        avg_p = sum(probs) / len(probs) * 100
        _, hi = _wilson_fraction(cal_hits, calibr_n)
        if avg_p - cal_actual > 10 and hi < avg_p:
            observations.append(
                f"La probability media declarada {avg_p:.1f}% supera el acierto "
                f"real {cal_actual}% (n={calibr_n}, "
                f"IC95={_wilson_ci(cal_hits, calibr_n)}%): posible sobreconfianza.")

    if observations:
        lines.append(
            "OBSERVACIONES EMPÍRICAS (no reglas duras; solo n>=30 con evidencia):")
        lines.extend(f"- {obs}" for obs in observations)

    block = "\n".join(lines)
    if len(block) > MAX_BLOCK_CHARS:
        block = block[:MAX_BLOCK_CHARS].rsplit("\n", 1)[0] + "\n(recortado)"
    return block


def _wilson_fraction(wins: int, n: int) -> tuple[float, float]:
    """IC Wilson como fracciones 0–1 para comparar contra umbrales."""
    ci = _wilson_ci(wins, n)
    if not ci:
        return 0.0, 1.0
    return ci[0] / 100.0, ci[1] / 100.0
