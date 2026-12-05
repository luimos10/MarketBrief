"""
╔══════════════════════════════════════════════════════╗
║           MARKET BRIEF — CONFIGURACIÓN               ║
╚══════════════════════════════════════════════════════╝
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ═══════════════════════════════════════════════════════
# API KEYS
# ═══════════════════════════════════════════════════════
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
CMC_API_KEY = os.getenv("CMC_API_KEY")

# Calendario macro (financialmodelingprep.com — opcional, free tier disponible)
FMP_API_KEY = os.getenv("FMP_API_KEY", "")

# News & sentiment (Fase 3)
CRYPTOPANIC_API_KEY = os.getenv("CRYPTOPANIC_API_KEY", "")
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "")

# ═══════════════════════════════════════════════════════
# VERSIONADO DEL PROMPT (para tracking de alpha)
# ═══════════════════════════════════════════════════════
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v2.0")
# Versión del contrato JSON que consume logbook/dashboard/evaluator.
PROMPT_SCHEMA_VERSION = os.getenv("PROMPT_SCHEMA_VERSION", "2.0")

# FRED (St. Louis Fed) - macro liquidez + yield curve. Free en
# https://fred.stlouisfed.org/docs/api/api_key.html (registro 1 min).
FRED_API_KEY = os.getenv("FRED_API_KEY", "")

# ═══════════════════════════════════════════════════════
# MODELOS DE IA
# ═══════════════════════════════════════════════════════
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
# Fallbacks en orden (separados por coma). Se intentan solo si el modelo
# primario falla tras sus reintentos internos.
GEMINI_FALLBACK_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-3.5-flash,gemini-2.5-flash-lite,gemini-3.1-flash-lite,gemini-3.5-flash-lite,gemini-3.8-flash",
    ).split(",")
    if m.strip()
]
# MAX_TOKENS: techo de output del LLM. El Prompt Maestro v2.0 (14 secciones
# + 5 noticias + análisis multitemporal + anexo JSON) consume más salida
# que v1.5; 49152 deja margen para evitar truncamiento (MAX_TOKENS).
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "49152"))

# Groq (fallback multi-proveedor ultra-rápido en LPUs)
# Modelo de prueba manual; para producción puede usarse Muse Spark Open:
# https://console.groq.com/docs/model/meta-models/muse-spark-open
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# OpenRouter (proveedor externo OpenAI-compatible; modelos gratuitos y de pago)
# https://openrouter.ai/models
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv(
    "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"
)

# ═══════════════════════════════════════════════════════
# ACTIVOS A MONITOREAR (estructura por tiers)
# ═══════════════════════════════════════════════════════
# Tier 1 — Principales: análisis profundo en sección "Top 5" del brief.
CRYPTO_PRINCIPAL = {
    "BTC/USDT": "BTCUSDT",
}
YFINANCE_PRINCIPAL = {
    "S&P 500 (ES)":     "ES=F",
    "Nasdaq 100 (NQ)":  "NQ=F",
    "Gold (XAUUSD)":    "GC=F",
    "Crude Oil (WTI)":  "CL=F",
}

# Tier 2 — Macro context: aparecen en sección "Contexto Macro" del brief.
YFINANCE_MACRO = {
    "DXY":     "DX-Y.NYB",
    "VIX":     "^VIX",
    "VIX9D":   "^VIX9D",
    "VIX3M":   "^VIX3M",
    "VVIX":    "^VVIX",
    # ^IRX es T-Bill 13 semanas, no el Treasury a 2 años. 2YY=F replica el
    # yield del 2Y (CME), que es el que se usa para el spread 2s10s.
    "US02Y":   "2YY=F",
    "US10Y":   "^TNX",
    "US30Y":   "^TYX",
}

# Tier 3 — Watchlist: bias score + bias dashboard, sin análisis profundo.
CRYPTO_WATCHLIST = {
    "ETH/USDT": "ETHUSDT",
    "SOL/USDT": "SOLUSDT",
}
YFINANCE_WATCHLIST = {
    "Silver (XAGUSD)":  "SI=F",
}

# Sector ETFs USA — para detección de rotation risk-on/risk-off.
SECTOR_ETFS = {
    "XLK_Tech":         "XLK",
    "XLF_Financials":   "XLF",
    "XLE_Energy":       "XLE",
    "XLY_Cons_Disc":    "XLY",
    "XLU_Utilities":    "XLU",
}

# Dicts compuestos (lo que data_fetcher consume — preserva compatibilidad)
CRYPTO_SYMBOLS = {**CRYPTO_PRINCIPAL, **CRYPTO_WATCHLIST}
YFINANCE_SYMBOLS = {
    **YFINANCE_PRINCIPAL,
    **YFINANCE_MACRO,
    **YFINANCE_WATCHLIST,
    **SECTOR_ETFS,
}

# Slugs de CoinMarketCap para datos adicionales
CMC_SLUGS = ["bitcoin", "ethereum", "solana"]
CMC_CONVERT = "USD"

# ═══════════════════════════════════════════════════════
# DELIVERY
# ═══════════════════════════════════════════════════════
# "telegram", "html", "both"
DELIVERY_METHOD = os.getenv("DELIVERY_METHOD", "html")

# ═══════════════════════════════════════════════════════
# RUTAS
# ═══════════════════════════════════════════════════════
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
PROMPT_FILE = os.path.join(BASE_DIR, "Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md")
# Prompt v1.5 conservado para rollback y para el A/B opcional.
PROMPT_FILE_V1 = os.path.join(BASE_DIR, "Prompt Maestro — Institutional Pre-Market Trading Intelligence Engine.md")

# ═══════════════════════════════════════════════════════
# TIMEZONE
# ═══════════════════════════════════════════════════════
TIMEZONE = "America/Santiago"
