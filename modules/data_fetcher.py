"""
╔══════════════════════════════════════════════════════╗
║         MÓDULO DE RECOLECCIÓN DE DATOS                ║
║  Obtiene precios, derivados, y métricas de mercado    ║
╚══════════════════════════════════════════════════════╝
"""

import yfinance as yf
import ccxt
import requests
import json
import math
import pandas as pd
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

from modules.cache import cached

logger = logging.getLogger("MarketBrief")

# Temporalidades que alimentan indicadores de señal en el pipeline del brief.
# (timeframe, limite de velas por request)
OHLCV_SPEC = (
    ("15m", 1000),
    ("1h", 1000),
    ("4h", 400),
    ("1d", 400),
    ("1w", 260),
)
OHLCV_INTERVAL_SECONDS = {
    "15m": 15 * 60,
    "1h": 60 * 60,
    "4h": 4 * 60 * 60,
    "1d": 24 * 60 * 60,
    "1w": 7 * 24 * 60 * 60,
}
CORR_LOOKBACK_DAYS = 90
CORR_MIN_OBS = 10


def _safe_int(value, default=0):
    """int() tolerante a NaN/None/no numérico (volúmenes de índices)."""
    try:
        f = float(value)
        if f != f:  # NaN
            return default
        return int(f)
    except (TypeError, ValueError):
        return default


def _safe_float(value, default=None):
    """float() tolerante a None/NaN/inf/no numérico."""
    if value is None or isinstance(value, bool):
        return default
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(f):
        return default
    return f


def _filter_closed_ohlcv(rows, timeframe: str,
                         now_utc: datetime | None = None) -> list:
    """Filtra velas OHLCV ccxt/Bybit/OKX a solo velas CERRADAS.

    Formato esperado: [[ts_ms, open, high, low, close, volume], ...].
    Ordena ascendente por timestamp y devuelve una lista nueva.
    """
    if not rows:
        return []
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_ms = now.timestamp() * 1000.0
    secs = OHLCV_INTERVAL_SECONDS.get(timeframe, 86400)
    out = []
    for c in rows:
        try:
            ts = float(c[0])
        except (TypeError, ValueError, IndexError):
            continue
        # Una vela está cerrada si su cierre (apertura + duración) <= ahora.
        if ts + secs * 1000.0 <= now_ms:
            out.append([ts, float(c[1]), float(c[2]), float(c[3]),
                        float(c[4]), float(c[5])])
    out.sort(key=lambda x: x[0])
    # Deduplicar por timestamp conservando la última lectura.
    dedup = {}
    for row in out:
        dedup[row[0]] = row
    return [dedup[k] for k in sorted(dedup)]


def _filter_closed_df(df, timeframe: str,
                      now_utc: datetime | None = None):
    """Igual que `_filter_closed_ohlcv` pero para DataFrame de yfinance."""
    if df is None or getattr(df, "empty", True):
        return df
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    secs = OHLCV_INTERVAL_SECONDS.get(timeframe, 86400)
    keep = []
    for ts in df.index:
        try:
            t = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            else:
                t = t.astimezone(timezone.utc)
            # Margen de 1 segundo para no perder velas cerradas justo al borde.
            if (t + timedelta(seconds=secs)).timestamp() <= now.timestamp() + 1:
                keep.append(ts)
        except Exception:
            continue
    return df.loc[keep] if keep else df.iloc[0:0]


def _resample_weekly_closed(df, now_utc: datetime | None = None):
    """Resamplea velas diarias a semanales (lunes-domingo) solo cerradas."""
    if df is None or getattr(df, "empty", True):
        return df
    tmp = df.copy()
    ts_index = pd.to_datetime(tmp.index)
    if getattr(ts_index, "tz", None) is not None:
        ts_index = ts_index.tz_convert("UTC").tz_localize(None)
    tmp.index = ts_index
    # Lunes de la semana de cada vela diaria.
    week_start = (tmp.index.normalize()
                  - pd.to_timedelta(tmp.index.normalize().weekday, unit="D"))
    tmp["_week_start"] = week_start
    weekly = tmp.groupby("_week_start").agg({
        "Open": "first", "High": "max", "Low": "min",
        "Close": "last", "Volume": "sum",
    })
    weekly.index = pd.DatetimeIndex(weekly.index)
    # Quitar semanas aún abiertas (lunes + 7 días > ahora).
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    keep = [
        idx for idx in weekly.index
        if datetime(idx.year, idx.month, idx.day, tzinfo=timezone.utc)
        + timedelta(days=7) <= now
    ]
    if not keep:
        return weekly.iloc[0:0]
    return weekly.loc[keep]


def _ohlcv_last5(rows: list) -> list:
    return [
        {"open": c[1], "high": c[2], "low": c[3],
         "close": c[4], "volume": c[5]}
        for c in (rows or [])[-5:]
    ]


def _binance_rows_ascending(data) -> list:
    """Ordena respuestas de /futures/data/* por timestamp ascendente.

    La API devuelve las observaciones más recientes primero y los valores
    numéricos como strings; normalizamos ambos para no usar la más vieja.
    """
    if not isinstance(data, list):
        return []
    rows = [d for d in data if isinstance(d, dict)]
    rows.sort(key=lambda d: _safe_float(d.get("timestamp"), 0.0) or 0.0)
    return rows


@cached("yfinance_daily")
def fetch_yfinance_data(symbols: dict) -> dict:
    """
    Obtiene datos de precios desde Yahoo Finance.
    Incluye: precio actual, cambio %, VWAP aproximado, volumen.
    Cacheado: 1h (velas diarias rara vez cambian intradía).
    """
    results = {}
    now_utc = datetime.now(timezone.utc)
    try:
        from config import YFINANCE_PRINCIPAL
        intraday_names = set(YFINANCE_PRINCIPAL) | {"Silver (XAGUSD)"}
    except Exception:
        intraday_names = set(symbols)
    for name, ticker in symbols.items():
        try:
            asset = yf.Ticker(ticker)
            fetch_intraday = name in intraday_names

            # Datos intraday (3m 1h / 60d 15m) para indicadores multi-TF.
            hist_1h = (asset.history(period="3mo", interval="1h")
                       if fetch_intraday else pd.DataFrame())
            hist_15m = (asset.history(period="60d", interval="15m")
                        if fetch_intraday else pd.DataFrame())

            # Datos daily (5y: EMA200 diaria + resample semanal con >200 velas)
            hist_daily = asset.history(period="5y", interval="1d")

            if hist_daily.empty:
                results[name] = {"error": "Sin datos disponibles"}
                continue

            current_price = hist_daily["Close"].iloc[-1]
            prev_close = hist_daily["Close"].iloc[-2] if len(
                hist_daily) > 1 else current_price

            # Cambio 24h
            change_24h = ((current_price - prev_close) / prev_close) * 100

            # Cambio 7d
            if len(hist_daily) >= 7:
                price_7d_ago = hist_daily["Close"].iloc[-7]
                change_7d = ((current_price - price_7d_ago) /
                             price_7d_ago) * 100
            else:
                change_7d = None

            # Volumen promedio 20d — tail(20) usa la ventana más reciente
            vol_20d_avg = hist_daily["Volume"].tail(20).mean() if len(
                hist_daily) >= 20 else hist_daily["Volume"].mean()
            vol_current = hist_daily["Volume"].iloc[-1]

            # La última vela diaria puede ser la sesión EN CURSO (parcial):
            # futuros casi todo el día, índices/equities durante premarket y
            # sesión US. Compararla contra el promedio 20d completo subestima
            # la participación; se usa la última vela COMPLETA para el ratio
            # y se expone aparte el avance de hoy.
            vela_parcial = False
            try:
                last_ts = hist_daily.index[-1]
                tz = getattr(last_ts, "tzinfo", None)
                now_ref = datetime.now(tz) if tz else datetime.now(timezone.utc)
                vela_parcial = last_ts.date() == now_ref.date()
            except Exception:
                vela_parcial = False

            vol_ratio_hoy = None
            if vol_20d_avg > 0:
                if vela_parcial and len(hist_daily) >= 2:
                    vol_ratio = hist_daily["Volume"].iloc[-2] / vol_20d_avg
                    vol_ratio_hoy = vol_current / vol_20d_avg
                else:
                    vol_ratio = vol_current / vol_20d_avg
            else:
                vol_ratio = 0

            # VWAP de la sesión actual (misma fecha local de las velas 1h)
            if not hist_1h.empty and len(hist_1h) > 0:
                try:
                    last_idx = hist_1h.index[-1]
                    last_day = last_idx.date()
                    today_data = hist_1h[
                        [idx.date() == last_day for idx in hist_1h.index]
                    ]
                except Exception:
                    today_data = hist_1h.tail(24)
                if len(today_data) > 0 and today_data["Volume"].sum() > 0:
                    typical = ((today_data["High"] + today_data["Low"]
                                + today_data["Close"]) / 3.0)
                    vwap = (typical * today_data["Volume"]).sum() / \
                        today_data["Volume"].sum()
                else:
                    vwap = current_price
            else:
                vwap = current_price

            # Niveles clave (máximos y mínimos recientes)
            high_20d = hist_daily["High"].tail(20).max()
            low_20d = hist_daily["Low"].tail(20).min()
            high_5d = hist_daily["High"].tail(5).max()
            low_5d = hist_daily["Low"].tail(5).min()

            change_7d_pct = round(change_7d, 2) if (
                change_7d is not None and change_7d == change_7d) else "N/A"

            results[name] = {
                "precio_actual": round(current_price, 4),
                "cambio_24h_pct": round(change_24h, 2),
                "cambio_7d_pct": change_7d_pct,
                "volumen_actual": _safe_int(vol_current, "N/A"),
                "volumen_avg_20d": _safe_int(vol_20d_avg, "N/A"),
                # Ratio sobre la última vela diaria COMPLETA (ver arriba)
                "volumen_ratio": round(vol_ratio, 2),
                "vela_diaria_parcial": vela_parcial,
                "vwap_diario": round(vwap, 4),
                "high_20d": round(high_20d, 4),
                "low_20d": round(low_20d, 4),
                "high_5d": round(high_5d, 4),
                "low_5d": round(low_5d, 4),
                "precio_sobre_vwap": current_price > vwap,
                # Series completas para indicadores multi-TF (solo velas
                # cerradas; se eliminan del output final tras computarlas).
                "_hist_daily_full": _filter_closed_df(hist_daily, "1d", now_utc),
                "_hist_weekly_full": _resample_weekly_closed(
                    _filter_closed_df(hist_daily, "1d", now_utc), now_utc),
                "_hist_1h_full": _filter_closed_df(hist_1h, "1h", now_utc),
                "_hist_15m_full": _filter_closed_df(hist_15m, "15m", now_utc),
            }
            if vol_ratio_hoy is not None:
                results[name]["volumen_hoy_parcial_ratio"] = round(vol_ratio_hoy, 2)

        except Exception as e:
            logger.error(f"Error obteniendo datos de {name}: {e}")
            results[name] = {"error": str(e)}

    return results


@cached("crypto_realtime")
def fetch_crypto_data(symbol_pair: str = "BTC/USDT",
                      symbol_raw: str = "BTCUSDT") -> dict:
    """
    Obtiene datos de derivados crypto desde Binance para UN símbolo.
    Incluye: OI, funding rate, precios de futuros, L/S ratios, OHLCV.
    Cacheado: 60s (ticker realtime).
    """
    result = {}
    now_utc = datetime.now(timezone.utc)
    try:
        exchange = ccxt.binance({
            "enableRateLimit": True,
            "options": {"defaultType": "future"},
        })

        ticker = exchange.fetch_ticker(symbol_pair)
        result.update({
            "precio": ticker.get("last"),
            "high_24h": ticker.get("high"),
            "low_24h": ticker.get("low"),
            "volumen_24h_usd": ticker.get("quoteVolume"),
            "cambio_24h_pct": ticker.get("percentage"),
        })

        # Funding Rate
        try:
            funding = exchange.fetch_funding_rate(symbol_pair)
            result["funding_rate"] = funding.get("fundingRate")
            result["next_funding_time"] = str(funding.get("fundingDatetime", ""))
        except Exception as e:
            logger.warning(f"[{symbol_raw}] funding rate: {e}")
            result["funding_rate"] = "N/A"

        # Open Interest
        try:
            oi = exchange.fetch_open_interest(symbol_pair)
            result["open_interest"] = oi.get("openInterestAmount")
            result["open_interest_value"] = oi.get("openInterestValue")
        except Exception as e:
            logger.warning(f"[{symbol_raw}] OI: {e}")
            result["open_interest"] = "N/A"

        # Order Book
        try:
            ob = exchange.fetch_order_book(symbol_pair, limit=20)
            bid_depth = sum([b[1] for b in ob["bids"][:10]])
            ask_depth = sum([a[1] for a in ob["asks"][:10]])
            result["bid_depth_top10"] = round(bid_depth, 4)
            result["ask_depth_top10"] = round(ask_depth, 4)
            result["bid_ask_ratio"] = round(bid_depth / ask_depth, 2) \
                if ask_depth > 0 else "N/A"
        except Exception as e:
            logger.warning(f"[{symbol_raw}] order book: {e}")

        # OHLCV multi-TF — LISTA COMPLETA de velas CERRADAS para indicadores
        for tf, limit in OHLCV_SPEC:
            try:
                raw_candles = exchange.fetch_ohlcv(symbol_pair, tf, limit=limit)
                candles = _filter_closed_ohlcv(raw_candles, tf, now_utc)
                if not candles:
                    continue
                result[f"_ohlcv_{tf}_full"] = candles
                result[f"candles_{tf}_last5"] = _ohlcv_last5(candles)
            except Exception as e:
                logger.warning(f"[{symbol_raw}] OHLCV {tf}: {e}")

        # Long/Short Ratio (ordenar por timestamp; la API viene newest-first)
        try:
            resp = requests.get(
                "https://fapi.binance.com/futures/data/globalLongShortAccountRatio",
                params={"symbol": symbol_raw, "period": "1h", "limit": 5},
                timeout=10,
            )
            if resp.status_code == 200:
                ls_data = _binance_rows_ascending(resp.json())
                latest = ls_data[-1] if ls_data else {}
                result["long_short_ratio"] = _safe_float(
                    latest.get("longShortRatio"))
                result["long_account_pct"] = _safe_float(
                    latest.get("longAccount"))
                result["short_account_pct"] = _safe_float(
                    latest.get("shortAccount"))
                result["long_short_trend_5h"] = [
                    {"ratio": _safe_float(d.get("longShortRatio")),
                     "long_pct": _safe_float(d.get("longAccount")),
                     "short_pct": _safe_float(d.get("shortAccount"))}
                    for d in ls_data[-5:]
                ]
        except Exception as e:
            logger.warning(f"[{symbol_raw}] L/S ratio: {e}")
            result["long_short_ratio"] = "N/A"

        # Taker Buy/Sell Volume (ordenar por timestamp y castear strings)
        try:
            resp = requests.get(
                "https://fapi.binance.com/futures/data/takerlongshortRatio",
                params={"symbol": symbol_raw, "period": "1h", "limit": 5},
                timeout=10,
            )
            if resp.status_code == 200:
                taker_data = _binance_rows_ascending(resp.json())
                latest = taker_data[-1] if taker_data else {}
                result["taker_buy_sell_ratio"] = _safe_float(
                    latest.get("buySellRatio"))
                result["taker_buy_vol"] = _safe_float(latest.get("buyVol"))
                result["taker_sell_vol"] = _safe_float(latest.get("sellVol"))
        except Exception as e:
            logger.warning(f"[{symbol_raw}] taker volume: {e}")
            result["taker_buy_sell_ratio"] = "N/A"

        # Top Trader Sentiment (misma normalización de orden y tipos)
        try:
            resp_acc = requests.get(
                "https://fapi.binance.com/futures/data/topLongShortAccountRatio",
                params={"symbol": symbol_raw, "period": "1h", "limit": 5},
                timeout=10,
            )
            resp_pos = requests.get(
                "https://fapi.binance.com/futures/data/topLongShortPositionRatio",
                params={"symbol": symbol_raw, "period": "1h", "limit": 5},
                timeout=10,
            )
            if resp_acc.status_code == 200:
                acc_data = _binance_rows_ascending(resp_acc.json())
                latest_acc = acc_data[-1] if acc_data else {}
                result["top_trader_long_short_account"] = _safe_float(
                    latest_acc.get("longShortRatio"))
                result["top_trader_long_account_pct"] = _safe_float(
                    latest_acc.get("longAccount"))
                result["top_trader_short_account_pct"] = _safe_float(
                    latest_acc.get("shortAccount"))
            if resp_pos.status_code == 200:
                pos_data = _binance_rows_ascending(resp_pos.json())
                latest_pos = pos_data[-1] if pos_data else {}
                result["top_trader_long_short_position"] = _safe_float(
                    latest_pos.get("longShortRatio"))
                result["top_trader_long_position_pct"] = _safe_float(
                    latest_pos.get("longAccount"))
                result["top_trader_short_position_pct"] = _safe_float(
                    latest_pos.get("shortAccount"))
        except Exception as e:
            logger.warning(f"[{symbol_raw}] top trader sentiment: {e}")
            result["top_trader_long_short_account"] = "N/A"

    except Exception as e:
        # Binance bloquea IPs de datacenter (HTTP 451 desde GitHub Actions).
        # Fallback no geobloqueado para recuperar precio + OHLCV (indicadores/bias).
        logger.warning(
            f"[{symbol_raw}] Binance no disponible ({e}); "
            f"usando fallback perpetuo Bybit -> OKX")
        fb = _fetch_crypto_fallback(symbol_raw, now_utc=now_utc)
        if "error" in fb:
            logger.error(
                f"Error en datos crypto {symbol_raw}: fallback falló ({fb['error']})")
            return {"error": fb["error"]}
        return fb

    return result


BYBIT_BASE = "https://api.bybit.com"
BYBIT_OHLCV_INTERVALS = {
    "15m": "15", "1h": "60", "4h": "240", "1d": "D", "1w": "W",
}
OKX_OHLCV_BARS = {
    "15m": "15m", "1h": "1H", "4h": "4H", "1d": "1D", "1w": "1W",
}


def _set_ohlcv_from_rows(out: dict, tf: str, rows: list) -> None:
    if not rows:
        return
    out[f"_ohlcv_{tf}_full"] = rows
    out[f"candles_{tf}_last5"] = _ohlcv_last5(rows)


def _fetch_bybit_perp(symbol_raw: str,
                      now_utc: datetime | None = None) -> dict:
    """Ticker + OHLCV + derivados desde Bybit linear perpetual (perp)."""
    now = now_utc or datetime.now(timezone.utc)
    out: dict = {
        "_fallback_source": "bybit_linear",
        "_ohlcv_source": "bybit_linear",
        "_futures_source": "bybit",
    }
    try:
        r = requests.get(
            f"{BYBIT_BASE}/v5/market/tickers",
            params={"category": "linear", "symbol": symbol_raw},
            timeout=10,
        )
        if r.status_code != 200:
            return {"error": f"bybit ticker HTTP {r.status_code}"}
        payload = r.json() or {}
        if str(payload.get("retCode", "0")) not in ("0", "None"):
            return {"error": f"bybit ticker retCode {payload.get('retCode')}"}
        rows = (payload.get("result") or {}).get("list") or []
        if not rows:
            return {"error": "bybit ticker sin datos"}
        t = rows[0]
        last = _safe_float(t.get("lastPrice"))
        if last is None:
            return {"error": "bybit ticker sin lastPrice"}
        pct = _safe_float(t.get("price24hPcnt"))
        out.update({
            "precio": last,
            "high_24h": _safe_float(t.get("highPrice24h")),
            "low_24h": _safe_float(t.get("lowPrice24h")),
            "volumen_24h_usd": _safe_float(t.get("turnover24h")),
            "cambio_24h_pct": (pct * 100.0) if pct is not None else None,
        })
        if _safe_float(t.get("fundingRate")) is not None:
            out["funding_rate"] = _safe_float(t.get("fundingRate"))
        if t.get("nextFundingTime"):
            out["next_funding_time"] = str(t.get("nextFundingTime"))
        if _safe_float(t.get("openInterest")) is not None:
            out["open_interest"] = _safe_float(t.get("openInterest"))
        if _safe_float(t.get("openInterestValue")) is not None:
            out["open_interest_value"] = _safe_float(t.get("openInterestValue"))

        for tf, limit in OHLCV_SPEC:
            try:
                kr = requests.get(
                    f"{BYBIT_BASE}/v5/market/kline",
                    params={
                        "category": "linear", "symbol": symbol_raw,
                        "interval": BYBIT_OHLCV_INTERVALS[tf],
                        "limit": min(limit, 1000),
                    },
                    timeout=10,
                )
                if kr.status_code != 200:
                    continue
                kdata = (kr.json() or {}).get("result") or {}
                raw = kdata.get("list") or []  # newest-first
                parsed = []
                for c in raw:
                    try:
                        parsed.append([float(c[0]), float(c[1]), float(c[2]),
                                       float(c[3]), float(c[4]), float(c[5])])
                    except (TypeError, ValueError, IndexError):
                        continue
                closed = _filter_closed_ohlcv(parsed, tf, now)
                _set_ohlcv_from_rows(out, tf, closed)
            except Exception as e:
                logger.warning(f"[{symbol_raw}] Bybit OHLCV {tf}: {e}")

        # Long/short account ratio (opcional; si falla queda N/A).
        try:
            ar = requests.get(
                f"{BYBIT_BASE}/v5/market/account-ratio",
                params={"category": "linear", "symbol": symbol_raw,
                        "period": "1h", "limit": 5},
                timeout=10,
            )
            if ar.status_code == 200:
                alist = (ar.json() or {}).get("result") or []
                alist = sorted(
                    [x for x in alist if isinstance(x, dict)],
                    key=lambda x: _safe_float(x.get("timestamp"), 0.0) or 0.0)
                if alist:
                    latest = alist[-1]
                    buy = _safe_float(latest.get("buyRatio"))
                    sell = _safe_float(latest.get("sellRatio"))
                    if buy is not None and sell:
                        out["long_short_ratio"] = round(buy / sell, 4)
                    out["long_account_pct"] = buy
                    out["short_account_pct"] = sell
                    trend = []
                    for x in alist[-5:]:
                        b = _safe_float(x.get("buyRatio"))
                        s = _safe_float(x.get("sellRatio"))
                        trend.append({
                            "ratio": round(b / s, 4) if (b is not None and s) else None,
                            "long_pct": b, "short_pct": s,
                        })
                    out["long_short_trend_5h"] = trend
        except Exception as e:
            logger.warning(f"[{symbol_raw}] Bybit L/S: {e}")

        if not out.get("_ohlcv_1d_full"):
            return {"error": "bybit sin velas 1d cerradas"}
        out.setdefault("funding_rate", "N/A")
        out.setdefault("open_interest", "N/A")
        out.setdefault("long_short_ratio", "N/A")
        out.setdefault("taker_buy_sell_ratio", "N/A")
        return out
    except Exception as e:
        return {"error": f"bybit: {e}"}


def _fetch_okx_perp(symbol_raw: str,
                    now_utc: datetime | None = None) -> dict:
    """Ticker + OHLCV + derivados desde OKX USDT Swap (perp)."""
    now = now_utc or datetime.now(timezone.utc)
    inst, _ = _okx_inst(symbol_raw)
    out: dict = {
        "_fallback_source": "okx_swap",
        "_ohlcv_source": "okx_swap",
        "_futures_source": "okx",
    }
    try:
        r = requests.get(f"{OKX_BASE}/api/v5/market/ticker",
                         params={"instId": inst}, timeout=10)
        if r.status_code != 200:
            return {"error": f"okx ticker HTTP {r.status_code}"}
        data = (r.json() or {}).get("data") or []
        if not data:
            return {"error": "okx ticker sin datos"}
        t = data[0]
        last = _safe_float(t.get("last"))
        if last is None:
            return {"error": "okx ticker sin last"}
        open24 = _safe_float(t.get("open24h"))
        vol_ccy = _safe_float(t.get("volCcy24h"))
        out.update({
            "precio": last,
            "high_24h": _safe_float(t.get("high24h")),
            "low_24h": _safe_float(t.get("low24h")),
            "volumen_24h_usd": (vol_ccy * last) if vol_ccy is not None else None,
            "cambio_24h_pct": (
                ((last - open24) / open24 * 100.0)
                if (open24 and open24 > 0) else None
            ),
        })

        for tf, limit in OHLCV_SPEC:
            try:
                kr = requests.get(
                    f"{OKX_BASE}/api/v5/market/candles",
                    params={
                        "instId": inst, "bar": OKX_OHLCV_BARS[tf],
                        "limit": min(limit, 300),
                    },
                    timeout=10,
                )
                if kr.status_code != 200:
                    continue
                raw = (kr.json() or {}).get("data") or []  # newest-first
                parsed = []
                for c in raw:
                    try:
                        parsed.append([float(c[0]), float(c[1]), float(c[2]),
                                       float(c[3]), float(c[4]), float(c[5])])
                    except (TypeError, ValueError, IndexError):
                        continue
                closed = _filter_closed_ohlcv(parsed, tf, now)
                _set_ohlcv_from_rows(out, tf, closed)
            except Exception as e:
                logger.warning(f"[{symbol_raw}] OKX OHLCV {tf}: {e}")

        out.update(_fetch_okx_futures(symbol_raw))
        out.setdefault("taker_buy_sell_ratio", "N/A")
        return out
    except Exception as e:
        return {"error": f"okx: {e}"}


def _fetch_crypto_fallback(symbol_raw: str,
                           now_utc: datetime | None = None) -> dict:
    """
    Fallback cuando Binance bloquea la IP (HTTP 451 en runners de datacenter).
    Usa perpetuos: Bybit linear perp primero, OKX USDT Swap después.
    No mezcla velas spot con derivados.
    """
    errors = []
    for label, fn in (("bybit", _fetch_bybit_perp), ("okx", _fetch_okx_perp)):
        try:
            res = fn(symbol_raw, now_utc=now_utc)
        except Exception as e:
            res = {"error": str(e)}
        if isinstance(res, dict) and "error" not in res:
            return res
        errors.append(f"{label}: {res.get('error') if isinstance(res, dict) else res}")
    return {"error": "fallback perp falló (" + "; ".join(errors) + ")"}


# ═══════════════════════════════════════════════════════
# OKX — Fuente de futuros cuando Binance geobloquea (HTTP 451)
# ═══════════════════════════════════════════════════════

OKX_BASE = "https://www.okx.com"


def _okx_inst(symbol_raw: str):
    """BTCUSDT -> ('BTC-USDT-SWAP', 'BTC')."""
    base = symbol_raw[:-4] if symbol_raw.endswith("USDT") else symbol_raw
    return f"{base}-USDT-SWAP", base


def _fetch_okx_futures(symbol_raw: str) -> dict:
    """Funding actual + Open Interest + Long/Short ratio desde OKX."""
    inst, ccy = _okx_inst(symbol_raw)
    out: dict = {"_futures_source": "okx"}

    try:
        r = requests.get(f"{OKX_BASE}/api/v5/public/funding-rate",
                         params={"instId": inst}, timeout=10)
        d = (r.json().get("data") or [{}])[0]
        if d.get("fundingRate") not in (None, ""):
            out["funding_rate"] = float(d["fundingRate"])
            out["next_funding_time"] = d.get("nextFundingTime", "")
    except Exception as e:
        logger.warning(f"[{symbol_raw}] OKX funding: {e}")

    try:
        r = requests.get(f"{OKX_BASE}/api/v5/public/open-interest",
                         params={"instType": "SWAP", "instId": inst}, timeout=10)
        d = (r.json().get("data") or [{}])[0]
        if d.get("oiCcy"):
            out["open_interest"] = float(d["oiCcy"])
            out["open_interest_value"] = (
                float(d["oiUsd"]) if d.get("oiUsd") else "N/A")
    except Exception as e:
        logger.warning(f"[{symbol_raw}] OKX OI: {e}")

    try:
        r = requests.get(
            f"{OKX_BASE}/api/v5/rubik/stat/contracts/long-short-account-ratio",
            params={"ccy": ccy, "period": "1H"}, timeout=10)
        data = r.json().get("data") or []   # [[ts, ratio], ...] newest-first
        if data:
            out["long_short_ratio"] = float(data[0][1])
            out["long_short_trend_5h"] = [{"ratio": float(x[1])} for x in data[:5]]
    except Exception as e:
        logger.warning(f"[{symbol_raw}] OKX L/S: {e}")

    out.setdefault("funding_rate", "N/A")
    out.setdefault("open_interest", "N/A")
    out.setdefault("long_short_ratio", "N/A")
    return out


def _okx_funding_history(inst: str, pages: int = 3) -> list:
    """Histórico de funding (paginado, ~100 por página), newest-first."""
    url = f"{OKX_BASE}/api/v5/public/funding-rate-history"
    collected, after = [], None
    for _ in range(pages):
        params = {"instId": inst, "limit": 100}
        if after:
            params["after"] = after
        r = requests.get(url, params=params, timeout=10)
        data = r.json().get("data") or []
        if not data:
            break
        collected.extend(data)
        after = data[-1]["fundingTime"]
    return collected


def _compute_funding_regime(rates: list, symbol: str) -> dict:
    """Régimen de funding a partir de tasas ascendentes (oldest→newest)."""
    if not rates:
        return {"error": "Sin datos"}

    last_7d = rates[-21:] if len(rates) >= 21 else rates
    avg_7d = sum(last_7d) / len(last_7d)
    max_7d = max(last_7d)
    min_7d = min(last_7d)

    latest = rates[-1]
    sorted_rates = sorted(rates)
    rank = sum(1 for r in sorted_rates if r <= latest)
    percentile = round((rank / len(sorted_rates)) * 100, 1)

    consec = 0
    sign = 1 if last_7d[-1] > 0 else -1
    for r in reversed(last_7d):
        if (r > 0 and sign > 0) or (r < 0 and sign < 0):
            consec += 1
        else:
            break

    if percentile > 90:
        regimen = "EXTREMO POSITIVO — riesgo long squeeze"
    elif percentile < 10:
        regimen = "EXTREMO NEGATIVO — riesgo short squeeze"
    elif percentile > 75:
        regimen = "Elevado positivo — posicionamiento alcista"
    elif percentile < 25:
        regimen = "Elevado negativo — posicionamiento bajista"
    else:
        regimen = "Neutral"

    return {
        "symbol": symbol,
        "funding_actual": latest,
        "funding_actual_pct": round(latest * 100, 4),
        "promedio_7d_pct": round(avg_7d * 100, 4),
        "max_7d_pct": round(max_7d * 100, 4),
        "min_7d_pct": round(min_7d * 100, 4),
        "percentil_90d": percentile,
        "dias_consecutivos_mismo_signo": consec // 3,  # 3 events = 1 día
        "regimen": regimen,
    }


def _fetch_funding_regime_okx(symbol_raw: str) -> dict:
    inst, _ = _okx_inst(symbol_raw)
    try:
        hist = _okx_funding_history(inst, pages=3)             # newest-first
        rates = [float(e["fundingRate"]) for e in reversed(hist)]  # ascending
        regime = _compute_funding_regime(rates, symbol_raw)
        if "error" not in regime:
            regime["_source"] = "okx"
        return regime
    except Exception as e:
        return {"error": f"OKX funding regime: {e}"}


def _liquidation_from_ohlcv(rows: list, symbol: str, hours: int) -> dict:
    """rows: [[ts_ms, open, high, low, close, volume], ...] (cualquier orden)."""
    wicks = []
    for c in rows:
        open_p, high, low, close, volume = (
            float(c[1]), float(c[2]), float(c[3]), float(c[4]), float(c[5]))
        upper_wick = high - max(open_p, close)
        lower_wick = min(open_p, close) - low
        total_range = high - low
        if total_range == 0:
            continue
        wicks.append({
            "timestamp": datetime.fromtimestamp(int(c[0]) / 1000, tz=timezone.utc)
                                   .strftime("%Y-%m-%d %H:%M UTC"),
            "high": high, "low": low, "close": close,
            "upper_wick_score": (upper_wick / total_range) * volume,
            "lower_wick_score": (lower_wick / total_range) * volume,
            "upper_wick_pct": round((upper_wick / total_range) * 100, 1),
            "lower_wick_pct": round((lower_wick / total_range) * 100, 1),
            "volume": volume,
        })
    top_upper = sorted(wicks, key=lambda x: x["upper_wick_score"], reverse=True)[:3]
    top_lower = sorted(wicks, key=lambda x: x["lower_wick_score"], reverse=True)[:3]
    return {
        "symbol": symbol,
        "lookback_hours": hours,
        "proxy_metodo": "wicks 1h ponderados por volumen",
        "top_short_squeeze_zones": [
            {"precio": round(z["high"], 2), "wick_pct": z["upper_wick_pct"],
             "timestamp": z["timestamp"]}
            for z in top_upper if z["upper_wick_pct"] > 30
        ],
        "top_long_liquidation_zones": [
            {"precio": round(z["low"], 2), "wick_pct": z["lower_wick_pct"],
             "timestamp": z["timestamp"]}
            for z in top_lower if z["lower_wick_pct"] > 30
        ],
    }


def _fetch_liquidation_okx(symbol_raw: str, hours: int) -> dict:
    inst, _ = _okx_inst(symbol_raw)
    try:
        r = requests.get(f"{OKX_BASE}/api/v5/market/candles",
                         params={"instId": inst, "bar": "1H",
                                 "limit": min(hours + 1, 300)}, timeout=10)
        data = r.json().get("data") or []   # [ts,o,h,l,c,vol,...] newest-first
        if not data:
            return {"error": "OKX sin velas"}
        rows = [[x[0], x[1], x[2], x[3], x[4], x[5]] for x in data]
        return _liquidation_from_ohlcv(rows, symbol_raw, hours)
    except Exception as e:
        return {"error": f"OKX liquidation: {e}"}


def fetch_all_crypto_data(symbols_map: dict) -> dict:
    """Llama fetch_crypto_data para cada símbolo en paralelo."""
    out = {}
    with ThreadPoolExecutor(max_workers=min(len(symbols_map), 4)) as pool:
        futures = {
            pool.submit(fetch_crypto_data, pair, raw): raw
            for pair, raw in symbols_map.items()
        }
        for fut in as_completed(futures):
            raw = futures[fut]
            try:
                out[raw] = fut.result()
            except Exception as e:
                out[raw] = {"error": str(e)}
    return out


@cached("fear_greed")
def fetch_fear_greed_index() -> dict:
    """Obtiene el Fear & Greed Index de crypto. Cacheado: 4h."""
    try:
        resp = requests.get(
            "https://api.alternative.me/fng/?limit=1", timeout=10)
        data = resp.json()
        if data.get("data"):
            entry = data["data"][0]
            return {
                "value": int(entry["value"]),
                "classification": entry["value_classification"],
                "timestamp": entry["timestamp"],
            }
    except Exception as e:
        logger.warning(f"No se pudo obtener Fear & Greed: {e}")
    return {"value": "N/A", "classification": "N/A"}


@cached("yfinance_daily")
def fetch_correlation_data() -> dict:
    """
    Correlaciones Pearson sobre retornos diarios alineados por fecha.

    - Ventana: últimos 90 días calendario con fechas comunes entre activos.
    - `n_eff`: número de retornos diarios alineados usados en la matriz.
    - Sin `NaN -> 0`: pares sin varianza/datos devuelven `None`.
    """
    symbols = {
        "BTC": "BTC-USD",
        "GOLD": "GC=F",
        "SILVER": "SI=F",
        "SPX": "^GSPC",
        "NDX": "^NDX",
        "OIL": "CL=F",
    }
    end = datetime.now(timezone.utc).date()
    cutoff = end - timedelta(days=CORR_LOOKBACK_DAYS)
    results = {}
    series_map = {}
    for name, ticker in symbols.items():
        try:
            data = yf.Ticker(ticker).history(period="6mo", interval="1d")
            if data.empty:
                results[name] = {"error": "sin datos"}
                continue
            closes = data["Close"].dropna()
            if closes.empty:
                results[name] = {"error": "sin cierres"}
                continue
            # Índice por fecha (sin hora/zona) para alinear entre mercados.
            date_index = []
            values = []
            for idx, val in closes.items():
                try:
                    d = idx.date() if hasattr(idx, "date") else pd.Timestamp(idx).date()
                except Exception:
                    continue
                if d >= cutoff:
                    date_index.append(d)
                    values.append(float(val))
            if not values:
                results[name] = {"error": "sin datos en ventana 90d"}
                continue
            s = pd.Series(values, index=pd.Index(date_index, name="date"),
                          dtype=float)
            s = s[~s.index.duplicated(keep="last")].sort_index()
            series_map[name] = s
        except Exception as e:
            logger.warning(f"Error en correlación de {name}: {e}")
            results[name] = {"error": str(e)}

    meta = {
        "window_days": CORR_LOOKBACK_DAYS,
        "method": "pearson_pct_returns_aligned_by_date",
        "n_eff": 0,
        "n_by_asset": {k: int(len(v)) for k, v in series_map.items()},
        "date_start": None,
        "date_end": None,
    }
    if len(series_map) >= 2:
        frame = pd.concat(series_map, axis=1, join="inner").sort_index()
        # Retornos sobre fechas comunes; dropna elimina cualquier fila incompleta.
        returns = frame.pct_change().replace([float("inf"), float("-inf")], pd.NA)
        returns = returns.dropna(how="any")
        n_eff = int(len(returns))
        meta["n_eff"] = n_eff
        if n_eff:
            meta["date_start"] = str(returns.index[0])
            meta["date_end"] = str(returns.index[-1])
        labels = list(series_map.keys())
        matrix = {}
        if n_eff >= CORR_MIN_OBS:
            for lbl in labels:
                row = {}
                for other in labels:
                    if lbl == other:
                        row[other] = 1.0
                        continue
                    try:
                        if (returns[lbl].std() == 0
                                or returns[other].std() == 0):
                            row[other] = None
                            continue
                        c = returns[lbl].corr(returns[other])
                        row[other] = (
                            round(float(c), 3)
                            if c is not None and math.isfinite(float(c))
                            else None
                        )
                    except Exception:
                        row[other] = None
                matrix[lbl] = row
        else:
            for lbl in labels:
                matrix[lbl] = {other: None for other in labels}
            meta["error"] = (
                f"n_eff insuficiente ({n_eff} < {CORR_MIN_OBS})")
        results["_corr_matrix"] = matrix
        results["_corr_meta"] = meta
        # Series compactas alineadas para el prompt (últimas 15 observaciones).
        tail_returns = returns.tail(15)
        for lbl in labels:
            closes_tail = frame[lbl].reindex(
                [d for d in frame.index if d <= (tail_returns.index[-1]
                                                if len(tail_returns) else frame.index[-1])]
            ).tail(16)
            results[lbl] = {
                "closes_30d": [round(float(x), 2) for x in closes_tail.tolist()
                               if pd.notna(x)],
                "retornos_pct": [round(float(x) * 100.0, 4)
                                 for x in tail_returns[lbl].tolist()],
                "n_eff": n_eff,
                "date_start": meta["date_start"],
                "date_end": meta["date_end"],
            }
    else:
        results["_corr_matrix"] = {"error": "insuficientes series para matriz"}
        results["_corr_meta"] = meta
    return results


# ═══════════════════════════════════════════════════════
# COINMARKETCAP
# ═══════════════════════════════════════════════════════

def _round_or_none(value, digits: int = 2):
    """Redondea si hay número válido; `None`/ausente queda `None` (nunca 0)."""
    f = _safe_float(value)
    if f is None:
        return None
    return round(f, digits) if digits else round(f)


@cached("cmc_global")
def fetch_cmc_data(api_key: str, slugs: list = None, convert: str = "USD") -> dict:
    """
    Obtiene datos enriquecidos de CoinMarketCap.
    Incluye: market cap, dominancia, supply, volumen global,
    métricas de mercado global y datos por cripto.
    Campos ausentes quedan `None` (nunca se reemplazan por 0).
    """
    if not api_key:
        logger.warning("⚠ CMC_API_KEY no configurada — saltando CoinMarketCap")
        return {"error": "API key no configurada"}

    headers = {
        "Accepts": "application/json",
        "X-CMC_PRO_API_KEY": api_key,
    }
    base_url = "https://pro-api.coinmarketcap.com"
    results = {}

    # ── 1) Métricas globales del mercado crypto ──
    try:
        resp = requests.get(
            f"{base_url}/v1/global-metrics/quotes/latest",
            headers=headers,
            params={"convert": convert},
            timeout=15,
        )
        if resp.status_code == 200:
            gdata = resp.json().get("data", {}) or {}
            quote = (gdata.get("quote") or {}).get(convert, {}) or {}
            results["global_metrics"] = {
                "total_market_cap": _round_or_none(quote.get("total_market_cap"), 0),
                "total_volume_24h": _round_or_none(quote.get("total_volume_24h"), 0),
                "total_volume_24h_change": _round_or_none(
                    quote.get("total_volume_24h_yesterday_percentage_change"), 2),
                "btc_dominance": _round_or_none(gdata.get("btc_dominance"), 2),
                "eth_dominance": _round_or_none(gdata.get("eth_dominance"), 2),
                "active_cryptos": _round_or_none(gdata.get("active_cryptocurrencies"), 0),
                "defi_volume_24h": _round_or_none(gdata.get("defi_volume_24h"), 0),
                "defi_market_cap": _round_or_none(gdata.get("defi_market_cap"), 0),
                "stablecoin_volume_24h": _round_or_none(
                    gdata.get("stablecoin_volume_24h"), 0),
                "derivatives_volume_24h": _round_or_none(
                    gdata.get("derivatives_volume_24h"), 0),
            }
            logger.info("  ✓ CMC métricas globales obtenidas")
        else:
            logger.warning(f"  CMC global-metrics error: {resp.status_code}")
            results["global_metrics"] = {"error": f"HTTP {resp.status_code}"}
    except Exception as e:
        logger.warning(f"  CMC global-metrics excepción: {e}")
        results["global_metrics"] = {"error": str(e)}

    # ── 2) Datos por criptomoneda (quotes) ──
    if slugs is None:
        slugs = ["bitcoin", "ethereum"]

    try:
        resp = requests.get(
            f"{base_url}/v1/cryptocurrency/quotes/latest",
            headers=headers,
            params={"slug": ",".join(slugs), "convert": convert},
            timeout=15,
        )
        if resp.status_code == 200:
            coins = resp.json().get("data", {}) or {}
            results["coins"] = {}
            for coin_id, coin in coins.items():
                coin = coin or {}
                q = (coin.get("quote") or {}).get(convert, {}) or {}
                symbol = coin.get("symbol", "?")
                results["coins"][symbol] = {
                    "nombre": coin.get("name"),
                    "precio": _round_or_none(q.get("price"), 2),
                    "market_cap": _round_or_none(q.get("market_cap"), 0),
                    "market_cap_dominance": _round_or_none(
                        q.get("market_cap_dominance"), 2),
                    "volumen_24h": _round_or_none(q.get("volume_24h"), 0),
                    "volume_change_24h": _round_or_none(
                        q.get("volume_change_24h"), 2),
                    "cambio_1h_pct": _round_or_none(q.get("percent_change_1h"), 2),
                    "cambio_24h_pct": _round_or_none(q.get("percent_change_24h"), 2),
                    "cambio_7d_pct": _round_or_none(q.get("percent_change_7d"), 2),
                    "cambio_30d_pct": _round_or_none(q.get("percent_change_30d"), 2),
                    "circulating_supply": coin.get("circulating_supply"),
                    "total_supply": coin.get("total_supply"),
                    "max_supply": coin.get("max_supply"),
                    "cmc_rank": coin.get("cmc_rank"),
                    "fully_diluted_market_cap": _round_or_none(
                        q.get("fully_diluted_market_cap"), 0),
                }
            logger.info(
                f"  ✓ CMC datos de {len(results['coins'])} criptos obtenidos")
        else:
            logger.warning(f"  CMC quotes error: {resp.status_code}")
            results["coins"] = {"error": f"HTTP {resp.status_code}"}
    except Exception as e:
        logger.warning(f"  CMC quotes excepción: {e}")
        results["coins"] = {"error": str(e)}

    return results


# ═══════════════════════════════════════════════════════
# NUEVOS FETCHERS — Edge informacional (Fase 1)
# ═══════════════════════════════════════════════════════

@cached("liquidations")
def fetch_liquidation_zones(symbol: str = "BTCUSDT", hours: int = 24) -> dict:
    """
    Proxy de zonas de liquidación: detecta wicks anómalos en velas 1h
    de las últimas 24h. Una mecha grande comparada con el cuerpo es
    señal típica de cascadas de liquidación (sweep de stops).

    Nota: Binance no expone liquidaciones agregadas en REST público
    (sólo WS @forceOrder o /allForceOrders firmado). Este proxy es
    una aproximación honesta basada en estructura de vela.
    Binance fapi -> si geobloquea (451), fallback a velas de OKX.
    """
    try:
        url = "https://fapi.binance.com/fapi/v1/klines"
        params = {"symbol": symbol, "interval": "1h", "limit": hours + 1}
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code == 200:
            rows = [[c[0], c[1], c[2], c[3], c[4], c[5]] for c in resp.json()]
            return _liquidation_from_ohlcv(rows, symbol, hours)
        logger.warning(
            f"  Liquidation Binance HTTP {resp.status_code}; usando OKX")
    except Exception as e:
        logger.warning(f"  Liquidation Binance excepción ({e}); usando OKX")
    return _fetch_liquidation_okx(symbol, hours)


@cached("funding_history")
def fetch_funding_regime(symbol: str = "BTCUSDT") -> dict:
    """
    Régimen de funding rate: histórico 7d y 90d para detectar
    posicionamiento extremo (riesgo de squeeze).
    Binance fapi -> si geobloquea (451), fallback a OKX.
    """
    try:
        url = "https://fapi.binance.com/fapi/v1/fundingRate"
        # 90 días = ~270 funding events (cada 8h)
        resp = requests.get(
            url, params={"symbol": symbol, "limit": 270}, timeout=10)
        if resp.status_code == 200:
            rates = [float(e["fundingRate"]) for e in resp.json()]
            regime = _compute_funding_regime(rates, symbol)
            if "error" not in regime:
                return regime
        else:
            logger.warning(
                f"  Funding Binance HTTP {resp.status_code}; usando OKX")
    except Exception as e:
        logger.warning(f"  Funding Binance excepción ({e}); usando OKX")
    return _fetch_funding_regime_okx(symbol)


@cached("macro_calendar")
def fetch_macro_calendar(api_key: str = "", country: str = "US") -> dict:
    """
    Calendario macro de eventos high-impact del día.
    Provider primario: financialmodelingprep.com (requiere FMP_API_KEY).
    Si no hay key, retorna placeholder y delega al web grounding del LLM.
    """
    if not api_key:
        return {
            "info": "FMP_API_KEY no configurada. "
                    "El LLM usará web grounding (Gemini) para calendar.",
            "events_today_high_impact": [],
        }

    try:
        now_ny = datetime.now(ZoneInfo("America/New_York"))
        today = now_ny.strftime("%Y-%m-%d")
        url = "https://financialmodelingprep.com/api/v3/economic_calendar"
        resp = requests.get(
            url,
            params={"from": today, "to": today, "apikey": api_key},
            timeout=10,
        )
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}"}

        events = resp.json() or []
        high_impact = []
        for ev in events:
            impact = (ev.get("impact") or "").lower()
            ev_country = (ev.get("country") or "").upper()
            if impact in {"high"} and (country == "" or ev_country == country):
                high_impact.append({
                    "hora": ev.get("date"),
                    "evento": ev.get("event"),
                    "pais": ev_country,
                    "previo": ev.get("previous"),
                    "estimado": ev.get("estimate"),
                })

        return {
            "fecha": today,
            "timezone": "America/New_York",
            "events_today_high_impact": high_impact[:10],
            "total_high_impact": len(high_impact),
        }
    except Exception as e:
        logger.warning(f"  Macro calendar excepción: {e}")
        return {"error": str(e)}


# ═══════════════════════════════════════════════════════
# COLECTOR PRINCIPAL (paralelo)
# ═══════════════════════════════════════════════════════

def _compute_all_indicators_and_bias(consolidated: dict) -> dict:
    """
    Post-procesado tras los fetches: calcula indicadores técnicos
    multi-TF (solo velas cerradas) y bias scores para crypto y tradicionales.
    """
    try:
        from modules.indicators import compute_indicators
        from modules.bias_engine import compute_bias
    except Exception as e:
        logger.warning(f"No se pudieron importar indicadores/bias: {e}")
        return consolidated

    fng = consolidated.get("fear_greed_index", {})
    funding_regime = consolidated.get("funding_regime", {})
    timeframes = ("1w", "1d", "4h", "1h", "15m")
    try:
        from modules.data_quality import detect_crypto_gaps
    except Exception:
        detect_crypto_gaps = None
    qc_gaps: dict[str, list] = {}
    try:
        from modules.smc_structure import (
            SMC_TIMEFRAMES,
            compute_smc_structure,
        )
    except Exception as e:
        logger.warning(f"No se pudo importar smc_structure: {e}")
        SMC_TIMEFRAMES = ()
        compute_smc_structure = None
    shadow_structure = None

    # ── CRYPTO ──
    indicators_crypto = {}
    bias_crypto = {}
    for symbol_raw, sym_data in consolidated.get("crypto_derivatives", {}).items():
        if not isinstance(sym_data, dict) or "error" in sym_data:
            continue
        ind_1d = None
        for tf in timeframes:
            ohlcv = sym_data.get(f"_ohlcv_{tf}_full")
            if ohlcv:
                if detect_crypto_gaps is not None:
                    gaps = detect_crypto_gaps(ohlcv, tf)
                    if gaps:
                        qc_gaps.setdefault(symbol_raw, []).extend(gaps)
                ind = compute_indicators(
                    ohlcv, label=f"{symbol_raw}_{tf}",
                    timeframe=tf, market="crypto")
                indicators_crypto[f"{symbol_raw}_{tf}"] = ind
                if tf == "1d":
                    ind_1d = ind
        if ind_1d is not None:
            ls_ratio = sym_data.get("long_short_ratio")
            bias = compute_bias(
                ind_1d,
                funding_regime=funding_regime if symbol_raw == "BTCUSDT" else None,
                ls_ratio=ls_ratio,
                fng=fng,
                is_crypto=True,
            )
            bias_crypto[symbol_raw] = bias

        if symbol_raw == "BTCUSDT" and compute_smc_structure is not None:
            try:
                ohlcv_by_tf = {
                    tf: sym_data.get(f"_ohlcv_{tf}_full")
                    for tf in SMC_TIMEFRAMES
                }
                shadow_structure = compute_smc_structure(
                    ohlcv_by_tf, symbol=symbol_raw)
            except Exception as e:
                logger.warning(f"[shadow_structure] {symbol_raw}: {e}")

        # Limpiar OHLCV crudo del output final (muy verbose)
        for tf in timeframes:
            sym_data.pop(f"_ohlcv_{tf}_full", None)

    # ── TRADICIONALES (yfinance) ──
    # Reutiliza las series que ya bajó fetch_yfinance_data.
    indicators_trad = {}
    bias_trad = {}
    trad_markets = consolidated.get("traditional_markets", {})
    try:
        import yfinance as yf
        from config import YFINANCE_SYMBOLS
        for name, ticker in YFINANCE_SYMBOLS.items():
            sym = trad_markets.get(name)
            sym = sym if isinstance(sym, dict) else {}
            hist_daily = sym.pop("_hist_daily_full", None)
            hist_weekly = sym.pop("_hist_weekly_full", None)
            hist_1h = sym.pop("_hist_1h_full", None)
            hist_15m = sym.pop("_hist_15m_full", None)

            def _valid_df(d):
                return (hasattr(d, "empty") and hasattr(d, "columns")
                        and not d.empty)

            if not _valid_df(hist_daily):
                hist_daily = None
                try:
                    hist_daily = yf.Ticker(ticker).history(
                        period="5y", interval="1d")
                except Exception:
                    hist_daily = None
            if not _valid_df(hist_daily) or len(hist_daily) < 30:
                continue
            try:
                frames = (
                    ("1d", hist_daily),
                    ("1w", hist_weekly),
                    ("1h", hist_1h),
                    ("15m", hist_15m),
                )
                ind_1d = None
                for tf, df_tf in frames:
                    if not _valid_df(df_tf) or len(df_tf) < 30:
                        continue
                    key = name if tf == "1d" else f"{name}__{tf}"
                    label = name if tf == "1d" else f"{name}_{tf}"
                    ind = compute_indicators(
                        df_tf, label=label, timeframe=tf,
                        market="traditional")
                    indicators_trad[key] = ind
                    if tf == "1d":
                        ind_1d = ind
                if ind_1d is not None:
                    bias = compute_bias(
                        ind_1d, funding_regime=None, ls_ratio=None,
                        # Fear & Greed es de crypto: no aplica a tradicionales.
                        fng=None, is_crypto=False,
                    )
                    bias_trad[name] = bias
            except Exception as e:
                logger.warning(f"Indicadores {name}: {e}")
    except Exception as e:
        logger.warning(f"Bloque tradicionales: {e}")

    consolidated["indicators"] = {
        "crypto": indicators_crypto,
        "traditional": indicators_trad,
    }
    consolidated["bias_scores"] = {
        "crypto": bias_crypto,
        "traditional": bias_trad,
    }
    if shadow_structure is not None:
        consolidated["shadow_structure"] = shadow_structure
    consolidated["_qc_gaps"] = qc_gaps
    try:
        from modules.data_quality import assess_data_quality
        consolidated["data_quality"] = assess_data_quality(consolidated)
    except Exception as e:
        logger.warning(f"QC determinista falló: {e}")
    finally:
        consolidated.pop("_qc_gaps", None)
    return consolidated


def collect_all_data() -> dict:
    """
    Recolecta TODOS los datos en paralelo usando ThreadPoolExecutor.
    Tras la recolección, computa indicadores técnicos y bias scores.
    """
    logger.info("═══ Iniciando recolección de datos (paralelo) ═══")

    from config import (
        YFINANCE_SYMBOLS, CMC_API_KEY, CMC_SLUGS, CMC_CONVERT, CRYPTO_SYMBOLS
    )
    try:
        from config import FMP_API_KEY  # opcional
    except ImportError:
        FMP_API_KEY = ""
    try:
        from config import CRYPTOPANIC_API_KEY, FINNHUB_API_KEY  # opcional, Fase 3
    except ImportError:
        CRYPTOPANIC_API_KEY = ""
        FINNHUB_API_KEY = ""

    # Fase 3: options flow, news, COT
    from modules.options_flow import fetch_btc_options_flow
    from modules.news_sentiment import fetch_news_aggregate
    from modules.cot_report import fetch_cot_report
    # v1.4: FRED macro
    from modules.fred import fetch_fred_macro
    try:
        from config import FRED_API_KEY
    except ImportError:
        FRED_API_KEY = ""

    start_ts = datetime.now(timezone.utc)

    tasks = {
        "traditional_markets": (fetch_yfinance_data, (YFINANCE_SYMBOLS,), {}),
        "crypto_derivatives":  (fetch_all_crypto_data, (CRYPTO_SYMBOLS,), {}),
        "fear_greed_index":    (fetch_fear_greed_index, (), {}),
        "coinmarketcap":       (fetch_cmc_data,
                                (CMC_API_KEY, CMC_SLUGS, CMC_CONVERT), {}),
        "correlation_data":    (fetch_correlation_data, (), {}),
        "liquidation_zones":   (fetch_liquidation_zones, ("BTCUSDT", 24), {}),
        "funding_regime":      (fetch_funding_regime, ("BTCUSDT",), {}),
        "macro_calendar":      (fetch_macro_calendar, (FMP_API_KEY, "US"), {}),
        "options_flow":        (fetch_btc_options_flow, (), {}),
        "news":                (fetch_news_aggregate,
                                (CRYPTOPANIC_API_KEY, FINNHUB_API_KEY), {}),
        "cot_report":          (fetch_cot_report, (), {}),
        "fred_macro":          (fetch_fred_macro, (FRED_API_KEY,), {}),
    }

    results = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        future_to_key = {
            pool.submit(fn, *args, **kwargs): key
            for key, (fn, args, kwargs) in tasks.items()
        }
        for fut in as_completed(future_to_key):
            key = future_to_key[fut]
            try:
                results[key] = fut.result()
                logger.info(f"  ✓ {key}")
            except Exception as e:
                logger.error(f"  ✗ {key}: {e}")
                results[key] = {"error": str(e)}

    elapsed = (datetime.now(timezone.utc) - start_ts).total_seconds()
    logger.info(f"═══ Recolección completada en {elapsed:.1f}s ═══")

    timestamp = start_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    consolidated = {
        "timestamp": timestamp,
        "timezone": "UTC",
        "traditional_markets": results.get("traditional_markets", {}),
        "crypto_derivatives": results.get("crypto_derivatives", {}),
        "coinmarketcap": results.get("coinmarketcap", {}),
        "fear_greed_index": results.get("fear_greed_index", {}),
        "correlation_data": results.get("correlation_data", {}),
        "liquidation_zones": results.get("liquidation_zones", {}),
        "funding_regime": results.get("funding_regime", {}),
        "macro_calendar": results.get("macro_calendar", {}),
        "options_flow": results.get("options_flow", {}),
        "news": results.get("news", {}),
        "cot_report": results.get("cot_report", {}),
        "fred_macro": results.get("fred_macro", {}),
    }

    # ── Indicadores + Bias Scores (post-procesado) ──
    logger.info("→ Computando indicadores técnicos y bias scores...")
    t0 = datetime.now(timezone.utc)
    consolidated = _compute_all_indicators_and_bias(consolidated)
    logger.info(f"  ✓ Indicadores/bias listos ({(datetime.now(timezone.utc)-t0).total_seconds():.1f}s)")

    # ── Macro overlays: VIX term + sector rotation ──
    consolidated = _compute_macro_overlays(consolidated)

    return consolidated


def _compute_macro_overlays(consolidated: dict) -> dict:
    """
    Tras la recolección, calcula:
      - vix_term: estructura de plazos del VIX (contango/backwardation)
      - sector_rotation: ranking de sector ETFs (risk-on/off regime)
    Ambos usan data ya recolectada por yfinance.
    """
    try:
        from modules.vix_term import compute_vix_term_structure
        from modules.sectors import compute_sector_rotation
    except Exception as e:
        logger.warning(f"Macro overlays: import error: {e}")
        return consolidated

    trad = consolidated.get("traditional_markets", {})
    try:
        consolidated["vix_term"] = compute_vix_term_structure(trad)
    except Exception as e:
        logger.warning(f"VIX term structure: {e}")
        consolidated["vix_term"] = {"error": str(e)}

    try:
        consolidated["sector_rotation"] = compute_sector_rotation(trad)
    except Exception as e:
        logger.warning(f"Sector rotation: {e}")
        consolidated["sector_rotation"] = {"error": str(e)}

    return consolidated
