from modules.prompt_builder import build_full_prompt, get_system_prompt

DATA = {"timestamp": "2026-12-03 08:30"}


def test_maestro_no_inyecta_esquema_legacy():
    out = build_full_prompt(
        DATA, "CONTENIDO MAESTRO v2.0",
        "Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md",
    )
    assert "CONTENIDO MAESTRO v2.0" in out
    assert "ESQUEMA JSON OBLIGATORIO" not in out


def test_template_legacy_si_inyecta_esquema():
    out = build_full_prompt(DATA, "CONTENIDO LEGACY", "prompt_template.txt")
    assert "ESQUEMA JSON OBLIGATORIO" in out


def test_system_prompt_v2_por_defecto():
    sp = get_system_prompt(
        "Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md")
    assert "14 secciones" in sp
    assert "equipo de analistas" in sp


def test_system_prompt_legacy_para_ab():
    sp = get_system_prompt(
        "Prompt Maestro — Institutional Pre-Market Trading Intelligence Engine.md")
    assert "Head of Trading" in sp
    assert "14 secciones" not in sp
