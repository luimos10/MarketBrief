"""
╔══════════════════════════════════════════════════════╗
║         FRED — Macro liquidez + yield curve           ║
║  Series clave de la Federal Reserve (St. Louis Fed). ║
║  Free key en https://fred.stlouisfed.org/docs/api/    ║
╚══════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import requests

from modules.cache import cached

logger = logging.getLogger("MarketBrief")

FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"

# Series clave para macro liquidity y yield curve regime.
# Unidades FRED: RRPONTSYD en miles de millones de USD (billions);
# WTREGEN en millones de USD (millions, promedio semanal terminado el miércoles).
SERIES = {
    "T10Y2Y":    "spread_10y_2y",    # 10Y-2Y spread (inversion = recession signal)
    "RRPONTSYD": "rrp_balance",      # Overnight reverse repo balance (Fed drain)
    "WTREGEN":   "tga_balance",      # Treasury General Account
    "DFF":       "fed_funds_rate",   # Effective Fed funds rate
    "DGS10":     "us10y_yield",      # 10Y treasury yield (validation)
    "DGS2":      "us2y_yield",       # 2Y treasury yield (validation)
}

MILLIONS_PER_BILLION = 1000.0
LIQUIDITY_DELTA_THRESHOLD_B = 50.0  # ±50 mil millones USD (~$50B) en 7 días


def _millions_to_billions(value_millions: float | None) -> float | None:
    """Convierte millones de USD (FRED) a miles de millones, redondeado a 0.1."""
    if value_millions is None:
        return None
    return round(value_millions / MILLIONS_PER_BILLION, 1)


def _fetch_series(series_id: str, api_key: str, limit: int = 14) -> list[dict]:
    """Pide las últimas N observaciones de una serie FRED."""
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": limit,
    }
    r = requests.get(FRED_BASE, params=params, timeout=15)
    r.raise_for_status()
    return r.json().get("observations", [])


def _parse_value(v) -> float | None:
    """FRED usa '.' para missing. Devuelve float o None."""
    if v in (None, "", "."):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _latest_and_delta(obs: list[dict], days_back: int = 7) -> dict:
    """De una serie FRED ordenada desc, extrae último valor + delta vs ~7 días."""
    if not obs:
        return {"latest": None, "delta_7d": None, "date": None}
    latest_val = _parse_value(obs[0].get("value"))
    latest_date = obs[0].get("date")
    delta = None
    cutoff = datetime.strptime(latest_date, "%Y-%m-%d") - timedelta(days=days_back)
    for o in obs[1:]:
        try:
            d = datetime.strptime(o.get("date", ""), "%Y-%m-%d")
        except Exception:
            continue
        if d <= cutoff:
            old_val = _parse_value(o.get("value"))
            if old_val is not None and latest_val is not None:
                delta = round(latest_val - old_val, 4)
            break
    return {"latest": latest_val, "delta_7d": delta, "date": latest_date}


def _count_consecutive_negative_obs(obs: list[dict]) -> int:
    """Cuenta observaciones diarias recientes consecutivas con valor < 0.

    `obs` debe venir ordenada de más reciente a más antigua. Cuenta
    observaciones (días hábiles con dato), no días calendario.
    """
    count = 0
    for o in obs or []:
        v = _parse_value(o.get("value"))
        if v is None or v >= 0:
            break
        count += 1
    return count


def _build_fred_snapshot(raw: dict, days_inverted: int) -> dict:
    """Arma yield curve, liquidez (en miles de millones) e interpretaciones.

    Función pura: no hace red. Convierte WTREGEN (millones USD) a miles de
    millones y conserva `None` cuando falta un dato (nunca lo reemplaza por 0).
    """
    spread_row = raw.get("spread_10y_2y", {})
    spread = spread_row.get("latest")
    inverted = spread is not None and spread < 0

    yield_curve = {
        "spread_10y_2y": spread,
        "spread_date": spread_row.get("date"),
        "us10y": raw.get("us10y_yield", {}).get("latest"),
        "us2y":  raw.get("us2y_yield", {}).get("latest"),
        "inverted": inverted,
        "days_inverted_recent": days_inverted,
    }

    rrp = raw.get("rrp_balance", {})
    tga = raw.get("tga_balance", {})
    rrp_latest = rrp.get("latest")
    rrp_delta = rrp.get("delta_7d")

    liquidity = {
        "rrp_balance_billions": (
            round(rrp_latest, 1) if rrp_latest is not None else None
        ),
        "rrp_delta_7d_billions": (
            round(rrp_delta, 1) if rrp_delta is not None else None
        ),
        "rrp_date": rrp.get("date"),
        "tga_balance_billions": _millions_to_billions(tga.get("latest")),
        "tga_delta_7d_billions": _millions_to_billions(tga.get("delta_7d")),
        "tga_date": tga.get("date"),
        "fed_funds_rate": raw.get("fed_funds_rate", {}).get("latest"),
    }

    # Interpretaciones cualitativas
    interp = []
    if inverted:
        interp.append(
            f"Curva 10-2 INVERTIDA ({spread:+.2f} pp, "
            f"~{days_inverted} observaciones diarias consecutivas) — "
            "señal histórica de recesión a 12-18m."
        )
    elif spread is not None and spread < 0.25:
        interp.append(
            f"Curva 10-2 muy plana ({spread:+.2f} pp) — riesgo de inversión próxima."
        )
    elif spread is not None:
        interp.append(
            f"Curva 10-2 positiva ({spread:+.2f} pp) — sin señal de recesión."
        )

    rrp_delta_b = liquidity.get("rrp_delta_7d_billions")
    if rrp_delta_b is not None:
        if rrp_delta_b < -LIQUIDITY_DELTA_THRESHOLD_B:
            interp.append(
                f"RRP cayó {abs(rrp_delta_b):.0f}B en 7d — liquidez "
                "saliendo del Fed hacia mercados (bullish risk-on)."
            )
        elif rrp_delta_b > LIQUIDITY_DELTA_THRESHOLD_B:
            interp.append(
                f"RRP subió {rrp_delta_b:.0f}B en 7d — drenaje de liquidez "
                "(bearish risk-on)."
            )

    tga_delta_b = liquidity.get("tga_delta_7d_billions")
    if tga_delta_b is not None:
        if tga_delta_b < -LIQUIDITY_DELTA_THRESHOLD_B:
            interp.append(
                f"TGA cayó {abs(tga_delta_b):.0f}B en 7d — Tesoro gastando, "
                "liquidez entrando a mercados."
            )
        elif tga_delta_b > LIQUIDITY_DELTA_THRESHOLD_B:
            interp.append(
                f"TGA subió {tga_delta_b:.0f}B en 7d — Tesoro acumulando, "
                "drenaje de liquidez."
            )

    return {
        "yield_curve": yield_curve,
        "liquidity": liquidity,
        "interpretation": interp,
        "source": "FRED (St. Louis Fed)",
    }


@cached("macro_calendar")
def fetch_fred_macro(api_key: str = "") -> dict:
    """
    Obtiene un snapshot compacto de macro liquidity + yield curve desde FRED.

    Unidades de salida:
      - `rrp_balance_billions` / `rrp_delta_7d_billions`: miles de millones USD
        (RRPONTSYD ya viene en billions).
      - `tga_balance_billions` / `tga_delta_7d_billions`: miles de millones USD
        (WTREGEN viene en millones; se divide por 1000).
      - `spread_10y_2y`: puntos porcentuales (pp).
      - Cada liquidez incluye su fecha (`rrp_date`, `tga_date`); el spread
        incluye `spread_date`.
      - Datos ausentes se conservan como `None`.

    Retorna:
      {
        "yield_curve": { "spread_10y_2y": ..., "spread_date": ...,
                         "us10y": ..., "us2y": ...,
                         "inverted": bool, "days_inverted_recent": int },
        "liquidity":   { "rrp_balance_billions": ..., "rrp_delta_7d_billions": ...,
                         "rrp_date": ..., "tga_balance_billions": ...,
                         "tga_delta_7d_billions": ..., "tga_date": ...,
                         "fed_funds_rate": ... },
        "interpretation": [ "...", "..." ],
        "source": "FRED (St. Louis Fed)"
      }
    """
    if not api_key:
        return {
            "info": "FRED_API_KEY no configurada — sección macro Fed se omitirá.",
            "yield_curve": {},
            "liquidity": {},
            "interpretation": [],
        }

    raw = {}
    t10_obs: list[dict] = []
    for series_id, alias in SERIES.items():
        try:
            obs = _fetch_series(series_id, api_key)
            raw[alias] = _latest_and_delta(obs)
            if series_id == "T10Y2Y":
                t10_obs = obs
        except Exception as e:
            logger.warning(f"  FRED {series_id}: {e}")
            raw[alias] = {"latest": None, "delta_7d": None, "date": None}

    days_inverted = _count_consecutive_negative_obs(t10_obs)
    return _build_fred_snapshot(raw, days_inverted)
