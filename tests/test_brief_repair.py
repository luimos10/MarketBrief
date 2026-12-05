from brief import _repair_md_json_and_cierre


def test_reparacion_inserta_cierre_antes_del_json():
    md = ("# Brief\n\n## 1. ROL\n\nTexto.\n\n"
          '```json\n{"report": {"date": "2026-12-03"}}\n```\n')
    out = _repair_md_json_and_cierre(md)

    assert out.count("## 13. CONCLUSIÓN Y PLAN DE ACCIÓN") == 1
    assert out.count("## 14. REGLAS DE CALIDAD Y TRANSPARENCIA") == 1
    assert out.index("## 13.") < out.index("```json")
    assert out.index("## 14.") < out.index("```json")


def test_reparacion_no_duplica_secciones_existentes():
    md = ("# Brief\n\n## 13. CONCLUSIÓN Y PLAN DE ACCIÓN\n\nTexto.\n\n"
          "## 14. REGLAS DE CALIDAD Y TRANSPARENCIA\n\nTexto.\n\n"
          '```json\n{"report": {}}\n```\n')
    out = _repair_md_json_and_cierre(md)
    assert out == md
