from modules import fred
from modules.prompt_builder import format_data_context


def test_wtregen_se_convierte_de_millones_a_miles_de_millones():
    raw = {
        "spread_10y_2y": {
            "latest": -0.50, "delta_7d": 0.10, "date": "2026-12-16",
        },
        "rrp_balance": {
            "latest": 10.4, "delta_7d": -60.0, "date": "2026-12-29",
        },
        "tga_balance": {
            "latest": 962700.0, "delta_7d": -120000.0, "date": "2026-12-16",
        },
        "fed_funds_rate": {
            "latest": 3.75, "delta_7d": None, "date": "2026-12-15",
        },
    }

    snap = fred._build_fred_snapshot(raw, days_inverted=2)

    liq = snap["liquidity"]
    assert liq["tga_balance_billions"] == 962.7
    assert liq["tga_delta_7d_billions"] == -120.0
    assert liq["tga_date"] == "2026-12-16"
    assert liq["rrp_balance_billions"] == 10.4
    assert liq["rrp_delta_7d_billions"] == -60.0
    assert liq["rrp_date"] == "2026-12-29"

    yc = snap["yield_curve"]
    assert yc["spread_10y_2y"] == -0.50
    assert yc["spread_date"] == "2026-12-16"
    assert yc["inverted"] is True
    assert yc["days_inverted_recent"] == 2

    interp = " ".join(snap["interpretation"])
    assert "Curva 10-2 INVERTIDA (-0.50 pp" in interp
    assert "2 observaciones diarias consecutivas" in interp
    assert "RRP cayó 60B en 7d" in interp
    assert "TGA cayó 120B en 7d" in interp


def test_umbral_tga_usa_miles_de_millones_no_millones():
    # -40000 millones = -40B: no cruza el umbral de ±50B.
    raw_small = {"tga_balance": {"latest": 962700.0, "delta_7d": -40000.0,
                                 "date": "2026-12-16"}}
    snap_small = fred._build_fred_snapshot(raw_small, 0)
    assert snap_small["liquidity"]["tga_delta_7d_billions"] == -40.0
    assert not any("TGA" in s for s in snap_small["interpretation"])

    # -60000 millones = -60B: sí cruza el umbral.
    raw_big = {"tga_balance": {"latest": 962700.0, "delta_7d": -60000.0,
                               "date": "2026-12-16"}}
    snap_big = fred._build_fred_snapshot(raw_big, 0)
    assert snap_big["liquidity"]["tga_delta_7d_billions"] == -60.0
    assert any("TGA cayó 60B en 7d" in s for s in snap_big["interpretation"])


def test_dato_ausente_se_conserva_none_y_no_se_imprime():
    snap = fred._build_fred_snapshot({}, days_inverted=0)
    liq = snap["liquidity"]
    assert snap["yield_curve"]["spread_10y_2y"] is None
    assert liq["rrp_balance_billions"] is None
    assert liq["rrp_delta_7d_billions"] is None
    assert liq["tga_balance_billions"] is None
    assert liq["tga_delta_7d_billions"] is None
    assert snap["interpretation"] == []

    ctx = format_data_context({"timestamp": "2026-12-30 08:00",
                               "fred_macro": snap})
    assert "RRP balance" not in ctx
    assert "TGA balance" not in ctx


def test_conteo_inversion_cuenta_observaciones_no_dias_calendario():
    obs = [
        {"date": "2026-12-29", "value": "-0.30"},
        {"date": "2026-12-28", "value": "-0.20"},
        {"date": "2026-12-24", "value": "-0.10"},
        {"date": "2026-12-23", "value": "0.05"},
        {"date": "2026-12-22", "value": "-0.40"},
    ]
    assert fred._count_consecutive_negative_obs(obs) == 3
    assert fred._count_consecutive_negative_obs([]) == 0
    assert fred._count_consecutive_negative_obs([{"value": "."}]) == 0


def test_fetch_fred_macro_una_sola_llamada_a_t10y2y(monkeypatch):
    observations = {
        "T10Y2Y": [
            {"date": "2026-12-29", "value": "-0.30"},
            {"date": "2026-12-28", "value": "-0.20"},
            {"date": "2026-12-24", "value": "-0.10"},
            {"date": "2026-12-23", "value": "0.05"},
        ],
        "RRPONTSYD": [
            {"date": "2026-12-29", "value": "12.5"},
            {"date": "2026-12-22", "value": "10.0"},
        ],
        "WTREGEN": [
            {"date": "2026-12-16", "value": "962700"},
            {"date": "2026-12-09", "value": "925000"},
        ],
        "DFF": [{"date": "2026-12-15", "value": "3.75"}],
        "DGS10": [{"date": "2026-12-16", "value": "4.15"}],
        "DGS2": [{"date": "2026-12-16", "value": "3.55"}],
    }
    calls: list[str] = []

    def fake_fetch(series_id, api_key, limit=14):
        calls.append(series_id)
        return observations[series_id]

    monkeypatch.setattr(fred, "_fetch_series", fake_fetch)
    snap = fred.fetch_fred_macro.__wrapped__("test-key")

    assert calls.count("T10Y2Y") == 1
    assert snap["yield_curve"]["days_inverted_recent"] == 3
    assert snap["yield_curve"]["spread_date"] == "2026-12-29"
    assert snap["liquidity"]["tga_balance_billions"] == 962.7
    assert snap["liquidity"]["tga_delta_7d_billions"] == 37.7
    assert snap["liquidity"]["rrp_balance_billions"] == 12.5
    assert snap["liquidity"]["rrp_delta_7d_billions"] == 2.5
    assert snap["liquidity"]["rrp_date"] == "2026-12-29"
    assert snap["liquidity"]["tga_date"] == "2026-12-16"


def test_contexto_fred_muestra_fechas_unidades_y_omite_delta_ausente():
    raw = {
        "spread_10y_2y": {
            "latest": -0.50, "delta_7d": None, "date": "2026-12-16",
        },
        "rrp_balance": {
            "latest": 10.4, "delta_7d": None, "date": "2026-12-29",
        },
        "tga_balance": {
            "latest": 962700.0, "delta_7d": -120000.0, "date": "2026-12-16",
        },
        "us10y_yield": {"latest": 4.15, "delta_7d": None, "date": "2026-12-16"},
        "us2y_yield": {"latest": 3.55, "delta_7d": None, "date": "2026-12-16"},
    }
    snap = fred._build_fred_snapshot(raw, days_inverted=2)
    ctx = format_data_context({"timestamp": "2026-12-30 08:00",
                               "fred_macro": snap})

    assert "Spread 10Y-2Y (2026-12-16): -0.50 pp" in ctx
    assert "observaciones diarias consecutivas en inversión: 2" in ctx
    assert "RRP balance (2026-12-29): $10.4B" in ctx
    assert "TGA balance (prom. semanal) (2026-12-16): $962.7B  (Δ 7d: -120.0B)" in ctx
    assert "Δ 7d: None" not in ctx
