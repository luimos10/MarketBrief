import json

from modules import delivery
from modules.delivery import deliver_brief, markdown_to_html, save_html


def test_markdown_escapa_html_crudo():
    out = markdown_to_html('<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>')
    assert "<script>" not in out
    assert "<img" not in out
    assert "&lt;script&gt;" in out


def test_markdown_blockquote_y_tabla():
    out = markdown_to_html("> cita con <b>html</b>\n\n| A | B |\n|---|---|\n| 1 | 2 |")
    assert "<blockquote>cita con &lt;b&gt;html&lt;/b&gt;</blockquote>" in out
    assert "<th>A</th>" in out
    assert "<td>1</td>" in out


def test_markdown_promueve_secciones_numeradas_a_h2():
    out = markdown_to_html("### 3. APEX ASSET: BTC (BIAS & EXECUTION)\n\nTexto")
    assert "<h2>3. APEX ASSET: BTC (BIAS &amp; EXECUTION)</h2>" in out
    assert "<h3>3. APEX ASSET" not in out


def test_markdown_deja_h3_no_numerados():
    out = markdown_to_html("### Key Levels\n\nTexto")
    assert "<h3>Key Levels</h3>" in out
    assert "<h2>Key Levels</h2>" not in out


def test_save_html_no_permite_breakout_de_script(tmp_path):
    structured = {"assets": {"BTC": {"nota": "</script><script>alert(1)</script>"}}}
    path = save_html(
        "# Titulo\n\nCuerpo con <script>alert(1)</script>",
        str(tmp_path),
        report_title="<b>titulo</b>",
        ai_label="gemini:test",
        open_browser=False,
        structured=structured,
    )
    html = open(path, encoding="utf-8").read()
    assert "</script><script>alert(1)" not in html
    assert "<\\/script>" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<title>&lt;b&gt;titulo&lt;/b&gt;" in html


def test_save_html_acepta_structured_normal(tmp_path):
    structured = {"assets": {"BTC": {"entry": 100.0, "stop": 98.0}}}
    path = save_html(
        "# Brief\n\nTexto normal",
        str(tmp_path),
        report_title="Sesgo Neutral | Analizado con gemini:test",
        ai_label="gemini:test",
        open_browser=False,
        structured=structured,
    )
    html = open(path, encoding="utf-8").read()
    assert 'var BRIEF_DATA = {"assets": {"BTC": {"entry": 100.0' in html
    assert "Texto normal" in html


def _stub_deliver_brief(monkeypatch, tg_ok=True):
    calls = {"send_telegram": False}

    monkeypatch.setattr(
        delivery, "save_markdown",
        lambda brief_text, output_dir: f"{output_dir}/brief.md",
    )

    def fake_save_html(*args, **kwargs):
        calls["open_browser"] = kwargs.get("open_browser")
        return f"{kwargs.get('output_dir', args[1])}/brief.html"

    monkeypatch.setattr(delivery, "save_html", fake_save_html)

    def fake_send(*args, **kwargs):
        calls["send_telegram"] = True
        return tg_ok

    monkeypatch.setattr(delivery, "send_telegram_html", fake_send)
    return calls


def _delivery_cfg(tmp_path, open_browser):
    return {
        "output_dir": str(tmp_path),
        "ai_provider": "gemini",
        "ai_model": "test",
        "prompt_version": "v2.0",
        "open_browser": open_browser,
        "telegram_token": "token",
        "telegram_chat_id": "chat",
    }


def test_deliver_brief_html_abre_navegador_si_open_browser_true(monkeypatch, tmp_path):
    calls = _stub_deliver_brief(monkeypatch)
    results = deliver_brief(
        "# Titulo\n\nCuerpo", "html", _delivery_cfg(tmp_path, True))

    assert calls["open_browser"] is True
    assert calls["send_telegram"] is False
    assert results["html"].endswith(".html")
    assert "telegram" not in results


def test_deliver_brief_telegram_no_fuerza_open_browser(monkeypatch, tmp_path):
    calls = _stub_deliver_brief(monkeypatch)
    results = deliver_brief(
        "# Titulo\n\nCuerpo", "telegram", _delivery_cfg(tmp_path, True))

    assert calls["open_browser"] is False
    assert calls["send_telegram"] is True
    assert results["telegram"] == "enviado"


def test_deliver_brief_telegram_respeta_open_browser_false(monkeypatch, tmp_path):
    calls = _stub_deliver_brief(monkeypatch)
    deliver_brief("# Titulo\n\nCuerpo", "telegram",
                  _delivery_cfg(tmp_path, False))

    assert calls["open_browser"] is False


def test_deliver_brief_both_abre_solo_si_open_browser_true(monkeypatch, tmp_path):
    calls = _stub_deliver_brief(monkeypatch)
    deliver_brief("# Titulo\n\nCuerpo", "both", _delivery_cfg(tmp_path, True))
    assert calls["open_browser"] is True

    calls = _stub_deliver_brief(monkeypatch)
    deliver_brief("# Titulo\n\nCuerpo", "both", _delivery_cfg(tmp_path, False))
    assert calls["open_browser"] is False


def test_deliver_brief_refleja_error_de_telegram(monkeypatch, tmp_path):
    _stub_deliver_brief(monkeypatch, tg_ok=False)
    results = deliver_brief(
        "# Titulo\n\nCuerpo", "telegram", _delivery_cfg(tmp_path, False))

    assert results["telegram"] == "error"


def test_save_html_incluye_panel_direccional_wilson_y_baselines(tmp_path):
    perf = {
        "aggregated": {
            "direction_filled": {
                "win": 1, "loss": 1, "flat": 1, "n": 3,
                "win_rate": 33.3, "win_ci95": [6.1, 79.2],
                "sample_insufficient": True,
                "baselines": {
                    "always_long": {"win": 1, "loss": 1, "flat": 1,
                                    "n": 3, "win_rate": 33.3},
                },
            },
        },
    }
    path = save_html(
        "# Brief\n\nTexto",
        str(tmp_path),
        report_title="Titulo",
        ai_label="gemini:test",
        open_browser=False,
        perf=perf,
    )
    html = open(path, encoding="utf-8").read()
    assert '"direction_filled"' in html
    assert "win_ci95" in html
    assert "Líneas base vs sistema" in html
    assert "muestra insuficiente" in html
    assert "EV (no calibrado)" in html
