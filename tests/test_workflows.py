import re
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "market-brief.yml"


def _step_env(step_name: str) -> dict[str, str]:
    text = WORKFLOW.read_text(encoding="utf-8")
    pattern = re.compile(
        r"- name:\s*" + re.escape(step_name) + r"\s*\n"
        r"\s+env:\s*\n((?:\s+[A-Z0-9_]+:.*\n)+)"
    )
    match = pattern.search(text)
    assert match, f"No se encontró el step '{step_name}' con bloque env"
    env = {}
    for line in match.group(1).splitlines():
        m = re.match(r"\s+([A-Z0-9_]+):\s*(.+?)\s*$", line)
        if m:
            env[m.group(1)] = m.group(2)
    return env


def test_generate_step_pasa_fallbacks_ia_y_version_prompt():
    env = _step_env("Generate & deliver brief")

    assert env["GROQ_API_KEY"] == "${{ secrets.GROQ_API_KEY }}"
    assert env["OPENROUTER_API_KEY"] == "${{ secrets.OPENROUTER_API_KEY }}"
    assert env["AI_MODEL"] == "${{ vars.AI_MODEL || 'gemini' }}"
    assert env["PROMPT_VERSION"] == "${{ vars.PROMPT_VERSION || 'v2.0' }}"
    assert env["OPENROUTER_MODEL"] == (
        "${{ vars.OPENROUTER_MODEL || 'nvidia/nemotron-3-ultra-550b-a55b:free' }}"
    )
    assert env["GROQ_MODEL"] == (
        "${{ vars.GROQ_MODEL || 'llama-3.3-70b-versatile' }}"
    )


def test_generate_step_conserva_keys_existentes():
    env = _step_env("Generate & deliver brief")

    for key in (
        "GEMINI_API_KEY",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "CMC_API_KEY",
        "FMP_API_KEY",
        "FRED_API_KEY",
        "CRYPTOPANIC_API_KEY",
        "FINNHUB_API_KEY",
    ):
        assert key in env, f"Falta {key} en el env del step de generación"
