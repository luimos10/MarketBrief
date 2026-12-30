"""Estudio offline de umbrales: fijo actual vs k * ATR14 (D1 %) + costo.

Solo lectura por defecto: lee `output/eval_results.jsonl` (o `--results-file`)
y NO modifica `output/` ni cambia los umbrales de producción. Opcionalmente
escribe un JSON con `--output`.

Walk-forward:
- Meses UTC ordenados. Para evaluar el mes M se eligen los parámetros k solo
  con filas de meses anteriores (expanding window) y se evalúan en M.
- La rejilla `k` y `min_train_rows` se fijan antes de mirar resultados.
- El baseline fijo usa el `band` ya guardado en cada fila (threshold + cost),
  evaluado sobre exactamente las mismas filas OOS que la estrategia ATR.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.evaluator import (  # noqa: E402
    EVAL_VERSION,
    _classify_direction,
    _wilson_ci,
    load_eval_results,
)

# Rejilla prefijada (no optimizada sobre los resultados de este estudio).
K_GRID = (0.5, 0.75, 1.0, 1.25, 1.5)
DEFAULT_MIN_TRAIN_ROWS = 30
ATR_SOURCE = "f_atr14_pct (ATR14 D1 % del logbook)"
FIXED_RULE = "band de la fila (threshold+cost)"
ATR_RULE = "k * f_atr14_pct + cost (unit=pct)"


def _to_float(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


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


def _stats(outcomes: list[str]) -> dict:
    win = outcomes.count("win")
    loss = outcomes.count("loss")
    flat = outcomes.count("flat")
    n = win + loss + flat
    return {
        "win": win,
        "loss": loss,
        "flat": flat,
        "n": n,
        "win_rate": round(win / n * 100, 1) if n else None,
        "win_ci95": _wilson_ci(win, n) if n else None,
        "sample_insufficient": n < 30,
    }


def _prepare(rows: list[dict], eval_version: int | None) -> tuple[list[dict], dict]:
    prepared = []
    skipped = defaultdict(int)
    for r in rows:
        if not isinstance(r, dict):
            skipped["not_dict"] += 1
            continue
        if eval_version is not None and r.get("eval_version") != eval_version:
            skipped["eval_version"] += 1
            continue
        if r.get("unit", "pct") != "pct":
            skipped["unit_not_pct"] += 1
            continue
        direction = r.get("direction")
        if direction not in ("LONG", "SHORT"):
            skipped["no_direction"] += 1
            continue
        move = _to_float(r.get("move_raw"))
        if move is None:
            move = _to_float(r.get("move_pct"))
        if move is None:
            skipped["no_move"] += 1
            continue
        atr = _to_float(r.get("f_atr14_pct"))
        if atr is None or atr <= 0:
            skipped["no_atr"] += 1
            continue
        fixed_band = _to_float(r.get("band"))
        if fixed_band is None:
            threshold = _to_float(r.get("threshold"))
            cost = _to_float(r.get("cost"))
            if threshold is not None and cost is not None:
                fixed_band = threshold + cost
        if fixed_band is None:
            skipped["no_fixed_band"] += 1
            continue
        ts = _parse_ts(r.get("timestamp"))
        if ts is None:
            skipped["no_timestamp"] += 1
            continue
        prepared.append({
            "ts": ts,
            "month": ts.strftime("%Y-%m"),
            "direction": direction,
            "move": move,
            "fixed_band": fixed_band,
            "cost": _to_float(r.get("cost")) or 0.0,
            "atr": atr,
        })
    prepared.sort(key=lambda x: x["ts"])
    return prepared, dict(skipped)


def _choose_k(train: list[dict], k_grid: tuple[float, ...]) -> float:
    best_k = k_grid[0]
    best_key = None
    for k in k_grid:
        outcomes = [
            _classify_direction(
                row["direction"], row["move"], k * row["atr"] + row["cost"])
            for row in train
        ]
        st = _stats(outcomes)
        # Prioridad: win_rate en train; desempate: menor k.
        key = (st["win_rate"] if st["win_rate"] is not None else -1, -k)
        if best_key is None or key > best_key:
            best_key = key
            best_k = k
    return best_k


def study_thresholds(rows: list[dict], *,
                     eval_version: int | None = EVAL_VERSION,
                     k_grid: tuple[float, ...] = K_GRID,
                     min_train_rows: int = DEFAULT_MIN_TRAIN_ROWS
                     ) -> dict:
    """Devuelve el comparativo walk-forward fijo vs ATR (sin efectos)."""
    k_grid = tuple(float(k) for k in k_grid)
    prepared, skipped = _prepare(rows, eval_version)
    by_month = defaultdict(list)
    for row in prepared:
        by_month[row["month"]].append(row)
    months = sorted(by_month)

    monthly = []
    skipped_months = []
    atr_outcomes: list[str] = []
    fixed_outcomes: list[str] = []

    for month in months:
        train = [r for m in months if m < month for r in by_month[m]]
        test = by_month[month]
        if len(train) < min_train_rows or not test:
            skipped_months.append({
                "month": month, "train_rows": len(train),
                "reason": "train<min_train_rows" if len(train) < min_train_rows
                else "sin filas",
            })
            continue
        chosen_k = _choose_k(train, k_grid)
        fixed_m = [
            _classify_direction(r["direction"], r["move"], r["fixed_band"])
            for r in test
        ]
        atr_m = [
            _classify_direction(
                r["direction"], r["move"], chosen_k * r["atr"] + r["cost"])
            for r in test
        ]
        fixed_outcomes.extend(fixed_m)
        atr_outcomes.extend(atr_m)
        fixed_st = _stats(fixed_m)
        atr_st = _stats(atr_m)
        monthly.append({
            "month": month,
            "n": len(test),
            "chosen_k": chosen_k,
            "fixed_win_rate": fixed_st["win_rate"],
            "atr_win_rate": atr_st["win_rate"],
            "fixed": fixed_st,
            "atr": atr_st,
        })

    fixed_stats = _stats(fixed_outcomes)
    atr_stats = _stats(atr_outcomes)
    months_eval = len(monthly)
    atr_better = sum(
        1 for m in monthly
        if (m["atr_win_rate"] is not None
            and (m["fixed_win_rate"] is None
                 or m["atr_win_rate"] > m["fixed_win_rate"]))
    )
    atr_worse = sum(
        1 for m in monthly
        if (m["fixed_win_rate"] is not None
            and (m["atr_win_rate"] is None
                 or m["atr_win_rate"] < m["fixed_win_rate"]))
    )

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "eval_version": eval_version,
        "rules": {
            "fixed": FIXED_RULE,
            "atr": ATR_RULE,
            "atr_source": ATR_SOURCE,
        },
        "k_grid": list(k_grid),
        "min_train_rows": min_train_rows,
        "universe": {
            "rows_in_file": len(rows),
            "rows_used": len(prepared),
            "skipped": skipped,
        },
        "fixed": fixed_stats,
        "atr_walk_forward": atr_stats,
        "stability_by_month": {
            "months_evaluated": months_eval,
            "months_skipped": skipped_months,
            "atr_better_months": atr_better,
            "atr_worse_months": atr_worse,
        },
        "monthly": monthly,
    }


def _print_report(report: dict) -> None:
    print("ESTUDIO OFFLINE DE UMBRALES (solo lectura; no cambia producción)")
    print("=" * 68)
    print(f"eval_version={report['eval_version']} · "
          f"filas usadas={report['universe']['rows_used']} "
          f"de {report['universe']['rows_in_file']} · "
          f"k_grid={report['k_grid']} · "
          f"min_train_rows={report['min_train_rows']}")
    for key in ("fixed", "atr_walk_forward"):
        st = report[key]
        ci = st.get("win_ci95")
        print(f"  {key:16s}: win={st['win']} loss={st['loss']} flat={st['flat']} "
              f"n={st['n']} win_rate={st['win_rate']}% IC95={ci}% "
              f"{'· MUESTRA INSUFICIENTE' if st['sample_insufficient'] else ''}")
    stab = report["stability_by_month"]
    print(f"  meses evaluados={stab['months_evaluated']} · "
          f"ATR mejor en {stab['atr_better_months']} · "
          f"peor en {stab['atr_worse_months']}")
    for m in report["monthly"]:
        print(f"  {m['month']}: n={m['n']} k={m['chosen_k']} "
              f"fixed={m['fixed_win_rate']}% atr={m['atr_win_rate']}%")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Estudio offline de umbrales fijo vs k*ATR (walk-forward)")
    parser.add_argument(
        "--results-file",
        default=str(BASE_DIR / "output" / "eval_results.jsonl"),
        help="eval_results.jsonl de entrada (solo lectura)")
    parser.add_argument(
        "--eval-version", type=int, default=EVAL_VERSION,
        help="eval_version a filtrar (default actual)")
    parser.add_argument(
        "--min-train", type=int, default=DEFAULT_MIN_TRAIN_ROWS,
        help="filas mínimas en meses anteriores para evaluar un mes")
    parser.add_argument(
        "--k-grid", default=",".join(str(k) for k in K_GRID),
        help="rejilla de k prefijada, separada por comas")
    parser.add_argument(
        "--output", default=None,
        help="ruta opcional para guardar el reporte JSON (no escribe por defecto)")
    args = parser.parse_args()

    if not os.path.exists(args.results_file):
        print(f"✗ No existe {args.results_file}")
        return 1
    rows = load_eval_results(args.results_file)
    k_grid = tuple(float(x.strip()) for x in args.k_grid.split(",") if x.strip())
    if not k_grid:
        print("✗ k_grid vacío")
        return 1
    report = study_thresholds(
        rows, eval_version=args.eval_version, k_grid=k_grid,
        min_train_rows=args.min_train)
    _print_report(report)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  · reporte → {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
