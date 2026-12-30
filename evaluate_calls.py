"""
╔══════════════════════════════════════════════════════════════╗
║          EVALUATE CALLS v3 — Loop de rendimiento              ║
║                                                                ║
║   Evalúa cada call del logbook contra velas reales:            ║
║     · dirección operativa (decision LONG/SHORT) al close de    ║
║       call_ts + horizon                                       ║
║     · sesgo declarado (informativo, no cuenta como trade)      ║
║     · fill obligatorio + entry/stop/tp1/tp2                    ║
║     · R real con costos; stop gana empates en la misma vela    ║
║     · calibración con probability (Brier)                      ║
║                                                                ║
║   Salidas:                                                     ║
║     · output/perf.json          → dashboard del brief          ║
║     · output/eval_results.jsonl → detalle acumulado            ║
║     · con --write, calls.jsonl (evaluated=true + eval[])       ║
║                                                                ║
║   Uso:                                                         ║
║     python evaluate_calls.py                   # evaluar       ║
║     python evaluate_calls.py --write           # + write-back  ║
║     python evaluate_calls.py --last 7 --horizon 24             ║
╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from modules.evaluator import (
    ASSET_EVAL_CONFIG,
    EVAL_VERSION,
    build_perf_payload,
    evaluate_call,
    fetch_history,
    load_eval_results,
    merge_eval_results,
    write_eval_results,
    write_back_calls,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOGBOOK = os.path.join(BASE_DIR, "output", "calls.jsonl")
PERF_JSON = os.path.join(BASE_DIR, "output", "perf.json")
EVAL_RESULTS = os.path.join(BASE_DIR, "output", "eval_results.jsonl")
DEFAULT_COMPARE_DIR = os.path.join(BASE_DIR, "output", "compare")

LEVEL_ASSETS = set(ASSET_EVAL_CONFIG)


def compare_eval_versions(results_path: str, output_dir: str) -> dict:
    """Genera un comparativo por `eval_version` sin modificar los históricos.

    Lee `results_path` (solo lectura) y escribe en `output_dir` archivos
    nuevos: `perf_v<version>.json` por cada versión y `comparison.json`.
    """
    rows = load_eval_results(results_path)
    versions = sorted({
        r.get("eval_version") for r in rows
        if r.get("eval_version") is not None
    })
    os.makedirs(output_dir, exist_ok=True)
    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": results_path,
        "versions": {},
    }
    for version in versions:
        v_rows = [r for r in rows if r.get("eval_version") == version]
        payload = build_perf_payload(v_rows, eval_version=version)
        path = os.path.join(output_dir, f"perf_v{version}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        agg = payload["aggregated"]
        report["versions"][str(version)] = {
            "rows": len(v_rows),
            "overall": agg["overall"],
            "bias": agg["bias"],
            "direction_all": agg["direction_all"],
            "direction_filled": agg["direction_filled"],
            "execution": agg["execution"],
        }
    with open(os.path.join(output_dir, "comparison.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return report


def _fmt_direction(stats: dict) -> str:
    n = stats.get("n", 0)
    if not n:
        return "n/a (sin evaluables)"
    ci = stats.get("win_ci95")
    ci_txt = f" IC95=[{ci[0]}%, {ci[1]}%]" if ci else ""
    flag = (
        " · MUESTRA INSUFICIENTE (n<30)"
        if stats.get("sample_insufficient") else ""
    )
    return (
        f"win={stats['win']} loss={stats['loss']} "
        f"flat={stats['flat']} n={n} | "
        f"win={stats['win_rate']}% loss={stats['loss_rate']}% "
        f"flat={stats['flat_rate']}% "
        f"(win non-flat={stats['win_rate_non_flat']}%){ci_txt}{flag}"
    )


def _print_baselines(dir_stats: dict, indent: str = "    ") -> None:
    baselines = dir_stats.get("baselines") or {}
    labels = (
        ("always_long", "Siempre LONG"),
        ("previous_direction", "Dirección previa"),
        ("random", "Azar"),
    )
    for key, label in labels:
        st = baselines.get(key)
        if st is not None:
            print(f"{indent}{label}: {_fmt_direction(st)}")


def _print_compare(report: dict, output_dir: str) -> None:
    print("COMPARATIVO POR EVAL_VERSION (solo lectura; históricos intactos)")
    print("=" * 64)
    for version, stats in sorted(report.get("versions", {}).items()):
        ov = stats["overall"]
        ex = stats["execution"]
        print(f"  eval_version={version}  filas={stats['rows']}  "
              f"hit={ov['hit']} miss={ov['miss']} skip={ov['skip']}  "
              f"hit_rate={ov.get('hit_rate')}")
        filled = stats.get("direction_filled", {})
        all_dir = stats.get("direction_all", {})
        print(f"    Dirección filled: {_fmt_direction(filled)}")
        if filled.get("non_overlap"):
            no = filled["non_overlap"]
            print(f"      no solapado: n_calls={no.get('n_calls')} "
                  f"n_eff={no.get('n_eff')} · {_fmt_direction(no)}")
        print(f"    Dirección todos:  {_fmt_direction(all_dir)}")
        if all_dir.get("non_overlap"):
            no = all_dir["non_overlap"]
            print(f"      no solapado: n_calls={no.get('n_calls')} "
                  f"n_eff={no.get('n_eff')} · {_fmt_direction(no)}")
        if ex.get("r_mean") is not None:
            print(f"    R medio: {ex['r_mean']:+.3f} (n={ex['n_r']})")
        print(f"    Ejecución: tp1={ex['tp1']} "
              f"stop={ex['stop']} no_fill={ex['no_fill']} "
              f"pending={ex['pending']} none={ex['none']}")
        for bi, st in sorted((ex.get("by_bar_interval") or {}).items()):
            print(f"    [{bi}] R medio={st.get('r_mean')} (n={st.get('n_r', 0)})")
    print(f"  · comparison.json y perf_v*.json → {output_dir}")


def _load_entries() -> list[dict]:
    if not os.path.exists(LOGBOOK):
        print(f"✗ Logbook no encontrado: {LOGBOOK}")
        sys.exit(1)
    entries = []
    with open(LOGBOOK, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def _parse_ts(value: str) -> datetime | None:
    try:
        ts = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _assets_dict(e: dict) -> dict:
    s = e.get("structured") or {}
    if isinstance(s, str):
        try:
            s = json.loads(s)
        except json.JSONDecodeError:
            return {}
    return s.get("assets") or s.get("principales") or s.get("activos") or {}


def _needs_eval(e: dict, horizon: int, now: datetime) -> bool:
    ts = _parse_ts(e.get("timestamp", ""))
    if ts is None:
        return False
    if now < ts + timedelta(hours=horizon):
        return False
    existing = e.get("eval") or []
    if not e.get("evaluated") or not existing:
        return True
    return not all(
        r.get("eval_version") == EVAL_VERSION
        for r in existing if isinstance(r, dict)
    )


def main():
    parser = argparse.ArgumentParser(description="Evaluate MarketBrief calls (v3)")
    parser.add_argument("--last", type=int, default=None,
                        help="Solo los últimos N días")
    parser.add_argument("--horizon", type=int, default=24,
                        help="Horizonte fijo de evaluación en horas (default 24)")
    parser.add_argument("--min-hours", type=int, default=None,
                        help="Edad mínima del call (default = horizon)")
    parser.add_argument("--write", "-w", action="store_true",
                        help="Escribe evaluated=true + eval[] en calls.jsonl")
    parser.add_argument("--by-version", action="store_true", default=True,
                        help="Desglose por prompt_version (default: on)")
    parser.add_argument("--no-levels", action="store_true",
                        help="Omitir validación de niveles (solo dirección)")
    parser.add_argument("--sessions", default=None,
                        help="Filtrar sesiones, ej: tokio,londres,ny")
    parser.add_argument("--all", action="store_true",
                        help="Reevaluar todo el logbook, no solo pendientes")
    parser.add_argument("--compare", action="store_true",
                        help="Comparar eval_version existentes en modo solo "
                             "lectura (no modifica históricos)")
    parser.add_argument("--results-file", default=None,
                        help="Archivo eval_results.jsonl de entrada para --compare")
    parser.add_argument("--output-dir", default=None,
                        help="Carpeta de salida para --compare "
                             "(default: output/compare)")
    args = parser.parse_args()

    if args.compare:
        results_path = args.results_file or EVAL_RESULTS
        output_dir = args.output_dir or DEFAULT_COMPARE_DIR
        report = compare_eval_versions(results_path, output_dir)
        _print_compare(report, output_dir)
        return

    min_hours = args.min_hours if args.min_hours is not None else args.horizon
    if min_hours < args.horizon:
        print(f"⚠ --min-hours ({min_hours}) < --horizon ({args.horizon}): "
              f"se usa {args.horizon} para evitar ventanas incompletas.")
        min_hours = args.horizon

    entries = _load_entries()
    now = datetime.now(timezone.utc)

    cutoff_old = now - timedelta(hours=min_hours)
    cutoff_new = now - timedelta(days=args.last) if args.last else None
    sessions = (
        {s.strip().lower() for s in args.sessions.split(",") if s.strip()}
        if args.sessions else None
    )

    selected = []
    for e in entries:
        ts = _parse_ts(e.get("timestamp", ""))
        if ts is None or ts > cutoff_old:
            continue
        if cutoff_new and ts < cutoff_new:
            continue
        if sessions and (e.get("session") or "unknown").lower() not in sessions:
            continue
        if args.all or _needs_eval(e, args.horizon, now):
            selected.append((e, ts))

    pending = len(selected)
    print(f"Logbook total: {len(entries)} | A evaluar: {pending} "
          f"(horizonte {args.horizon}h)")
    if not selected:
        print("Nada nuevo que evaluar. Recalculando dashboard con lo existente.")
        existing = load_eval_results(EVAL_RESULTS)
        payload = build_perf_payload(existing, by_version=args.by_version)
        with open(PERF_JSON, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"  · perf.json → {PERF_JSON} "
              f"({payload.get('row_count')} filas "
              f"eval_version={payload.get('eval_version')})")
        return

    seen_assets = set()
    for e, _ in selected:
        for asset in _assets_dict(e):
            seen_assets.add(asset.upper())
    print(f"Activos en lote: {sorted(seen_assets)}")

    # Historia horaria: un solo fetch por activo que cubra desde el call más
    # antiguo hasta el horizonte del más nuevo.
    histories = {}
    histories_meta = {}
    histories_by_interval = {}
    if not args.no_levels:
        level_assets = {a for a in seen_assets if a in LEVEL_ASSETS}
        max_ts = max(ts for _, ts in selected)
        min_ts = min(ts for _, ts in selected)
        fetch_end = min(max_ts + timedelta(hours=args.horizon), now)
        for asset in sorted(level_assets):
            cfg = ASSET_EVAL_CONFIG.get(asset, {})
            if cfg.get("interval") == "1d":
                intervals = ["1d"]
            else:
                intervals = ["15m", "1h"]
            candidates = {}
            for iv in intervals:
                hist_i, meta_i = fetch_history(
                    asset, min_ts, fetch_end, interval=iv, return_meta=True)
                candidates[iv] = (hist_i, meta_i)
            histories_by_interval[asset] = candidates

            chosen_iv = next(
                (iv for iv in intervals if candidates[iv][0]), None)
            if chosen_iv:
                hist, meta = candidates[chosen_iv]
                histories[asset] = hist
                histories_meta[asset] = meta
                desc = " | ".join(
                    f"{iv}:{len(candidates[iv][0])} velas "
                    f"({candidates[iv][1].get('source')}/"
                    f"{candidates[iv][1].get('instrument_type')})"
                    for iv in intervals
                )
                print(f"  · {asset}: {desc}")
            else:
                print(f"  · {asset}: sin historia ({'/'.join(intervals)})")

    all_results: list[dict] = []
    for e, _ in selected:
        all_results.extend(
            evaluate_call(e, histories, horizon_hours=args.horizon,
                          histories_meta=histories_meta,
                          histories_by_interval=histories_by_interval)
        )

    existing = load_eval_results(EVAL_RESULTS)
    merged = merge_eval_results(existing, all_results)

    # ── Reporte del lote ──
    def fmt(stats):
        total_eval = stats["hit"] + stats["miss"]
        if total_eval == 0:
            return "n/a (sin evaluables)"
        rate = stats["hit"] / total_eval * 100
        return (f"hit={stats['hit']:3d} miss={stats['miss']:3d} "
                f"skip={stats['skip']:3d}  →  {rate:.1f}%")

    payload = build_perf_payload(merged, by_version=args.by_version)
    agg = payload["aggregated"]
    print("\n" + "=" * 64)
    print("RESULTADO ACUMULADO (decisión operativa al cierre del horizonte)")
    print("=" * 64)
    print(f"  eval_version activa: {payload.get('eval_version')} "
          f"({payload.get('row_count')} filas; "
          f"disponibles: {payload.get('available_eval_versions')})")
    dir_filled = agg.get("direction_filled", {})
    dir_all = agg.get("direction_all", {})
    print(f"  Dirección filled (sin no_fill): "
          f"{_fmt_direction(dir_filled)}")
    if dir_filled.get("non_overlap"):
        no = dir_filled["non_overlap"]
        print(f"    no solapado: n_calls={no.get('n_calls')} "
              f"n_eff={no.get('n_eff')} · {_fmt_direction(no)}")
    print(f"  Dirección todos (incl. no_fill): "
          f"{_fmt_direction(dir_all)}")
    if dir_all.get("non_overlap"):
        no = dir_all["non_overlap"]
        print(f"    no solapado: n_calls={no.get('n_calls')} "
              f"n_eff={no.get('n_eff')} · {_fmt_direction(no)}")
    if dir_filled.get("baselines"):
        _print_baselines(dir_filled, "    filled ")
    if dir_all.get("baselines"):
        _print_baselines(dir_all, "    todos  ")
    if agg["overall"].get("calibration"):
        cal = agg["overall"]["calibration"]
        print(f"  Calibración: {cal['probability']:.1f}% declarada vs "
              f"{cal['actual']}% real · Brier={cal['brier']} (n={cal['n']})")
    print(f"  Sesgo (informativo): {fmt(agg['bias'])}")
    ex = agg["execution"]
    print(f"  Ejecución: tp1={ex['tp1']} stop={ex['stop']} "
          f"no_fill={ex['no_fill']} pending={ex['pending']} none={ex['none']}")
    if ex.get("r_mean") is not None:
        print(f"  R medio: {ex['r_mean']:+.3f} (n={ex['n_r']}, suma={ex['r_sum']:+.2f})")
    by_bar = ex.get("by_bar_interval") or {}
    if by_bar:
        print("  Ejecución por bar_interval (no mezclar R entre resoluciones):")
        for bi, st in sorted(by_bar.items()):
            print(f"    {bi}: tp1={st.get('tp1', 0)} stop={st.get('stop', 0)} "
                  f"no_fill={st.get('no_fill', 0)} pending={st.get('pending', 0)} "
                  f"none={st.get('none', 0)} · R medio={st.get('r_mean')} "
                  f"(n={st.get('n_r', 0)})")

    print("\n" + "-" * 64)
    print("POR ACTIVO (dirección filled)")
    print("-" * 64)
    for asset, stats in sorted(agg["by_asset"].items()):
        print(f"  {asset:8s}  {_fmt_direction(stats.get('direction_filled', {}))}")

    if args.by_version and agg["by_version"]:
        print("\n" + "-" * 64)
        print("POR PROMPT VERSION")
        print("-" * 64)
        for ver, stats in sorted(agg["by_version"].items()):
            print(f"  {ver:12s}  {fmt(stats)}")

    if agg["by_session"]:
        print("\n" + "-" * 64)
        print("POR SESIÓN")
        print("-" * 64)
        for ses, stats in sorted(agg["by_session"].items()):
            print(f"  {ses:12s}  {fmt(stats)}")

    by_eval = agg.get("by_eval_version") or {}
    if by_eval:
        print("\n" + "-" * 64)
        print("POR EVAL VERSION (desglose separado, sin mezclar)")
        print("-" * 64)
        for ev, stats in sorted(by_eval.items()):
            print(f"  v{ev}: filas={stats['rows']:4d}")
            print(f"    filled: {_fmt_direction(stats.get('direction_filled', {}))}")
            print(f"    todos:  {_fmt_direction(stats.get('direction_all', {}))}")

    with open(PERF_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    write_eval_results(EVAL_RESULTS, merged)

    print(f"\n  · perf.json → {PERF_JSON} "
          f"(eval_version={payload.get('eval_version')})")
    print(f"  · eval_results.jsonl → {EVAL_RESULTS} "
          f"({len(merged)} filas totales; "
          f"por eval_version: {payload.get('available_eval_versions')})")

    if args.write:
        write_back_calls(LOGBOOK, entries, all_results)
        print("  · calls.jsonl actualizado (evaluated=true)")


if __name__ == "__main__":
    main()
