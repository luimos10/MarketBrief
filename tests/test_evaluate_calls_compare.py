import json
import sys

import evaluate_calls
from modules.evaluator import EVAL_VERSION


def _result(eval_version, call_id, hit):
    return {
        "eval_version": eval_version,
        "call_id": call_id,
        "timestamp": "2026-12-01T00:00:00Z",
        "asset": "BTC",
        "decision": "LONG",
        "outcome": "tp1" if hit else "stop",
        "hit": hit,
        "bias_hit": hit,
        "r_realized": 1.0 if hit else -1.0,
        "probability_declared": 60,
    }


def _write_results(path):
    rows = [
        _result(2, "call-1", True),
        _result(EVAL_VERSION, "call-1", False),
        _result(EVAL_VERSION, "call-2", True),
    ]
    content = "\n".join(json.dumps(r) for r in rows) + "\n"
    path.write_text(content, encoding="utf-8")
    return content


def test_compare_eval_versions_es_solo_lectura_y_separa_versiones(tmp_path):
    source = tmp_path / "eval_results.jsonl"
    original = _write_results(source)
    out_dir = tmp_path / "compare_out"

    report = evaluate_calls.compare_eval_versions(str(source), str(out_dir))

    assert source.read_text(encoding="utf-8") == original
    assert set(report["versions"].keys()) == {"2", str(EVAL_VERSION)}
    assert report["versions"]["2"]["rows"] == 1
    assert report["versions"]["2"]["overall"]["hit"] == 1
    assert report["versions"]["2"]["overall"]["miss"] == 0
    assert report["versions"][str(EVAL_VERSION)]["rows"] == 2
    assert report["versions"][str(EVAL_VERSION)]["overall"]["hit"] == 1
    assert report["versions"][str(EVAL_VERSION)]["overall"]["miss"] == 1

    assert (out_dir / "comparison.json").exists()
    payload_v2 = json.loads(
        (out_dir / "perf_v2.json").read_text(encoding="utf-8"))
    payload_v3 = json.loads(
        (out_dir / f"perf_v{EVAL_VERSION}.json").read_text(encoding="utf-8"))
    assert payload_v2["eval_version"] == 2
    assert payload_v2["aggregated"]["overall"]["hit"] == 1
    assert payload_v2["aggregated"]["overall"]["miss"] == 0
    assert payload_v3["eval_version"] == EVAL_VERSION
    assert payload_v3["aggregated"]["overall"]["hit"] == 1
    assert payload_v3["aggregated"]["overall"]["miss"] == 1


def test_cli_compare_imprime_comparativo_sin_tocar_historicos(
        tmp_path, monkeypatch, capsys):
    source = tmp_path / "eval_results.jsonl"
    original = _write_results(source)
    out_dir = tmp_path / "compare_out"
    monkeypatch.setattr(sys, "argv", [
        "evaluate_calls.py", "--compare",
        "--results-file", str(source),
        "--output-dir", str(out_dir),
    ])

    evaluate_calls.main()

    out = capsys.readouterr().out
    assert "COMPARATIVO POR EVAL_VERSION" in out
    assert "eval_version=2" in out
    assert f"eval_version={EVAL_VERSION}" in out
    assert source.read_text(encoding="utf-8") == original
    assert (out_dir / "comparison.json").exists()
    assert not (tmp_path / "perf.json").exists()
