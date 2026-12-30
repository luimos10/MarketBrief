import json
import sys

from modules.evaluator import EVAL_VERSION, _wilson_ci
from scripts import eval_threshold_study as study


def _row(ts, move=0.8, atr=1.0, band=0.5, direction="LONG",
         cost=0.0, include_atr=True, **kw):
    row = {
        "eval_version": EVAL_VERSION,
        "asset": "BTC",
        "timestamp": ts,
        "unit": "pct",
        "direction": direction,
        "move_raw": move,
        "move_pct": round(move, 2),
        "band": band,
        "threshold": 0.4,
        "cost": cost,
        "f_atr14_pct": atr,
    }
    if not include_atr:
        row.pop("f_atr14_pct")
    row.update(kw)
    return row


def test_estudio_walk_forward_usa_solo_meses_pasados():
    rows = [
        _row("2026-01-15T00:00:00Z"),
        _row("2026-01-16T00:00:00Z"),
        _row("2026-02-15T00:00:00Z"),
        _row("2026-02-16T00:00:00Z"),
        _row("2026-03-15T00:00:00Z"),
        _row("2026-03-16T00:00:00Z"),
    ]
    report = study.study_thresholds(
        rows, eval_version=EVAL_VERSION,
        k_grid=(0.5, 1.0), min_train_rows=2)

    assert report["eval_version"] == EVAL_VERSION
    assert report["k_grid"] == [0.5, 1.0]
    assert report["universe"]["rows_used"] == 6
    # Enero no se evalúa: no hay meses previos suficientes.
    skipped = report["stability_by_month"]["months_skipped"]
    assert any(s["month"] == "2026-01" for s in skipped)
    assert [m["month"] for m in report["monthly"]] == [
        "2026-02", "2026-03"]
    for m in report["monthly"]:
        assert m["chosen_k"] == 0.5  # en train k=0.5 acierta, k=1.0 es flat
        assert m["n"] == 2
        assert m["fixed_win_rate"] == 100.0
        assert m["atr_win_rate"] == 100.0

    assert report["fixed"]["n"] == 4
    assert report["fixed"]["win"] == 4
    assert report["fixed"]["win_rate"] == 100.0
    assert report["fixed"]["win_ci95"] == _wilson_ci(4, 4)
    assert report["atr_walk_forward"]["n"] == 4
    assert report["atr_walk_forward"]["win"] == 4
    assert report["stability_by_month"]["months_evaluated"] == 2
    assert report["stability_by_month"]["atr_better_months"] == 0


def test_estudio_filtra_filas_sin_atr_y_no_pct():
    rows = [
        _row("2026-01-15T00:00:00Z"),
        _row("2026-01-16T00:00:00Z", include_atr=False),
        _row("2026-01-17T00:00:00Z", unit="pp"),
        _row("2026-02-15T00:00:00Z"),
        _row("2026-02-16T00:00:00Z"),
    ]
    report = study.study_thresholds(
        rows, eval_version=EVAL_VERSION,
        k_grid=(0.5,), min_train_rows=1)
    skipped = report["universe"]["skipped"]
    assert skipped.get("no_atr") == 1
    assert skipped.get("unit_not_pct") == 1
    assert report["universe"]["rows_used"] == 3
    # Febrero se evalúa solo con las 2 filas válidas de febrero.
    monthly = {m["month"]: m for m in report["monthly"]}
    assert monthly["2026-02"]["n"] == 2


def test_cli_solo_escribe_si_se_pasa_output(tmp_path, monkeypatch, capsys):
    src = tmp_path / "eval_results.jsonl"
    rows = [
        _row("2026-01-15T00:00:00Z"),
        _row("2026-01-16T00:00:00Z"),
        _row("2026-02-15T00:00:00Z"),
    ]
    src.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                   encoding="utf-8")

    monkeypatch.setattr(sys, "argv", [
        "eval_threshold_study.py", "--results-file", str(src),
        "--min-train", "1", "--k-grid", "0.5",
    ])
    assert study.main() == 0
    out = capsys.readouterr().out
    assert "ESTUDIO OFFLINE DE UMBRALES" in out
    assert not list(tmp_path.glob("*.json"))

    dst = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", [
        "eval_threshold_study.py", "--results-file", str(src),
        "--min-train", "1", "--k-grid", "0.5", "--output", str(dst),
    ])
    assert study.main() == 0
    payload = json.loads(dst.read_text(encoding="utf-8"))
    assert payload["eval_version"] == EVAL_VERSION
    assert "monthly" in payload
