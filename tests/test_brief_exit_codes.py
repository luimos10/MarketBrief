import logging
import sys

import brief
import config
from modules import brief_generator, data_fetcher, delivery, logbook, prompt_builder


BRIEF_TEXT = """# Brief de prueba

## 1. Resumen
Texto de prueba.

```json
{
  "report": {"date": "2026-12-30", "prompt_version": "v2.0"},
  "assets": {
    "BTC": {
      "tier": "P",
      "data_available": true,
      "decision": "LONG",
      "entry": 100,
      "stop": 95,
      "tp1": 110,
      "setup_score": 80,
      "probability": 60
    }
  }
}
```
"""


def _setup_main_test(monkeypatch, tmp_path, delivery_result, logbook_fail=False):
    captured = {}

    monkeypatch.setattr(brief, "setup_logging", lambda: logging.getLogger("test-brief"))
    monkeypatch.setattr(config, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(config, "PROMPT_FILE", str(tmp_path / "Prompt.md"))
    monkeypatch.setattr(config, "PROMPT_VERSION", "v2.0")
    monkeypatch.setattr(config, "PROMPT_SCHEMA_VERSION", "2.0")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-test")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODELS", [])
    monkeypatch.setattr(config, "MAX_TOKENS", 1000)
    monkeypatch.setattr(config, "OPENROUTER_MODEL", "openrouter-test")
    monkeypatch.setattr(config, "GROQ_MODEL", "groq-test")
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "tg-token")
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "chat")
    monkeypatch.setattr(config, "DELIVERY_METHOD", "html")
    monkeypatch.setenv("AI_MODEL", "gemini")
    monkeypatch.setenv("PERF_FEEDBACK_ENABLED", "false")

    monkeypatch.setattr(data_fetcher, "collect_all_data",
                        lambda: {"timestamp": "2026-12-30 08:00:00"})
    monkeypatch.setattr(prompt_builder, "load_prompt_template",
                        lambda path: "PROMPT")
    monkeypatch.setattr(prompt_builder, "build_full_prompt",
                        lambda *a, **k: "FULL PROMPT")
    monkeypatch.setattr(prompt_builder, "get_system_prompt",
                        lambda *a, **k: "SYSTEM PROMPT")
    monkeypatch.setattr(brief_generator, "generate_brief_with_fallback",
                        lambda *a, **k: (BRIEF_TEXT, "gemini", "gemini-test"))

    def fake_deliver(brief_text, method, cfg):
        captured["called"] = True
        captured["method"] = method
        captured["config"] = cfg
        captured["brief_text"] = brief_text
        return dict(delivery_result)

    monkeypatch.setattr(delivery, "deliver_brief", fake_deliver)

    if logbook_fail:
        def boom(*args, **kwargs):
            raise RuntimeError("disco lleno")

        monkeypatch.setattr(logbook, "append_call", boom)

    return captured


def test_main_devuelve_0_si_entrega_ok(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["brief.py", "--telegram", "--no-open"])
    captured = _setup_main_test(
        monkeypatch, tmp_path,
        {"markdown": "m.md", "html": "h.html", "telegram": "enviado"},
    )

    code = brief.main()

    assert code == brief.EXIT_OK
    assert captured["called"] is True
    assert captured["method"] == "telegram"
    assert captured["config"]["open_browser"] is False


def test_main_devuelve_error_si_telegram_falla(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["brief.py", "--telegram", "--no-open"])
    _setup_main_test(
        monkeypatch, tmp_path,
        {"markdown": "m.md", "html": "h.html", "telegram": "error"},
    )

    code = brief.main()

    assert code == brief.EXIT_DELIVERY_ERROR
    assert code != 0


def test_main_devuelve_error_si_falta_html_requerido(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["brief.py", "--html", "--no-open"])
    _setup_main_test(monkeypatch, tmp_path, {"markdown": "m.md"})

    code = brief.main()

    assert code == brief.EXIT_DELIVERY_ERROR


def test_main_entrega_aunque_falle_logbook_y_devuelve_error(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["brief.py", "--html", "--no-open"])
    captured = _setup_main_test(
        monkeypatch, tmp_path,
        {"markdown": "m.md", "html": "h.html"},
        logbook_fail=True,
    )

    code = brief.main()

    assert captured["called"] is True
    assert code == brief.EXIT_LOGBOOK_ERROR
    assert code != 0
