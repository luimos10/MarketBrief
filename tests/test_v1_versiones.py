import json
from datetime import datetime, timezone

from modules.logbook import append_call, build_feature_snapshot


def test_append_call_persiste_versiones_de_motores(tmp_path):
    path = append_call(
        str(tmp_path), {"assets": {}}, market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v2.0.1",
                  "prompt_schema_version": "2.0"},
        now_utc=datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc))
    row = json.loads(open(path, encoding="utf-8").readline())
    assert row["indicator_version"]
    assert row["bias_version"]
    assert row["decision_engine_version"]
    assert row["versions"]["indicators"] == row["indicator_version"]
    assert row["versions"]["bias_engine"] == row["bias_version"]
    assert row["versions"]["decision_engine"] == row["decision_engine_version"]
    assert row["versions"]["prompt"] == "v2.0.1"
    assert row["versions"]["prompt_schema"] == "2.0"


def test_features_guardan_engine_bias_y_llm_bias():
    market_data = {
        "indicators": {"crypto": {"BTCUSDT_1d": {"rsi14": 55.0}},
                       "traditional": {}},
        "bias_scores": {"crypto": {"BTCUSDT": {"score": 42}}},
    }
    structured = {"assets": {"BTC": {
        "decision": "LONG", "bias": 20, "llm_bias": 20,
        "engine_bias_score": 42,
    }}}
    f = build_feature_snapshot(market_data, structured)["BTC"]
    assert f["engine_bias_score"] == 42
    assert f["bias_score"] == 42
    assert f["llm_bias"] == 20
