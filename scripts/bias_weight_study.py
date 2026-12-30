"""Estudio offline de sensibilidad de pesos del bias y cortes ADX.

Solo lectura por defecto: lee `output/eval_results.jsonl` y
`output/calls.jsonl` (o rutas pasadas por CLI), empareja por `call_id` +
activo y NO modifica `output/` ni cambia los pesos de producción. Opcionalmente
escribe un JSON con `--output`.

Qué evalúa:
- La dirección predicha es el signo del score de bias (`>0` LONG, `<0` SHORT).
- El resultado es `win`/`loss`/`flat` con la banda simétrica `band` ya
  evaluada (`threshold + cost`), usando `_classify_direction` del evaluador.
- Se comparan escenarios prefijados (pesos base alternativos y cortes ADX)
  con walk-forward mensual UTC: para evaluar el mes M el escenario se elige
  solo con filas de meses anteriores (expanding window).
- Las filas nuevas usan `features[activo].bias_detail` (componentes crudos,
  pesos, ADX e `is_crypto`). Las filas legacy sin `bias_detail` reconstruyen
  `trend`/`momentum`/`volatility` desde los indicadores de `features` y solo
  se aceptan si el score baseline reproduce el score guardado (±tolerancia),
  para no mezclar filas donde `positioning`/`sentiment` aportaron algo oculto.
- Con muestras chicas se reporta `MUESTRA INSUFICIENTE` (n < 30) y no se
  cambia nada en producción: cualquier ajuste real exige PR aparte con
  `BIAS_VERSION` nuevo.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.bias_engine import (  # noqa: E402
    BIAS_VERSION,
    WEIGHTS,
    _momentum_score,
    _move_weight,
    _redistribute_weight,
    _trend_score,
    _volatility_score,
)
from modules.evaluator import (  # noqa: E402
    EVAL_VERSION,
    _classify_direction,
    _wilson_ci,
    load_eval_results,
)

SAMPLE_INSUFFICIENT_N = 30
DEFAULT_MIN_TRAIN_ROWS = 100
LEGACY_SCORE_TOLERANCE = 2

CORE_COMPONENTS = ("trend", "momentum", "volatility")
OPTIONAL_COMPONENTS = ("sentiment", "positioning")
CRYPTO_ALIASES = frozenset({"BTC", "ETH", "SOL", "XRP"})
ADX_REGIMES = ("<15", "15-25", "25-30", ">=30")

ADX_STRONG_BOOST = 8
ADX_MILD_BOOST = 4
ADX_RANGE_MOMENTUM_BOOST = 4
ADX_RANGE_VOL_BOOST = 2
BASE_ADX_CUTS = (30, 25, 15)

BASE_WEIGHTS = dict(WEIGHTS)

# Rejilla prefijada antes de mirar resultados; no se optimiza con la muestra.
SCENARIOS = (
    {
        "name": "baseline",
        "description": "pesos y cortes ADX de producción",
        "weights": BASE_WEIGHTS,
        "adx_cuts": BASE_ADX_CUTS,
    },
    {
        "name": "trend_heavy",
        "description": "trend 40 / momentum 15 (resto igual)",
        "weights": {
            "trend": 40, "momentum": 15, "volatility": 10,
            "positioning": 20, "sentiment": 15,
        },
        "adx_cuts": BASE_ADX_CUTS,
    },
    {
        "name": "momentum_heavy",
        "description": "trend 20 / momentum 35 (resto igual)",
        "weights": {
            "trend": 20, "momentum": 35, "volatility": 10,
            "positioning": 20, "sentiment": 15,
        },
        "adx_cuts": BASE_ADX_CUTS,
    },
    {
        "name": "adx_loose",
        "description": "mismos pesos; cortes ADX 25/20/12",
        "weights": BASE_WEIGHTS,
        "adx_cuts": (25, 20, 12),
    },
    {
        "name": "adx_tight",
        "description": "mismos pesos; cortes ADX 35/30/20",
        "weights": BASE_WEIGHTS,
        "adx_cuts": (35, 30, 20),
    },
    {
        "name": "no_adx",
        "description": "mismos pesos; sin ajuste por ADX",
        "weights": BASE_WEIGHTS,
        "adx_cuts": None,
    },
)

BASELINE_SCENARIO = SCENARIOS[0]


def _to_float(v) -> float | None:
    """Convierte a float finito; None si está ausente o no es numérico."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _parse_ts(value) -> datetime | None:
    """Parsea timestamp ISO a UTC."""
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
    """Resumen win/loss/flat con IC95 de Wilson y aviso de muestra chica."""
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
        "sample_insufficient": n < SAMPLE_INSUFFICIENT_N,
    }


def _adx_regime(adx: float) -> str:
    """Bucket de ADX alineado con los cortes de producción 15/25/30."""
    if adx < 15:
        return "<15"
    if adx < 25:
        return "15-25"
    if adx < 30:
        return "25-30"
    return ">=30"


def _validate_scenarios(scenarios: tuple[dict, ...]) -> None:
    """Valida que la rejilla sea no vacía, con pesos sumando 100."""
    if not scenarios:
        raise ValueError("se requiere al menos un escenario")
    names = [s.get("name") for s in scenarios]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("cada escenario necesita un nombre único")
    for scenario in scenarios:
        weights = scenario.get("weights") or {}
        if sum(weights.values()) != 100:
            raise ValueError(
                f"los pesos de {scenario['name']} deben sumar 100")
        cuts = scenario.get("adx_cuts")
        if cuts is not None:
            if len(cuts) != 3 or not (cuts[0] >= cuts[1] >= cuts[2]):
                raise ValueError(
                    f"cortes ADX inválidos en {scenario['name']}: {cuts}")


def _apply_adx_weights(weights: dict, adx: float | None,
                       cuts: tuple[int, int, int] | None) -> None:
    """Aplica el ajuste de pesos por ADX del escenario (in place)."""
    if adx is None or cuts is None:
        return
    strong, mild, range_ = cuts
    if adx >= strong:
        _move_weight(weights, "trend", ADX_STRONG_BOOST,
                     ("momentum", "sentiment", "volatility"))
    elif adx >= mild:
        _move_weight(weights, "trend", ADX_MILD_BOOST,
                     ("momentum", "sentiment"))
    elif adx < range_:
        _move_weight(weights, "momentum", ADX_RANGE_MOMENTUM_BOOST,
                     ("trend",))
        _move_weight(weights, "volatility", ADX_RANGE_VOL_BOOST,
                     ("trend",))


def score_scenario(components: dict, *, is_crypto: bool, adx: float | None,
                   scenario: dict) -> int:
    """Calcula el score -100..+100 de un escenario para unos componentes.

    Réplica la redistribución de producción: en no-crypto `positioning` se
    reparte mitad trend / mitad momentum; los componentes opcionales ausentes
    se redistribuyen proporcionalmente sobre trend/momentum/volatility antes
    del ajuste ADX. El primer escenario de `SCENARIOS` reproduce el score de
    producción.
    """
    weights = dict(scenario["weights"])
    if not is_crypto and "positioning" in weights:
        extra = weights.pop("positioning", 0)
        weights["trend"] = weights.get("trend", 0) + extra // 2
        weights["momentum"] = weights.get("momentum", 0) + extra - extra // 2
    for key in OPTIONAL_COMPONENTS:
        if key in weights and key not in components:
            _redistribute_weight(
                weights, weights.pop(key, 0), CORE_COMPONENTS)
    _apply_adx_weights(weights, adx, scenario.get("adx_cuts"))
    raw = sum(
        weights[k] * float(components[k])
        for k in weights if k in components
    )
    return max(-100, min(100, round(raw)))


def _clean_components(raw) -> dict:
    """Filtra componentes numéricos finitos de un dict."""
    if not isinstance(raw, dict):
        return {}
    return {
        str(k): value
        for k, value in (
            (k, _to_float(v)) for k, v in raw.items()
        )
        if value is not None
    }


def _legacy_components(features: dict) -> dict | None:
    """Reconstruye trend/momentum/volatility desde features si hay datos."""
    if not isinstance(features.get("ema_alignment"), str) or not features.get("ema_alignment"):
        return None
    if not isinstance(features.get("macd_state"), str) or not features.get("macd_state"):
        return None
    for key in (
        "price_vs_ema200_pct", "rsi14", "z_score_30d",
        "max_drawdown_30d_pct", "adx14",
    ):
        if _to_float(features.get(key)) is None:
            return None
    return {
        "trend": _trend_score(features),
        "momentum": _momentum_score(features),
        "volatility": _volatility_score(features),
    }


def _prepare_rows(rows: list[dict], calls_by_id: dict[str, dict], *,
                  eval_version: int | None,
                  score_tolerance: int) -> tuple[list[dict], dict]:
    """Empareja eval_results con features/bias_detail del logbook."""
    prepared: list[dict] = []
    skipped: Counter = Counter()
    for row in rows:
        if not isinstance(row, dict):
            skipped["not_dict"] += 1
            continue
        if eval_version is not None and row.get("eval_version") != eval_version:
            skipped["eval_version"] += 1
            continue
        if row.get("complete") is not True:
            skipped["incomplete"] += 1
            continue
        move = _to_float(row.get("move_raw"))
        if move is None:
            if row.get("unit") == "pp":
                move = _to_float(row.get("move_pp"))
            else:
                move = _to_float(row.get("move_pct"))
        if move is None:
            skipped["no_move"] += 1
            continue
        band = _to_float(row.get("band"))
        if band is None:
            threshold = _to_float(row.get("threshold"))
            cost = _to_float(row.get("cost"))
            if threshold is not None and cost is not None:
                band = threshold + cost
        if band is None:
            skipped["no_band"] += 1
            continue
        call_id = row.get("call_id")
        if not call_id:
            skipped["no_call_id"] += 1
            continue
        call = calls_by_id.get(str(call_id))
        if not isinstance(call, dict):
            skipped["no_call"] += 1
            continue
        asset = row.get("asset")
        features_root = call.get("features")
        features = (features_root.get(asset)
                    if isinstance(features_root, dict) else None)
        if not isinstance(features, dict):
            skipped["no_features"] += 1
            continue
        ts = _parse_ts(row.get("timestamp")) or _parse_ts(call.get("timestamp"))
        if ts is None:
            skipped["no_timestamp"] += 1
            continue

        detail = features.get("bias_detail")
        if isinstance(detail, dict) and detail:
            components = _clean_components(detail.get("components"))
            if not all(k in components for k in CORE_COMPONENTS):
                skipped["no_components"] += 1
                continue
            adx = _to_float(detail.get("adx14"))
            if adx is None:
                adx = _to_float(features.get("adx14"))
            if adx is None:
                skipped["no_adx"] += 1
                continue
            is_crypto = detail.get("is_crypto")
            if not isinstance(is_crypto, bool):
                is_crypto = asset in CRYPTO_ALIASES
            stored_score = _to_float(detail.get("score"))
            if stored_score is None:
                stored_score = _to_float(row.get("f_bias_score"))
            source = "bias_detail"
        else:
            components = _legacy_components(features)
            if components is None:
                skipped["no_components"] += 1
                continue
            adx = _to_float(features.get("adx14"))
            if adx is None:
                skipped["no_adx"] += 1
                continue
            is_crypto = asset in CRYPTO_ALIASES
            stored_score = _to_float(row.get("f_bias_score"))
            if stored_score is None:
                stored_score = _to_float(features.get("bias_score"))
            if stored_score is None:
                stored_score = _to_float(features.get("engine_bias_score"))
            source = "legacy_core"

        if stored_score is None:
            skipped["no_stored_score"] += 1
            continue
        baseline_score = score_scenario(
            components, is_crypto=is_crypto, adx=adx,
            scenario=BASELINE_SCENARIO)
        if abs(baseline_score - stored_score) > score_tolerance:
            if source == "bias_detail":
                skipped["detail_score_mismatch"] += 1
            else:
                skipped["legacy_score_mismatch"] += 1
            continue

        prepared.append({
            "ts": ts,
            "month": ts.strftime("%Y-%m"),
            "call_id": str(call_id),
            "asset": str(asset),
            "move": move,
            "band": band,
            "components": components,
            "adx": adx,
            "is_crypto": bool(is_crypto),
            "source": source,
            "adx_regime": _adx_regime(adx),
        })
    prepared.sort(key=lambda x: x["ts"])
    return prepared, dict(sorted(skipped.items()))


def _outcomes(rows: list[dict], scenario: dict) -> list[str]:
    """Clasifica cada fila como win/loss/flat según el signo del score."""
    outcomes: list[str] = []
    for row in rows:
        score = score_scenario(
            row["components"], is_crypto=row["is_crypto"],
            adx=row["adx"], scenario=scenario)
        if score > 0:
            direction = "LONG"
        elif score < 0:
            direction = "SHORT"
        else:
            direction = None
        result = (_classify_direction(direction, row["move"], row["band"])
                  if direction else "flat")
        outcomes.append(result or "flat")
    return outcomes


def _serialize_scenarios(scenarios: tuple[dict, ...]) -> list[dict]:
    """Convierte la rejilla a JSON-friendly."""
    out = []
    for scenario in scenarios:
        cuts = scenario.get("adx_cuts")
        out.append({
            "name": scenario["name"],
            "description": scenario.get("description", ""),
            "weights": dict(scenario["weights"]),
            "adx_cuts": list(cuts) if cuts is not None else None,
        })
    return out


def study_bias_weights(rows: list[dict], calls_by_id: dict[str, dict], *,
                       eval_version: int | None = EVAL_VERSION,
                       scenarios: tuple[dict, ...] = SCENARIOS,
                       min_train_rows: int = DEFAULT_MIN_TRAIN_ROWS,
                       score_tolerance: int = LEGACY_SCORE_TOLERANCE,
                       calls_malformed: int = 0) -> dict:
    """Devuelve el comparativo walk-forward de escenarios de bias/ADX."""
    scenarios = tuple(scenarios)
    _validate_scenarios(scenarios)
    prepared, skipped = _prepare_rows(
        rows, calls_by_id, eval_version=eval_version,
        score_tolerance=score_tolerance)
    by_month: dict[str, list[dict]] = defaultdict(list)
    for row in prepared:
        by_month[row["month"]].append(row)
    months = sorted(by_month)

    monthly: list[dict] = []
    skipped_months: list[dict] = []
    baseline_outcomes: list[str] = []
    wf_outcomes: list[str] = []
    scenario_oos: dict[str, list[str]] = {
        s["name"]: [] for s in scenarios
    }
    adx_oos: dict[str, list[str]] = {regime: [] for regime in ADX_REGIMES}
    baseline_name = scenarios[0]["name"]

    for month in months:
        train = [r for m in months if m < month for r in by_month[m]]
        test = by_month[month]
        if len(train) < min_train_rows or not test:
            skipped_months.append({
                "month": month,
                "train_rows": len(train),
                "reason": ("train<min_train_rows"
                           if len(train) < min_train_rows else "sin filas"),
            })
            continue

        best_index = 0
        best_key = None
        for i, scenario in enumerate(scenarios):
            train_stats = _stats(_outcomes(train, scenario))
            win_rate = train_stats["win_rate"]
            key = (win_rate if win_rate is not None else -1.0, -i)
            if best_key is None or key > best_key:
                best_key = key
                best_index = i
        chosen = scenarios[best_index]

        base_month = _outcomes(test, scenarios[0])
        wf_month = _outcomes(test, chosen)
        baseline_outcomes.extend(base_month)
        wf_outcomes.extend(wf_month)
        for scenario in scenarios:
            scenario_oos[scenario["name"]].extend(_outcomes(test, scenario))
        for row, outcome in zip(test, base_month):
            adx_oos[row["adx_regime"]].append(outcome)

        base_stats = _stats(base_month)
        wf_stats = _stats(wf_month)
        monthly.append({
            "month": month,
            "n": len(test),
            "calls": len({r["call_id"] for r in test}),
            "chosen": chosen["name"],
            "chosen_changed": chosen["name"] != baseline_name,
            "baseline_win_rate": base_stats["win_rate"],
            "walk_forward_win_rate": wf_stats["win_rate"],
        })

    baseline_stats = _stats(baseline_outcomes)
    wf_stats = _stats(wf_outcomes)
    delta = (
        round(wf_stats["win_rate"] - baseline_stats["win_rate"], 1)
        if (wf_stats["win_rate"] is not None
            and baseline_stats["win_rate"] is not None)
        else None
    )
    wf_better = sum(
        1 for m in monthly
        if (m["walk_forward_win_rate"] is not None
            and (m["baseline_win_rate"] is None
                 or m["walk_forward_win_rate"] > m["baseline_win_rate"]))
    )
    wf_worse = sum(
        1 for m in monthly
        if (m["baseline_win_rate"] is not None
            and (m["walk_forward_win_rate"] is None
                 or m["walk_forward_win_rate"] < m["baseline_win_rate"]))
    )
    chosen_counts = Counter(m["chosen"] for m in monthly)

    with_detail = sum(1 for r in prepared if r["source"] == "bias_detail")
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "eval_version": eval_version,
        "bias_version": BIAS_VERSION,
        "rules": {
            "target": ("dirección = signo(score); win/loss/flat con banda "
                       "simétrica band (threshold+cost)"),
            "weights": ("pesos base del escenario, redistribución de "
                        "componentes faltantes y ajuste ADX por régimen"),
            "legacy": ("sin bias_detail: reconstruye trend/momentum/"
                       "volatility desde features y exige reproducir el "
                       "score guardado dentro de ±score_tolerance"),
            "selection": ("walk-forward por mes UTC: elige escenario por "
                          "win_rate en meses anteriores con "
                          "train>=min_train_rows"),
            "ties": "empate en win_rate conserva el orden prefijado (baseline primero)",
        },
        "scenarios": _serialize_scenarios(scenarios),
        "min_train_rows": min_train_rows,
        "score_tolerance": score_tolerance,
        "universe": {
            "rows_in_file": len(rows),
            "calls_in_file": len(calls_by_id),
            "calls_malformed": calls_malformed,
            "rows_used": len(prepared),
            "calls_used": len({r["call_id"] for r in prepared}),
            "with_bias_detail": with_detail,
            "legacy_reconstructed": len(prepared) - with_detail,
            "skipped": skipped,
        },
        "baseline": baseline_stats,
        "walk_forward": wf_stats,
        "walk_forward_delta_pp": delta,
        "scenario_oos_descriptive": {
            name: _stats(outcomes) for name, outcomes in scenario_oos.items()
        },
        "baseline_oos_by_adx_regime": {
            regime: _stats(outcomes) for regime, outcomes in adx_oos.items()
        },
        "stability_by_month": {
            "months_evaluated": len(monthly),
            "months_skipped": skipped_months,
            "chosen_counts": dict(sorted(chosen_counts.items())),
            "months_changed": sum(
                1 for m in monthly if m["chosen_changed"]),
            "wf_better_months": wf_better,
            "wf_worse_months": wf_worse,
        },
        "monthly": monthly,
    }


def load_calls_index(path: str) -> tuple[dict[str, dict], int]:
    """Carga calls.jsonl indexado por call_id; devuelve (índice, malformadas)."""
    index: dict[str, dict] = {}
    malformed = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                malformed += 1
                continue
            if not isinstance(row, dict):
                malformed += 1
                continue
            call_id = row.get("call_id")
            if not call_id:
                malformed += 1
                continue
            index[str(call_id)] = row
    return index, malformed


def _stats_line(label: str, st: dict) -> str:
    ci = st.get("win_ci95")
    ci_txt = f"{ci[0]}–{ci[1]}%" if ci else "—"
    flag = " · MUESTRA INSUFICIENTE" if st["sample_insufficient"] else ""
    return (
        f"  {label:24s}: win={st['win']} loss={st['loss']} "
        f"flat={st['flat']} n={st['n']} win_rate={st['win_rate']}% "
        f"IC95={ci_txt}{flag}"
    )


def _print_report(report: dict) -> None:
    print("ESTUDIO OFFLINE DE PESOS DEL BIAS Y CORTES ADX "
          "(solo lectura; no cambia producción)")
    print("=" * 78)
    universe = report["universe"]
    print(
        f"eval_version={report['eval_version']} · "
        f"bias_version={report['bias_version']} · "
        f"filas usadas={universe['rows_used']} de {universe['rows_in_file']} · "
        f"calls={universe['calls_used']} · "
        f"bias_detail={universe['with_bias_detail']} · "
        f"legacy={universe['legacy_reconstructed']}"
    )
    print(
        f"min_train_rows={report['min_train_rows']} · "
        f"tolerancia legacy=±{report['score_tolerance']}"
    )
    print(_stats_line("baseline", report["baseline"]))
    print(_stats_line("walk_forward", report["walk_forward"]))
    print(f"  delta win_rate={report['walk_forward_delta_pp']} pp")
    stability = report["stability_by_month"]
    print(
        f"  meses evaluados={stability['months_evaluated']} · "
        f"cambiado en {stability['months_changed']} · "
        f"mejor en {stability['wf_better_months']} · "
        f"peor en {stability['wf_worse_months']} · "
        f"elecciones={stability['chosen_counts']}"
    )
    print("  baseline OOS por régimen ADX:")
    for regime in ADX_REGIMES:
        st = report["baseline_oos_by_adx_regime"][regime]
        if st["n"]:
            ci = st.get("win_ci95")
            ci_txt = f"{ci[0]}–{ci[1]}%" if ci else "—"
            flag = " · MUESTRA INSUFICIENTE" if st["sample_insufficient"] else ""
            print(
                f"    {regime:5s}: n={st['n']} win_rate={st['win_rate']}% "
                f"IC95={ci_txt}{flag}"
            )
    print("  OOS descriptivo por escenario (no usar para elegir):")
    for name, st in report["scenario_oos_descriptive"].items():
        print(_stats_line(name, st))
    for item in report["monthly"]:
        print(
            f"  {item['month']}: n={item['n']} calls={item['calls']} "
            f"chosen={item['chosen']} "
            f"baseline={item['baseline_win_rate']}% "
            f"wf={item['walk_forward_win_rate']}%"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Estudio offline de pesos del bias y cortes ADX "
                    "(walk-forward mensual, solo lectura)")
    parser.add_argument(
        "--results-file",
        default=str(BASE_DIR / "output" / "eval_results.jsonl"),
        help="eval_results.jsonl de entrada (solo lectura)")
    parser.add_argument(
        "--calls-file",
        default=str(BASE_DIR / "output" / "calls.jsonl"),
        help="calls.jsonl de entrada con features/bias_detail (solo lectura)")
    parser.add_argument(
        "--eval-version", type=int, default=EVAL_VERSION,
        help="eval_version a filtrar (default actual)")
    parser.add_argument(
        "--min-train", type=int, default=DEFAULT_MIN_TRAIN_ROWS,
        help="filas mínimas en meses anteriores para evaluar un mes")
    parser.add_argument(
        "--score-tolerance", type=int, default=LEGACY_SCORE_TOLERANCE,
        help="tolerancia al reproducir el score guardado en filas legacy")
    parser.add_argument(
        "--output", default=None,
        help="ruta opcional para guardar el reporte JSON (no escribe por defecto)")
    args = parser.parse_args()

    if not os.path.exists(args.results_file):
        print(f"✗ No existe {args.results_file}")
        return 1
    if not os.path.exists(args.calls_file):
        print(f"✗ No existe {args.calls_file}")
        return 1
    rows = load_eval_results(args.results_file)
    calls_by_id, malformed = load_calls_index(args.calls_file)
    report = study_bias_weights(
        rows, calls_by_id, eval_version=args.eval_version,
        min_train_rows=args.min_train,
        score_tolerance=args.score_tolerance,
        calls_malformed=malformed)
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
