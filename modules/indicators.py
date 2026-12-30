"""
╔══════════════════════════════════════════════════════╗
║       INDICADORES TÉCNICOS (numpy/pandas puro)        ║
║  Evita pandas-ta para compatibilidad con numpy 2.x   ║
╚══════════════════════════════════════════════════════╝

Todas las funciones reciben pd.Series / pd.DataFrame y devuelven
pd.Series. Funciones de conveniencia al final devuelven dicts con
el último valor calculado (lo que el LLM consumirá).
"""

from __future__ import annotations

import logging
import numpy as np
import pandas as pd

logger = logging.getLogger("MarketBrief")

INDICATORS_VERSION = "2.0"


# ═══════════════════════════════════════════════════════
# INDICADORES BASE
# ═══════════════════════════════════════════════════════

def ema(series: pd.Series, period: int) -> pd.Series:
    """Exponential Moving Average."""
    return series.ewm(span=period, adjust=False).mean()


def sma(series: pd.Series, period: int) -> pd.Series:
    """Simple Moving Average."""
    return series.rolling(window=period, min_periods=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder).

    Casos límite sin pérdidas (o sin ganancias) en la ventana Wilder:
      - avg_loss == 0 y avg_gain > 0 -> RSI 100 (racha puramente alcista).
      - avg_gain == 0 y avg_loss > 0 -> RSI 0 (racha puramente bajista).
      - ambos 0 -> RSI 50 (sin variación).
    """
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    # Wilder smoothing = EMA con alpha = 1/period
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss
    out = 100 - (100 / (1 + rs))
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(~((avg_gain == 0) & (avg_loss == 0)), 50.0)
    out = out.where(~((avg_gain == 0) & (avg_loss != 0)), 0.0)
    return out


def macd(series: pd.Series, fast: int = 12, slow: int = 26,
         signal: int = 9) -> dict[str, pd.Series]:
    """MACD: line, signal, histogram."""
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return {"macd": macd_line, "signal": signal_line, "hist": hist}


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range. df debe tener columns 'high', 'low', 'close'."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def bbands_percent(series: pd.Series, period: int = 20,
                   num_std: float = 2.0) -> pd.Series:
    """Bollinger %B: posición del precio dentro de las bandas (0=lower, 1=upper)."""
    mid = sma(series, period)
    std = series.rolling(window=period, min_periods=period).std()
    upper = mid + num_std * std
    lower = mid - num_std * std
    return (series - lower) / (upper - lower)


def adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average Directional Index — fuerza de tendencia (no dirección)."""
    high, low, close = df["high"], df["low"], df["close"]
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = ((up_move > down_move) & (up_move > 0)) * up_move
    minus_dm = ((down_move > up_move) & (down_move > 0)) * down_move

    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    atr_ = tr.ewm(alpha=1 / period, adjust=False).mean()

    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr_
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr_
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / period, adjust=False).mean()


def vwap_session(df: pd.DataFrame) -> float:
    """VWAP intradía simple (toda la sesión)."""
    if df.empty:
        return float("nan")
    pv = (df["close"] * df["volume"]).sum()
    v = df["volume"].sum()
    return pv / v if v > 0 else float(df["close"].iloc[-1])


# ═══════════════════════════════════════════════════════
# WRAPPER: compute_indicators_from_ohlcv
# ═══════════════════════════════════════════════════════

def _ohlcv_to_df(ohlcv) -> pd.DataFrame:
    """Convierte lista ccxt OHLCV [[ts,o,h,l,c,v], ...] o lista de dicts
    o pd.DataFrame yfinance a DataFrame estándar."""
    if isinstance(ohlcv, pd.DataFrame):
        cols_lower = {c.lower(): c for c in ohlcv.columns}
        df = pd.DataFrame({
            "open":   ohlcv[cols_lower.get("open", "Open")].astype(float),
            "high":   ohlcv[cols_lower.get("high", "High")].astype(float),
            "low":    ohlcv[cols_lower.get("low", "Low")].astype(float),
            "close":  ohlcv[cols_lower.get("close", "Close")].astype(float),
            "volume": ohlcv[cols_lower.get("volume", "Volume")].astype(float),
        })
        return df.reset_index(drop=True)

    if not ohlcv:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    first = ohlcv[0]
    if isinstance(first, dict):
        df = pd.DataFrame(ohlcv)
        df = df.rename(columns={c: c.lower() for c in df.columns})
    else:
        # ccxt format: [ts, o, h, l, c, v]
        df = pd.DataFrame(ohlcv, columns=["ts", "open", "high", "low",
                                          "close", "volume"])
    return df[["open", "high", "low", "close", "volume"]].astype(float).reset_index(drop=True)


# ═══════════════════════════════════════════════════════
# MÉTRICAS AUXILIARES POR TEMPORALIDAD
# ═══════════════════════════════════════════════════════

# Velas por día para cada temporalidad soportada.
BARS_PER_DAY = {
    "1w": 1 / 7,
    "1d": 1.0,
    "4h": 6.0,
    "1h": 24.0,
    "15m": 96.0,
}

# Días de trading por año para anualizar volatilidad.
TRADING_DAYS_PER_YEAR = {
    "crypto": 365.0,
    "traditional": 252.0,
}


def _window_bars_30d(timeframe: str) -> int:
    bpd = BARS_PER_DAY.get(str(timeframe).lower(), 1.0)
    return max(2, int(round(30.0 * bpd)))


def _periods_per_year(timeframe: str, market: str) -> float:
    tf = str(timeframe).lower()
    mkt = str(market).lower()
    days = TRADING_DAYS_PER_YEAR.get(mkt, 252.0)
    bpd = BARS_PER_DAY.get(tf, 1.0)
    if tf == "1w":
        return days / 7.0
    return days * bpd


def compute_indicators(ohlcv, *, label: str = "",
                       timeframe: str = "1d",
                       market: str = "traditional") -> dict:
    """Computa los indicadores clave sobre una serie OHLCV y devuelve
    un dict con valores escalares listos para inyectar en el prompt.

    `timeframe` y `market` se usan para las métricas auxiliares:
    ventanas de 30 días reales y anualización de volatilidad correcta.
    """
    df = _ohlcv_to_df(ohlcv)
    if len(df) < 30:
        return {"error": f"datos insuficientes ({len(df)} velas)"}

    close = df["close"]
    last = close.iloc[-1]
    out = {
        "label": label,
        "timeframe": str(timeframe).lower(),
        "market": str(market).lower(),
        "last_close": round(float(last), 4),
    }

    window_bars = _window_bars_30d(timeframe)
    has_30d_window = len(close) >= window_bars + 1

    # Volatilidad realizada (30 días reales, anualizada según TF/mercado)
    try:
        if has_30d_window:
            closes = close.iloc[-(window_bars + 1):]
            rets = closes.pct_change().dropna()
            if len(rets) >= max(2, window_bars // 2):
                vol_daily = rets.std()
                if np.isfinite(vol_daily):
                    ppy = _periods_per_year(timeframe, market)
                    out["vol_realized_30d_pct"] = round(
                        float(vol_daily) * 100 * (np.sqrt(ppy) if ppy > 0 else 1), 2)
    except Exception:
        pass

    # Drawdown desde máximo en la ventana real de 30 días
    try:
        if has_30d_window:
            window = close.iloc[-window_bars:]
            if len(window) >= 2:
                peak = window.cummax()
                dd = (window - peak) / peak * 100
                out["max_drawdown_30d_pct"] = round(float(dd.min()), 2)
    except Exception:
        pass

    # Z-score del último close respecto a media/std en la ventana de 30 días
    try:
        if has_30d_window:
            window = close.iloc[-window_bars:]
            if len(window) >= 5:
                mu = window.mean()
                sig = window.std()
                if sig > 0:
                    z = (window.iloc[-1] - mu) / sig
                    out["z_score_30d"] = round(float(z), 2)
    except Exception:
        pass

    # EMAs (incluye EMA10, pedida por el Prompt Maestro)
    for p in (10, 20, 55, 200):
        if len(df) >= p:
            v = ema(close, p).iloc[-1]
            v = float(v)
            out[f"ema{p}"] = round(v, 4)
            out[f"price_vs_ema{p}_pct"] = round(((last - v) / v) * 100, 2)
        else:
            out[f"ema{p}"] = None
            out[f"price_vs_ema{p}_pct"] = None

    # Alineación: alcista si EMA20>EMA55>EMA200, bajista si invertido
    e20, e55, e200 = out.get("ema20"), out.get("ema55"), out.get("ema200")
    if e20 is not None and e55 is not None and e200 is not None:
        if e20 > e55 > e200:
            out["ema_alignment"] = "alcista"
        elif e20 < e55 < e200:
            out["ema_alignment"] = "bajista"
        else:
            out["ema_alignment"] = "mixto"
    else:
        out["ema_alignment"] = None

    # RSI
    rsi_val = rsi(close, 14).iloc[-1]
    out["rsi14"] = round(float(rsi_val), 1) if not np.isnan(rsi_val) else None

    # MACD
    m = macd(close)
    macd_v = m["macd"].iloc[-1]
    signal_v = m["signal"].iloc[-1]
    hist_v = m["hist"].iloc[-1]
    out["macd"] = round(float(macd_v), 4) if macd_v is not None and not np.isnan(macd_v) else None
    out["macd_signal"] = round(float(signal_v), 4) if signal_v is not None and not np.isnan(signal_v) else None
    out["macd_hist"] = round(float(hist_v), 4) if hist_v is not None and not np.isnan(hist_v) else None
    if macd_v is not None and signal_v is not None and hist_v is not None and not np.isnan(hist_v):
        prev_hist = m["hist"].iloc[-2] if len(m["hist"]) > 1 else hist_v
        out["macd_state"] = (
            "alcista expandiendo" if macd_v > signal_v and hist_v > 0 and hist_v > prev_hist
            else "alcista contrayendo" if macd_v > signal_v
            else "bajista expandiendo" if hist_v < 0 and hist_v < prev_hist
            else "bajista contrayendo"
        )
    else:
        out["macd_state"] = None

    # ATR (volatilidad)
    atr_val = atr(df, 14).iloc[-1]
    out["atr14"] = round(float(atr_val), 4) if atr_val is not None and not np.isnan(atr_val) else None
    if out["atr14"] is not None:
        out["atr14_pct"] = round((out["atr14"] / float(last)) * 100, 2)
    else:
        out["atr14_pct"] = None

    # Bollinger %B
    bb_val = bbands_percent(close, 20, 2.0).iloc[-1]
    out["bb_percent"] = round(float(bb_val), 2) if bb_val is not None and not np.isnan(bb_val) else None

    # ADX (fuerza de tendencia)
    adx_val = adx(df, 14).iloc[-1]
    out["adx14"] = round(float(adx_val), 1) if adx_val is not None and not np.isnan(adx_val) else None
    if out["adx14"] is not None:
        out["trend_strength"] = (
            "fuerte" if out["adx14"] > 25
            else "débil" if out["adx14"] < 20
            else "moderada"
        )
    else:
        out["trend_strength"] = None

    return out
