import json
from datetime import datetime, timedelta, timezone

from modules.evaluator import EVAL_VERSION
from modules.performance_feedback import build_feedback_block, load_results


def _rows(n=60):
    now = datetime.now(timezone.utc)
    ts = (now - timedelta(hours=2)).isoformat()
    rows = []
    for i in range(30):
        rows.append({"eval_version": EVAL_VERSION, "timestamp": ts,
                     "asset": "SP500",
                     "decision": "LONG", "hit": False, "bias_hit": False,
                     "outcome": "stop", "r_realized": -1.01,
                     "probability_declared": 60.0})
    for i in range(10):
        rows.append({"eval_version": EVAL_VERSION, "timestamp": ts,
                     "asset": "SP500",
                     "decision": "LONG", "hit": True, "bias_hit": True,
                     "outcome": "tp1", "r_realized": 1.5,
                     "probability_declared": 60.0})
    for i in range(15):
        rows.append({"eval_version": EVAL_VERSION, "timestamp": ts,
                     "asset": "GOLD",
                     "decision": "SHORT", "hit": None, "bias_hit": None,
                     "outcome": "no_fill", "r_realized": None,
                     "probability_declared": None})
    for i in range(5):
        rows.append({"eval_version": EVAL_VERSION, "timestamp": ts,
                     "asset": "OIL",
                     "decision": "WAIT", "hit": None, "bias_hit": True,
                     "outcome": None, "r_realized": None})
    return rows


def test_bloque_con_observaciones_empiricas_n_grande(tmp_path):
    path = tmp_path / "eval_results.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for r in _rows():
            f.write(json.dumps(r) + "\n")

    block = build_feedback_block(str(tmp_path))
    assert "RENDIMIENTO MEDIDO" in block
    assert "Dirección (fills):" in block
    assert "IC95=" in block
    assert "Ejecución de niveles:" in block
    assert "OBSERVACIONES EMPÍRICAS" in block
    assert "REGLAS DE CALIBRACIÓN" not in block
    assert "obligatorias" not in block.lower()
    assert "stop" in block
    assert "sobreconfianza" in block.lower()


def test_bloque_muestra_pequena_sin_reglas_duras(tmp_path):
    now = datetime.now(timezone.utc)
    ts = (now - timedelta(hours=2)).isoformat()
    rows = [
        {"eval_version": EVAL_VERSION, "timestamp": ts, "asset": "BTC",
         "prompt_version": "v2.0", "decision": "LONG", "hit": False,
         "outcome": "stop", "r_realized": -1.0,
         "probability_declared": 80}
        for _ in range(5)
    ]
    path = tmp_path / "eval_results.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                    encoding="utf-8")

    block = build_feedback_block(str(tmp_path))
    assert "MUESTRA INSUFICIENTE" in block
    assert "OBSERVACIONES EMPÍRICAS" not in block
    assert "REGLAS DE CALIBRACIÓN" not in block


def test_sin_historial_devuelve_vacio(tmp_path):
    assert build_feedback_block(str(tmp_path)) == ""


def test_feedback_ignora_filas_de_otra_eval_version(tmp_path):
    path = tmp_path / "eval_results.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for r in _rows():
            # Fuerza una versión vieja: no debe entrar al feedback actual.
            r = dict(r, eval_version=EVAL_VERSION - 1)
            f.write(json.dumps(r) + "\n")

    assert load_results(str(tmp_path)) == []
    assert build_feedback_block(str(tmp_path)) == ""


def test_inyecta_feedback_en_prompt():
    from modules.prompt_builder import build_full_prompt

    data = {"timestamp": "2026-01-01"}
    prompt = build_full_prompt(data, "TEMPLATE", "x.txt", feedback="FB_TEST")
    assert "FB_TEST" in prompt
    assert "FEEDBACK MEDIDO DEL SISTEMA" in prompt
    assert "observaciones empíricas" in prompt.lower()
    assert "nunca declares más de +10pp" not in prompt
    assert "calibración obligatoria" not in prompt.lower()

    prompt_sin = build_full_prompt(data, "TEMPLATE", "x.txt")
    assert "FEEDBACK MEDIDO DEL SISTEMA" not in prompt_sin


def test_feedback_calibracion_usa_mismo_subconjunto(tmp_path):
    now = datetime.now(timezone.utc)
    ts = (now - timedelta(hours=2)).isoformat()
    rows = [
        # 30 filas con probability y 100 % acierto en ese subconjunto
        *[{"eval_version": EVAL_VERSION, "timestamp": ts, "asset": "BTC",
           "prompt_version": "v2.0", "decision": "LONG", "hit": True,
           "outcome": "tp1", "r_realized": 1.0,
           "probability_declared": 60} for _ in range(30)],
        # 10 filas sin probability que fallan: global_rate = 30/40 = 75 %
        *[{"eval_version": EVAL_VERSION, "timestamp": ts, "asset": "BTC",
           "prompt_version": "v2.0", "decision": "LONG", "hit": False,
           "outcome": "stop", "r_realized": -1.0,
           "probability_declared": None} for _ in range(10)],
    ]
    path = tmp_path / "eval_results.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                    encoding="utf-8")

    block = build_feedback_block(str(tmp_path))
    # El acierto real de calibración es 100 % (subconjunto con probability),
    # no el global 75 %.
    assert "acierto real 100.0% en el mismo subconjunto" in block
    assert "n=30" in block
    assert "sobreconfianza" not in block.lower()
