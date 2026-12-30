from datetime import datetime, timezone

import pandas as pd

from modules.delivery import save_html
from modules.logbook import append_call, save_json_sidecar
from modules.prompt_builder import build_full_prompt
from modules.session import EXCHANGE_HOLIDAYS, is_exchange_holiday, session_snapshot


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_sesion_respeta_dst_ny_verano_e_invierno():
    winter = session_snapshot(_utc(2026, 1, 15, 12, 0))
    summer = session_snapshot(_utc(2026, 7, 15, 12, 0))
    assert winter["slug"] == "ny"
    assert summer["slug"] == "ny"
    # 09:30 NY = 14:30 UTC en invierno (EST), 13:30 UTC en verano (EDT).
    assert winter["opens_at"].astimezone(timezone.utc) == _utc(2026, 1, 15, 14, 30)
    assert summer["opens_at"].astimezone(timezone.utc) == _utc(2026, 7, 15, 13, 30)


def test_sesion_salta_feriados_de_bolsa():
    # 2026-07-03 es feriado NYSE (Independence Day observed).
    assert is_exchange_holiday("ny", datetime(2026, 7, 3).date())
    snap = session_snapshot(_utc(2026, 7, 3, 12, 0))  # 08:00 NY
    assert snap["slug"] == "tokio"
    assert f"{snap['date']:%Y-%m-%d}" == "2026-07-06"
    # 2026-12-25 Navidad: NY y Londres cerrados (Tokio opera).
    christmas = datetime(2026, 12, 25).date()
    assert christmas in EXCHANGE_HOLIDAYS["ny"]
    assert christmas in EXCHANGE_HOLIDAYS["londres"]


def test_fecha_prompt_en_espanol_y_utc_ny():
    out = build_full_prompt(
        {"timestamp": "2026-07-15T12:00:00Z"}, "PROMPT",
        "Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md",
        now_utc=_utc(2026, 7, 15, 12, 0))
    assert "miércoles, 15 de julio de 2026" in out
    assert "08:00 ET; 12:00 UTC" in out


def test_sesion_fijada_al_inicio_en_sidecar_logbook_y_html(tmp_path):
    # 2026-10-19 08:00 UTC -> sesión NY del 2026-10-19.
    run_utc = _utc(2026, 10, 19, 8, 0)
    sidecar = save_json_sidecar(str(tmp_path), {"assets": {}}, now_utc=run_utc)
    assert sidecar.endswith("brief_2026-10-19_ny.json")

    path = append_call(
        str(tmp_path), {"assets": {}}, market_snapshot={"prices": {}},
        metadata={"ai_label": "gemini:test", "prompt_version": "v2.0.1"},
        now_utc=run_utc)
    import json
    row = json.loads(open(path, encoding="utf-8").readline())
    assert row["session"] == "ny"
    assert row["timestamp"].startswith("2026-10-19T08:00:00")

    p = save_html(
        "# Brief\n\nTexto", str(tmp_path), report_title="Titulo",
        ai_label="gemini:test", open_browser=False, now_utc=run_utc)
    assert p.endswith("brief_2026-10-19_ny.html")


def test_macro_calendar_usa_fecha_ny_y_devuelve_timezone(monkeypatch):
    from modules import data_fetcher
    from zoneinfo import ZoneInfo

    captured = {}

    class _Resp:
        status_code = 200

        def json(self):
            return [{"impact": "High", "country": "US",
                     "date": "2026-12-30 08:30:00",
                     "event": "GDP", "previous": "1", "estimate": "2"}]

    def fake_get(url, params=None, timeout=10):
        captured.update(params or {})
        return _Resp()

    monkeypatch.setattr(data_fetcher.requests, "get", fake_get)
    out = data_fetcher.fetch_macro_calendar.__wrapped__("key", "US")
    expected = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
    assert captured["from"] == expected
    assert captured["to"] == expected
    assert out["timezone"] == "America/New_York"
    assert out["fecha"] == expected
