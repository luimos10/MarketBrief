# Market Brief Engine

Motor de briefing pre-market institucional para traders.
Recolecta datos multi-asset, calcula indicadores y bias scores deterministas,
genera un informe con LLM (Gemini, con cadena de fallback entre sus modelos) y entrega Markdown + HTML + Telegram.
Además, persiste cada call en un logbook estructurado para medir hit rate
real en el tiempo.

**Corre solo en la nube con GitHub Actions** — de lunes a viernes, 30 minutos
antes de la apertura de Tokio, Londres y Nueva York (3 veces al día), sin
depender de tu PC. El disparo a la hora exacta lo hace un scheduler externo
(cron-job.org) vía la API de GitHub, así que no dependemos del cron de Actions.
Ver [Ejecución automática](#ejecución-automática-en-la-nube-github-actions).

---

## Tabla de contenidos

1. [Qué hace](#qué-hace)
2. [Arquitectura](#arquitectura)
3. [Fuentes de datos y edge informacional](#fuentes-de-datos-y-edge-informacional)
4. [Pipeline completo](#pipeline-completo)
5. [Estructura del proyecto](#estructura-del-proyecto)
6. [Instalación](#instalación)
7. [Variables de entorno](#variables-de-entorno)
8. [Uso](#uso)
9. [Outputs generados](#outputs-generados)
10. [Logbook y evaluación de calls](#logbook-y-evaluación-de-calls)
11. [Caché y rendimiento](#caché-y-rendimiento)
13. [Ejecución automática en la nube (GitHub Actions)](#ejecución-automática-en-la-nube-github-actions)
14. [Troubleshooting](#troubleshooting)
15. [Skills de diseño para OpenCode](#skills-de-diseño-para-opencode)
16. [Roadmap](#roadmap)
17. [Fórmulas y unidades](docs/FORMULAS.md)

---

## Qué hace

Cada corrida (manual o programada) produce un informe institucional con:

**Universo de activos por tiers (v1.4):**
- **Principales** (análisis profundo, 5 fijos): **BTC, SP500, Nasdaq, Gold, Oil**.
- **Macro context** (referencias para sección 4): DXY, VIX, US10Y.
- **Watchlist** (solo Bias Dashboard, sin análisis profundo): ETH, SOL,
  Silver, US02Y.

**Contenido del brief:**
- **Régimen macro** desde FRED (curva yield 10Y-2Y + RRP/TGA liquidity),
  VIX term structure (contango/backwardation) y sector rotation (XLK/XLF/
  XLE/XLY/XLU).
- **Análisis profundo** de los 5 activos principales: régimen técnico,
  niveles exactos, trigger, escenarios probabilísticos (base + alternativo)
  con R:R, catalizador específico y confluencia macro.
- **Indicadores técnicos verificados** (EMA20/55/200, RSI14, MACD, ATR, BB%,
  ADX) más **z-score 30d, máximo drawdown 30d y volatilidad realizada 30d**,
  calculados localmente con pandas/numpy — el LLM ya no inventa niveles.
- **Bias scores numéricos** -100..+100 por activo, con desglose por componente
  (trend, momentum, positioning, sentiment, volatility). Los pesos base se
  **adaptan al régimen por ADX** (tendencia fuerte ≥30 refuerza `trend`;
  rango <15 lo reduce a favor de momentum/volatilidad) y los componentes sin
  dato no diluyen (su peso se redistribuye). El Fear & Greed es de **crypto**:
  solo aplica a crypto. La volatilidad pondera suavemente el z-score/drawdown
  (clamp ±0.3).
- **Matriz de correlación** (Pearson, retornos diarios de los últimos 30
  cierres disponibles por activo, truncados a los 15 últimos; sin alineación
  por fecha entre mercados) inyectada en el contexto del LLM. Fórmula exacta
  y limitaciones en [`docs/FORMULAS.md`](docs/FORMULAS.md).
- **Options flow BTC** (Deribit): PC ratio, max pain, strikes magnéticos cerca
  del spot, detección de pin day risk.
- **COT report semanal** (CFTC): posicionamiento smart money vs speculators
  en SP500, Nasdaq, Gold, Silver, Oil y DXY.
- **Liquidaciones 24h** (proxy via wicks 1h ponderados por volumen).
- **Funding régimen** (percentil 90d, días consecutivos del mismo signo,
  riesgo de squeeze).
- **Calendario macro high-impact** del día (FMP API).
- **News & sentiment** (CryptoPanic + Finnhub, opcional con keys).
- **Plan operativo** con 5-6 setups concretos (entrada / SL / TP1 / TP2 / R:R
  / tamaño / probabilidad).
- **Salida JSON estructurada v2.0** (`report` con analysis_time/timezone,
  `regime`, `aggregate` con score medio, 15 `assets` con setup_score,
  zona de entrada y condition, `scoring` 0-100, `top_news`, `macro`,
  `best_setup` y `no_trade_conditions`) — normalizada y persistida en
  `output/calls.jsonl` para evaluación posterior.
- **Dashboard de rendimiento** embebido en el HTML: hit rate histórico global
  y por activo + calibración (probabilidad declarada vs acierto real).

---

## Arquitectura

```
                  ┌──────────────────────────────────────────────┐
                  │              brief.py (orquestador)          │
                  └──────────────────────┬───────────────────────┘
                                         │
              ┌──────────────────────────┼──────────────────────────┐
              │                          │                          │
   ┌──────────▼────────────┐  ┌──────────▼─────────┐  ┌─────────────▼───────────┐
   │   collect_all_data    │  │  build_full_prompt │  │   deliver_brief         │
   │   (ThreadPool x8)     │  │  + indicadores +   │  │   MD + HTML + Telegram  │
   │                       │  │  bias + JSON       │  │                         │
   └─┬─┬─┬─┬─┬─┬─┬─┬─┬─┬─┬─┘  │  schema           │  └─┬───────────────────────┘
     │ │ │ │ │ │ │ │ │ │ │    └────────┬───────────┘    │
     │ │ │ │ │ │ │ │ │ │ │             │                │
     │ │ │ │ │ │ │ │ │ │ │             ▼                ▼
     │ │ │ │ │ │ │ │ │ │ │      generate_brief    extract_json_block
      │ │ │ │ │ │ │ │ │ │ │      (Gemini)           → output/brief_*.json
     │ │ │ │ │ │ │ │ │ │ │             │            + output/calls.jsonl
     │ │ │ │ │ │ │ │ │ │ │             ▼
     │ │ │ │ │ │ │ │ │ │ │       indicators.py + bias_engine.py
     │ │ │ │ │ │ │ │ │ │ │       (post-process: EMA/RSI/MACD/ADX + score)
     │ │ │ │ │ │ │ │ │ │ │
     │ │ │ │ │ │ │ │ │ │ └─ cot_report.py        ← CFTC Socrata
     │ │ │ │ │ │ │ │ │ └─── news_sentiment.py    ← CryptoPanic + Finnhub
     │ │ │ │ │ │ │ │ └───── options_flow.py      ← Deribit
     │ │ │ │ │ │ │ └─────── macro_calendar       ← Financial Modeling Prep
     │ │ │ │ │ │ └───────── funding_regime       ← Binance histórico funding
     │ │ │ │ │ └─────────── liquidation_zones    ← Binance klines wicks proxy
     │ │ │ │ └───────────── correlation_data     ← yfinance retornos 30d
     │ │ │ └─────────────── coinmarketcap        ← CMC Pro API
     │ │ └───────────────── fear_greed_index     ← alternative.me
     │ └─────────────────── crypto_derivatives   ← Binance Futures (ccxt) x3
     └───────────────────── traditional_markets  ← yfinance x9

Cache layer (diskcache): TTL por categoría
   yfinance_daily=1h | crypto_realtime=60s | funding_history=30min | macro=6h

Loop de rendimiento (offline; en CI corre antes del brief y no lo bloquea):
   evaluate_calls.py
      → modules/evaluator.py   (decisión operativa al cierre del horizonte +
                                niveles entry/stop/tp sobre velas Binance/yfinance)
      → output/eval_results.jsonl   detalle por call (sólo filas v2)
      → output/perf.json            agregado → dashboard HTML (brief.py lo lee)
      → con --write: calls.jsonl    marca evaluated=true + eval[]
   modules/performance_feedback.py
      → resumen del rendimiento real → prompt (calibración del LLM)
```

---

## Fuentes de datos y edge informacional

| Capa | Fuente | Frecuencia | Edge |
|------|--------|------------|------|
| Precios tradicionales | Yahoo Finance | 1h cache | Niveles, volumen (ratio de última vela completa + parcial de hoy marcado), VWAP por sesión |
| Crypto derivados | Binance Futures (ccxt) | 60s cache | OI, funding actual, L/S ratio, taker buy/sell |
| Funding histórico | Binance fapi | 30min cache | Percentil 90d → detección de extremos crowded |
| Liquidaciones 24h | Binance klines (wick proxy) | 5min cache | Zonas de stops barridos, smart money sweeps |
| Sentimiento crypto | alternative.me Fear&Greed | 4h cache | Contrarian indicator |
| CMC Pro | CoinMarketCap | 5min cache | Dominance BTC/ETH, volumen global, derivados volume |
| Options BTC | Deribit (público) | 5min cache | PC ratio, max pain, gamma proxy (pin day risk) |
| Smart money semanal | CFTC Socrata API | 6h cache | Commercials vs Non-commercials net positioning |
| Calendario macro | Financial Modeling Prep | 6h cache | Eventos high-impact del día con hora local |
| News crypto | CryptoPanic | 5min cache | Titulares scored últimas 24h |
| News macro | Finnhub | 5min cache | News generales últimas 24h |
| **Curva yield + liquidez Fed** | **FRED (St. Louis Fed)** | **6h cache** | **Spread 10Y-2Y inversion (85% recession indicator), RRP/TGA delta semanal (Fed drain vs liquidez)** |
| **VIX term structure** | **Yahoo (^VIX9D, ^VIX3M, ^VVIX)** | **1h cache** | **Contango (calma) vs backwardation (stress) → regime shift 2-4 semanas** |
| **Sector rotation** | **Yahoo (XLK, XLF, XLE, XLY, XLU)** | **1h cache** | **Risk-on (Tech lead) vs risk-off (Utilities lead) vs inflación (Energy lead)** |
| **Correlación cruzada** | **Yahoo (retornos diarios alineados 90d)** | **1h cache** | **Matriz Pearson entre activos con `n_eff` → confluencia/divergencia** |

Todas las fuentes corren en paralelo con `ThreadPoolExecutor(max_workers=8)`.
Tiempo total típico: **10-15s en cold cache, <1s en warm cache.**

> **Fallbacks en la nube (geobloqueo de Binance).** Las IPs de datacenter de
> GitHub Actions reciben `HTTP 451` de Binance. El proyecto lo resuelve solo:
> precio, OHLCV multi-TF y derivados caen a **Bybit linear perpetual** primero y
> a **OKX USDT Swap** después (nunca se mezclan velas spot con derivados). En
> local sigue usando Binance directamente. Transparente, sin configuración.

---

## Pipeline completo

1. **Recolección paralela** (`modules/data_fetcher.collect_all_data`)
   Lanza 11 tareas concurrentes contra todas las fuentes. Cada fetcher está
   decorado con `@cached("categoria")` para reusar resultados dentro de su TTL.

2. **Post-procesamiento numérico** (`modules/indicators.py` + `modules/bias_engine.py`)
   Para cada activo (crypto 1w/1d/4h/1h/15m; tradicionales principales 1w/1d/1h/15m):
   - Descarga velas **solo cerradas** (se descarta la vela en curso).
   - Computa EMA10/20/55/200, RSI14, MACD, ATR, Bollinger %B, ADX.
   - Computa **z-score 30d, máximo drawdown 30d y volatilidad realizada 30d**
     sobre una ventana real de 30 días y anualiza según TF/mercado
     (`sqrt(365·barras/día)` crypto, `sqrt(252·barras/día)` tradicional).
   - Calcula bias score -100..+100 con pesos:
     `trend 30% + momentum 25% + positioning 20% + sentiment 15% + volatility 10%`.
     El componente de volatilidad pondera el z-score (±2.5σ → ±0.25) y penaliza
     drawdowns < -3% (clamp ±0.3).
   - Asigna etiqueta cualitativa con **bandas únicas** (motor y dashboard):
     `>=60 Muy alcista · >=25 Alcista · >-25 Neutral · >-60 Bajista · <=-60 Muy bajista`.
   - **QC determinista pre-LLM** (`modules/data_quality.py`): revisa rangos,
     saltos anómalos, huecos de velas, antigüedad y fuente. Si falta un dato
     crítico (BTC) fuerza `NO TRADE`; si falta otro activo, ese activo queda
     `NO TRADE` y el resto sigue operable. El resumen QC se inyecta al prompt.

3. **Construcción del prompt** (`modules/prompt_builder.py`)
   - **Sanitiza** el contexto con `_sanitize_node`: convierte `N/A`, `ERROR`,
     `none`, `null` o cadenas vacías en `None` para que el LLM nunca lea
     marcadores de error como datos reales.
   - Formatea TODO el contexto en un texto estructurado.
   - Inyecta las secciones especiales: **QC DETERMINISTA PRE-LLM**,
     **INDICADORES TÉCNICOS** (multitemporales), **BIAS SCORES**,
     **MATRIZ DE CORRELACIÓN** (alineada por fecha, ventana 90d, `n_eff` y
     `—` en vez de `NaN→0`), **MÉTRICAS ADICIONALES** (z-score / drawdown /
     volatilidad), **OPTIONS FLOW**, **COT REPORT**, **LIQUIDACIONES 24h**,
     **FUNDING RÉGIMEN**, **EVENTOS MACRO HOY**, **NEWS & SENTIMENT**.
   - En **BIAS SCORES**, si el bloque de bias trae trazabilidad (`compute_bias`
     o `bias_detail` anidado), imprime además por activo los pesos efectivos y
     pre-ADX, faltantes/redistribución, `ADX14` e `is_crypto`; los dicts legacy
     sin esos campos conservan la línea compacta (`PROMPT_VERSION = v2.0.2`).
   - Anexa el template editable (`Prompt Maestro — Daily Market Intelligence
     & Trading Opportunities.md` por defecto, o el legacy
     `Prompt Maestro — Institutional...md` para A/B). Si es un `Prompt
     Maestro` (.md) no se anexa el esquema JSON legado: el contrato v2.0 ya
     viaja dentro del propio template (anexo técnico).
   - Inyecta `Versión prompt: vX.X` para tracking.

4. **Generación con LLM** (`modules/brief_generator.py`)
   - **Gemini** vía `google-genai` con Google Search Grounding activable.
     Con `thinking_config.thinking_budget=0` (modelos Flash/Lite) para volcar
     todo el presupuesto a la respuesta visible; si el grounding agota cuota
     (`RESOURCE_EXHAUSTED`) se reintenta sin search.
   - **Cadena de fallback entre modelos Gemini** (misma API key):
     `GEMINI_MODEL` (primario) → `GEMINI_FALLBACK_MODELS` (en orden). Si
     **toda** la cadena falla en una pasada, espera ~60s y la repite (2
     pasadas) para dar tiempo a liberar cuota por minuto.
   - **Fallback externo OpenRouter / Groq** (API OpenAI-compatible): si toda
     la cadena Gemini falla, o con `--model openrouter`, se llama primero a
     `OPENROUTER_MODEL` (default
     `nvidia/nemotron-3-ultra-550b-a55b:free`). Si OpenRouter falla o no hay
     key, se intenta Groq (`GROQ_MODEL`, default
     `llama-3.3-70b-versatile`; también soporta
     `meta-models/muse-spark-open`). Ante 403/404 con Groq conmuta
     automáticamente a `openai/gpt-oss-120b`.
   - Retry 3x con exponential backoff para 429/5xx.
   - Temperatura 0.3 para consistencia (Muse Spark Open usa su default).

5. **Extracción JSON + Logbook** (`modules/logbook.py`)
   - Busca el bloque ` ```json ... ``` ` y lo **normaliza al esquema rico**
     canónico (`report`, `regime`, `aggregate`, `assets`, `intermarket`,
     `catalysts`, `risks`, `best_setup`, `no_trade_conditions`), con
     backward-compat para los esquemas legacy v1.4 (`principales`+
     `macro_context`) y v1.3 (`activos`).
   - Lo guarda como `output/brief_YYYY-MM-DD_<sesión>.json` (sidecar, una
     sesión por corrida: `tokio`, `londres` o `ny`).
   - **Motor determinista** (`modules/decision_engine.py`): recalcula `rr` y
     `ev_r` desde entry/stop/tp1/tp2 (usa `rr_tp1`, coherente con cierre en
     TP1; no resta costos), `aggregate` desde los activos tier P, normaliza
     `decision` y marca `levels_valid=false` si los niveles son incoherentes.
     Valida el R:R mínimo 2:1 (`rr_min_ok`); `aggregate` solo vota activos tier
     P con datos, niveles válidos, R:R ≥ 2 y score ≥ 70; `scoring.total` queda
     `null` si falta una dimensión; `best_setup` solo se acepta con niveles
     válidos, R:R ≥ 2, score ≥ 85 y scoring completo (si no, `NO TRADE` con la
     frase fija en `no_trade_conditions`). `ev_r` se marca
     `ev_r_calibrated=false` mientras no haya calibración empírica de
     `probability`; la UI lo muestra como `EV (no calibrado)`. Las correcciones
     quedan en `structured._decision_engine.corrections`.
   - Valida el `price`/`nivel` cotizado por el LLM contra el snapshot ±0.5 %
     (si difiere, lo corrige y guarda `price_llm`); separa `llm_bias` de
     `engine_bias_score`; aplica el QC determinista (NO TRADE automático si
     falta dato crítico).
   - Agrega una línea a `output/calls.jsonl` con: timestamp, ai_label,
     prompt_version, `indicator_version`, `bias_version`,
     `decision_engine_version`, `versions`, structured, snapshot (precios +
     bias scores + `bias_detail` al momento), `synthetic` y `evaluated=false`.
     `bias_detail` también se guarda por activo en `features`: componentes
     crudos, pesos efectivos y pre-ADX, faltantes/redistribución, ADX y
     `is_crypto`, para el estudio de sensibilidad de pesos (V2c).
   - **Fallback sintético**: si el LLM no emitió el bloque JSON, se sintetiza
     uno mínimo desde los bias_scores (`build_synthetic_structured`) para que
     el logbook nunca quede vacío (queda marcado `synthetic=true`).
   - Limpia el JSON crudo del MD/HTML entregado al usuario.

6. **Entrega** (`modules/delivery.py`)
   - Decora el brief: extrae sesgo, mercado líder, versión prompt, IA.
   - Reescribe el encabezado en formato canónico. El título muestra el modelo de
     IA que **realmente** generó el análisis (refleja el fallback si ocurrió).
   - El subtítulo del header HTML muestra la **hora local de cada bolsa**
     (Tokio · Londres · Nueva York) y resalta la **próxima apertura** —en vez de
     un texto fijo— calculado con `zoneinfo` (`build_header_subtitle`).
   - Genera HTML (parser propio sin dependencias) e **inyecta el dashboard**:
     tarjetas de sesgo por activo (orden por tier P/M/W) + gráfico Chart.js +
     tabla de **rendimiento histórico** leída de `output/perf.json`.
   - Envía documento HTML por Telegram si corresponde; el navegador solo se
     abre en modo `html`/`both` con `open_browser=True` (nunca en Telegram).
   - Guarda siempre Markdown como respaldo timestamped.
   - Si falla el canal de entrega solicitado o el registro del logbook,
     `brief.py` termina con código distinto de 0 (código 2 entrega, 3 logbook)
     para que GitHub Actions marque el run como fallido y dispare el aviso
     `if: failure()`. Un fallo del logbook no bloquea la entrega del brief.

---

## Estructura del proyecto

```
MarketBrief/
├── brief.py                       # Orquestador principal (CLI entry)
├── config.py                      # Variables, símbolos, paths, timezone
├── evaluate_calls.py              # CLI del evaluador (decisión + niveles + R; EVAL_VERSION=10)
├── prompt_template.txt            # Template legacy v1 (A/B)
├── prompt_template_v2.txt         # Template legacy v2 (A/B, deprecado)
├── Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md  # Default v2.0
├── requirements.txt
├── install_scheduled_task.ps1     # Tarea programada Windows
├── remove_scheduled_task.ps1
├── run_brief.bat                  # Launcher HTML
├── run_brief_telegram.bat         # Launcher Telegram
│
├── modules/
│   ├── cache.py                   # diskcache TTL backend + decorador @cached
│   ├── data_fetcher.py            # 11 fetchers + ThreadPool collect_all_data
│   ├── indicators.py              # EMA, RSI, MACD, ATR, BB%, ADX, z/dd/vol
│   ├── bias_engine.py             # Score -100..+100 con desglose por componente
│   ├── options_flow.py            # Deribit BTC: PC ratio, max pain, gamma proxy
│   ├── news_sentiment.py          # CryptoPanic + Finnhub aggregator
│   ├── cot_report.py              # CFTC Legacy Futures-Only vía Socrata
│   ├── prompt_builder.py          # Contexto sanitizado + esquema JSON
│   ├── brief_generator.py         # Gemini + cadena de fallback (modelos Gemini)
│   ├── delivery.py                # MD parser, HTML + dashboard, Telegram
│   ├── evaluator.py               # Eval v3: decisión al horizonte, niveles, R, calibración
│   ├── decision_engine.py         # Motor determinista: rr/ev_r/aggregate/decision
│   ├── performance_feedback.py    # Feedback de rendimiento real → prompt
│   ├── session.py                 # Sesiones Tokio/Londres/NY + nombres con fecha
│   └── logbook.py                 # JSON rico normalizado + sidecar + calls.jsonl
│
├── tests/                         # pytest (lógica sin red)
├── conftest.py                    # Raíz en sys.path para pytest
│
├── output/                        # Briefs generados + logbook
│   ├── brief_YYYY-MM-DD_<sesión>.md
│   ├── brief_YYYY-MM-DD_<sesión>.html   # Incluye dashboard de rendimiento
│   ├── brief_YYYY-MM-DD_<sesión>.json   # Sidecar JSON estructurado
│   ├── calls.jsonl                # Append-only logbook (evaluated/write-back)
│   ├── eval_results.jsonl         # Detalle de la última evaluación
│   └── perf.json                  # Agregado de rendimiento (dashboard)
│
├── logs/                          # Logs por corrida
│   └── brief_YYYY-MM-DD_HHMMSS.log
│
├── docs/                          # Notas y análisis puntuales
├── .cache/                        # diskcache local (gitignored)
├── .env                           # API keys (no commit)
└── .env.example
```

---

## Instalación

### 1. Crear entorno virtual

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2. Instalar dependencias

```powershell
pip install -r requirements.txt
```

Dependencias clave:
- `google-genai` — Gemini API
- `yfinance` — Yahoo Finance
- `ccxt` — Binance Futures unified API
- `requests`, `python-dotenv`
- `diskcache` — caché TTL local
- `pandas`, `numpy` — indicadores técnicos

### 3. Configurar `.env`

```powershell
Copy-Item .env.example .env
```

Edita `.env` con tus API keys (ver sección siguiente).

---

## Variables de entorno

Todas configuradas en `.env`. Las marcadas como `(opcional)` se omiten gracefully.

### IA

| Variable | Default | Descripción |
|----------|---------|-------------|
| `GEMINI_API_KEY` | — | API key de Gemini (se requiere esta, `GROQ_API_KEY` u `OPENROUTER_API_KEY`) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Modelo primario de Gemini |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash,gemini-2.5-flash-lite,gemini-3.1-flash-lite,gemini-3.5-flash-lite,gemini-3.8-flash` | Fallbacks en orden, separados por coma |
| `MAX_TOKENS` | `32768` | Tokens de salida máximos |
| `AI_MODEL` | `gemini` | Proveedor por defecto: `gemini`, `groq` u `openrouter` |
| `GROQ_API_KEY` | — | API key de Groq para el fallback externo (opcional) |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Modelo de Groq (ej. `meta-models/muse-spark-open`) |
| `OPENROUTER_API_KEY` | — | API key de OpenRouter para el fallback externo (opcional) |
| `OPENROUTER_MODEL` | `nvidia/nemotron-3-ultra-550b-a55b:free` | Modelo de OpenRouter |

> **Cadena de fallback.** Si el primario falla tras sus reintentos internos, el brief cae al siguiente modelo de `GEMINI_FALLBACK_MODELS` (misma API key). Si **toda** la cadena falla en una pasada, espera ~60s y la repite (2 pasadas) para dar tiempo a liberar cuota por minuto. Si toda la cadena Gemini falla, se intenta OpenRouter (`OPENROUTER_MODEL`) y, si también falla, Groq (`GROQ_MODEL`). El título, el footer y un banner de contingencia en el HTML muestran el modelo que **realmente** lo generó. Lógica en `generate_brief_with_fallback` (`modules/brief_generator.py`).

> **Groq.** `Muse Spark Open` está en preview Enterprise en Groq, por lo que requiere acceso aprobado. En planes Free/Developer, `openai/gpt-oss-120b` limita a 8K TPM: un prompt más grande devuelve `HTTP 413 Request too large`.

> **OpenRouter.** El modelo `nvidia/nemotron-3-ultra-550b-a55b:free` soporta 1M de contexto y hasta 65.536 tokens de salida. Los modelos `:free` tienen límites de requests por minuto/día según la cuenta; un `429` se reintenta con backoff.

> **Límite de tokens.** `MAX_TOKENS` fija el techo de salida. Los modelos Flash/Lite se invocan con `thinking_config.thinking_budget=0` (todo el presupuesto va a la respuesta visible).

### Datos de mercado

| Variable | Default | Descripción |
|----------|---------|-------------|
| `CMC_API_KEY` | — | CoinMarketCap (recomendado, free tier) |
| `FMP_API_KEY` | — | Financial Modeling Prep (calendario macro, opcional) |
| `CRYPTOPANIC_API_KEY` | — | News crypto scored (opcional) |
| `FINNHUB_API_KEY` | — | News macro/equity (opcional, 60 req/min free) |
| `FRED_API_KEY` | — | Federal Reserve Economic Data (recomendado, free key) |

### Entrega

| Variable | Default | Descripción |
|----------|---------|-------------|
| `DELIVERY_METHOD` | `html` | `html`, `telegram` o `both` |
| `TELEGRAM_BOT_TOKEN` | — | Required si Telegram |
| `TELEGRAM_CHAT_ID` | — | Required si Telegram |

### Versionado y A/B testing

| Variable | Default | Descripción |
|----------|---------|-------------|
| `PROMPT_VERSION` | `v2.0.2` | Tag inyectado en cada brief + logbook |
| `PROMPT_SCHEMA_VERSION` | `2.0` | Versión del contrato JSON v2.0 |


---

## Uso

### Comandos básicos

```powershell
# Default (según DELIVERY_METHOD en .env)
.\venv\Scripts\python.exe brief.py

# Forzar HTML local
.\venv\Scripts\python.exe brief.py --html

# HTML sin abrir navegador
.\venv\Scripts\python.exe brief.py --html --no-open

# Enviar por Telegram
.\venv\Scripts\python.exe brief.py --telegram

# Ambos
.\venv\Scripts\python.exe brief.py --both

# Gemini sin web search
.\venv\Scripts\python.exe brief.py --no-search

# Forzar OpenRouter (prueba manual)
.\venv\Scripts\python.exe brief.py --model openrouter

# Forzar Groq (prueba manual)
.\venv\Scripts\python.exe brief.py --model groq
```

### Argumentos CLI

| Argumento | Efecto |
|-----------|--------|
| `--html` | Genera HTML local |
| `--telegram` | Envía por Telegram (también genera HTML) |
| `--both` | HTML + Telegram |
| `--model {gemini,groq,openrouter}` | Fuerza el proveedor de IA |
| `--no-search` | Desactiva Google Search Grounding en Gemini |
| `--no-open` | No abre navegador tras generar HTML |

### Launchers `.bat`

```bat
run_brief.bat              :: HTML
run_brief_telegram.bat     :: Telegram
```

---

## Outputs generados

Cada corrida produce:

| Archivo | Contenido |
|---------|-----------|
| `output/brief_YYYY-MM-DD_<sesión>.md` | Brief en Markdown (siempre, respaldo) |
| `output/brief_YYYY-MM-DD_<sesión>.html` | Brief en HTML con dashboard de sesgo + rendimiento (si `--html`, `--telegram` o `--both`) |
| `output/brief_YYYY-MM-DD_<sesión>.json` | Sidecar JSON estructurado (esquema rico, normalizado) |
| `output/calls.jsonl` | Append-only logbook acumulado (con `evaluated` / `eval`) |
| `output/eval_results.jsonl` | Detalle de la última corrida de `evaluate_calls.py` |
| `output/perf.json` | Agregado de rendimiento (dashboard del HTML) |
| `logs/brief_YYYY-MM-DD_HHMMSS.log` | Log detallado de la corrida |

> `eval_results.jsonl` y `perf.json` los genera `evaluate_calls.py` (no cada
> brief). El HTML los reutiliza: `brief.py` lee `perf.json` y lo inyecta en el
> dashboard de rendimiento.

### Esquema del JSON estructurado (v2.0)

```json
{
  "report":  { "date": "2026-05-25", "analysis_time": "08:30",
               "timezone": "America/New_York",
               "market_bias": "Alcista|Bajista|Neutral|Mixto",
               "market_leader": "BTC|...", "environment": "risk-on|...",
               "model": "gemini", "prompt_version": "v2.0" },
  "regime":  { "primary": "...", "secondary": "...", "confidence": null },
  "aggregate": { "main_assets_average_bias": 0,
                 "main_assets_average_score": 0,
                 "decision": "LONG|SHORT|WAIT|NO TRADE" },
  "assets": {
    "BTC":    { "tier": "P", "data_available": true, "price": 0,
                "bias": 0, "setup_score": 0, "confidence": 0,
                "signal_quality": "A+|A|B|C|NO TRADE",
                "decision": "LONG|SHORT|WAIT|NO TRADE",
                "entry_low": 0, "entry_high": 0, "condition": "",
                "stop": 0, "tp1": 0, "tp2": 0,
                "rr": 0, "probability": 0, "ev_r": 0 },
    "SP500":  { "tier": "P", "...": "..." },
    "NASDAQ": { "tier": "P" }, "GOLD": { "tier": "P" }, "OIL": { "tier": "P" },
    "DXY":    { "tier": "M" }, "VIX": { "tier": "M" }, "US10Y": { "tier": "M" },
    "ETH":    { "tier": "W" }, "SOL": { "tier": "W" },
    "SILVER": { "tier": "W" }, "US02Y": { "tier": "W" },
    "XRP":    { "tier": "E" }, "BRENT": { "tier": "E" }, "DOW": { "tier": "E" }
  },
  "scoring": { "macro_fundamental": 0, "structure": 0,
               "indicators_volume": 0, "liquidity_positioning": 0,
               "rr_invalidation": 0, "total": 0 },
  "top_news": [ { "rank": 1, "title": "", "source_url": "" } ],
  "macro": { "fed_policy": "", "...": "..." },
  "intermarket": { "btc_vs_nasdaq": "", "dxy_vs_gold_btc": "",
                   "vix_signal": "", "watchlist_signal": "" },
  "catalysts": [], "risks": [], "best_setup": { "asset": "",
                   "direction": "LONG|SHORT", "quality": "Alta|Media|Baja",
                   "setup_score": 0, "entry_low": 0, "entry_high": 0,
                   "sl": 0, "tp1": 0, "tp2": 0, "rr": 0 },
  "no_trade_conditions": []
}
```

> **Compatibilidad.** `modules/logbook.normalize_structured` unifica cualquier
> esquema al rico. Acepta también el legacy v1.4 (`principales` +
> `macro_context`, con `sesgo`/`soporte`/`invalidacion`/`setup`) y v1.3
> (`activos`). Los campos `tier` se derivan por activo (P/M/W/E). El tier E
> requiere agregar el símbolo a `config.py` antes de usarse en el brief.

---

## Logbook y evaluación de calls

Cada brief genera una entrada en `output/calls.jsonl` con:

- Timestamp ISO 8601 UTC
- `ai_label` (proveedor + modelo)
- `prompt_version`
- `structured` (JSON normalizado al esquema rico)
- `snapshot` (precios + bias scores al momento del brief — ground truth)
- `shadow_signal` (señal multi-TF 4H/1H/15m en modo sombra; aditiva, solo
  observación — ver abajo)
- `shadow_structure` (estructura SMC/ICT 4H/1H/15m de BTC en modo sombra;
  aditiva, solo observación — ver abajo)
- `synthetic` (si el JSON fue sintetizado por el fallback)
- `evaluated` (lo marca el evaluador; `false` hasta entonces)

### Evaluador v10 (`evaluate_calls.py` + `modules/evaluator.py`; `EVAL_VERSION = 10`)

Mide la **decisión operativa** (`LONG`/`SHORT`) al cierre de un horizonte fijo
(`call_ts + horizon`), no el movimiento "alguna vez después". El sesgo
(`bias`) se evalúa aparte como métrica informativa.

- `complete=false` (ventana aún abierta) → no se puntúa.
- `WAIT`/`NO TRADE` no son calls operables → skip (no inflan el hit rate).
- **Clasificación direccional (v5, vigente desde 2026-12-30):** con
  `band = threshold + cost`, cada call LONG/SHORT con ventana completa guarda
  `direction_result`:
  - LONG: `win` si `move > +band`, `loss` si `move < -band`, `flat` si no.
  - SHORT: `win` si `move < -band`, `loss` si `move > +band`, `flat` si no.
  - Se guardan `band` y `move_raw` (sin redondear). `hit` queda como alias
    legacy (`True` solo en `win`).
  - **Universos:** `direction_all` incluye todos los calls accionables con
    ventana completa (incluido `no_fill`); `direction_filled` es el hit rate
    principal y solo cuenta operaciones con `filled=true` (excluye `no_fill`).
    Cada universo reporta `win`, `loss`, `flat`, `n`, tasas sobre `n` y
    `win_rate_non_flat = win/(win+loss)`.
  - El payload legacy (`overall`, buckets) se conserva por compatibilidad; la
    consola y el panel HTML usan los nuevos universos.
- **Ventana exacta y cobertura (v6, vigente desde 2026-12-30):** solo se usan
  velas cerradas dentro de `[call_ts, call_ts + horizon]`. En TF horario se
  excluye la primera vela parcial (abre antes del call) y cualquier vela que
  cierre después del horizonte; en TF diario (yields) se admite la barra diaria
  que cierra dentro de la ventana. `exit_price` es el cierre de la última vela
  seleccionada. Cobertura = `Σ duración / duración de la ventana`; cripto 24/7
  exige `coverage >= 0.85`, tradicionales exigen al menos una vela cerrada
  (cierres por sesión/festivos no penalizados). `complete = reloj >= window_end
  ∧ coverage_ok`; cobertura insuficiente deja la fila sin puntuar y con
  `reason="cobertura insuficiente..."`.
- **Fuente e instrumento (v6):** historia cripto en orden Binance USDⓈ-M
  Futures perp → Bybit linear perp → OKX USDT Swap → yfinance spot (último
  recurso). Cada fila guarda `history_source`, `history_instrument`,
  `snapshot_instrument`, `coverage`, `window_start`, `window_end` y
  `basis_warning`. El snapshot nuevo registra `instruments`/`sources`
  (`logbook.build_market_snapshot`). Si la historia y el snapshot mezclan spot
  con perp (`basis_warning=true`), se marca `execution_excluded="basis_warning"`
  y se anula `r_realized` (se excluye del R de niveles y se reporta).
- **Incertidumbre y muestra (stats v2, `STATS_VERSION = 2`):** cada bloque
  direccional (global, por activo y por versión) incluye `n`, `win_ci95`
  (Wilson 95 % sobre `win_rate`) y `sample_insufficient = n < 30`. El panel HTML
  muestra `n`, el intervalo 95 % y el aviso de muestra insuficiente.
- **Muestra no solapada (E9, stats v2):** como las 3 sesiones diarias comparten
  horizonte de 24 h, se añade una estimación independiente greedy por activo
  (`_select_non_overlapping_rows`: selecciona una fila solo si su `timestamp`
  es posterior o igual al fin de la ventana seleccionada previa). En cada
  `direction_all`/`direction_filled` (global y por activo) hay un bloque
  `non_overlap` con `n_calls` (filas originales) y `n_eff` (muestra efectiva),
  tasas, baselines y `win_ci95` calculado sobre `n_eff`. La consola y el panel
  HTML muestran `n` y `n_eff`/IC del no solapado (columna `n_eff` por activo).
- **Líneas base:** calculadas sobre las mismas filas de cada universo
  (`direction_filled` y `direction_all` por separado):
  - `always_long`: evalúa cada movimiento como LONG con la misma banda.
  - `previous_direction`: dirección accionable del call anterior del mismo
    activo por `timestamp` (la primera fila sin dirección previa se excluye).
  - `random`: analítico sin azar simulado; `win = loss = (n_up+n_down)/2`,
    `flat = n_flat`, con la misma `n`.
  - Cada línea base reporta `win/loss/flat/n`, tasas, `win_ci95` y
    `sample_insufficient`.
- `stats_version` se guarda en `perf.json`; las mejoras de agregación
  (Wilson, baselines, no solapado) no cambian fórmulas por fila, por eso no
  suben `EVAL_VERSION` (actualmente `stats_version=2`).
- Ejecución de niveles con fill obligatorio (la vela solapa `entry` o la zona
  `[entry_low, entry_high]`). En cada vela el stop se comprueba antes que el
  TP: si ambos se tocan, gana el stop (criterio conservador). El primer TP
  alcanzado cierra la posición (sin runner; TP1). Ver
  [`docs/FORMULAS.md`](docs/FORMULAS.md) §6.
- **Orden intravela conservador (v7, vigente desde 2026-12-30):** en la vela de
  fill solo se evalúa el stop; TP1 no se evalúa en esa vela porque su toque pudo
  ser anterior a la entrada. TP1 solo cierra en velas posteriores al fill. TP2
  es informativo (`rr_calc_tp2`) y no cierra ni cuenta como `outcome`.
- **Resolución intravela 15m (v8, vigente desde 2026-12-30):** para cada activo
  se piden velas de `15m` y `1h` (o solo `1d` para yields) y se elige por call
  la primera resolución con cobertura suficiente (`15m` preferida; si no cubre,
  cae a `1h`; yfinance 15m solo alcanza ~60 días). Cada fila guarda
  `bar_interval`. El R y la ejecución se reportan desglosados por resolución en
  `execution.by_bar_interval` (consola y sub-línea del panel HTML); no se mezcla
  R de 15m y 1h sin ese desglose.
- **Dirección y niveles (v9, vigente desde 2026-12-30):** `direction` solo es
  LONG/SHORT si `decision` normalizada es accionable; textos libres
  (`"sit on hands"`, etc.) ya no inventan trade con `entry/stop`. La inferencia
  por `entry/stop` solo aplica a esquemas legacy explícitos (`prompt_version`
  v1.x, `schema_version < 3` u `setup` legacy) con `decision` ausente. La
  validación de niveles usa una única función pura compartida
  (`modules/validation.py:levels_valid`) para `decision_engine` y el evaluador
  (mismos criterios `entry>0`, `stop>0`, `tp2 > tp1` estricto, también en
  SHORT).
- **Calibración y `probability` (v10, vigente desde 2026-12-30):**
  - `probability` se normaliza al contrato 0–100 (`probability_pct` +
    `probability_status`). En v2 un valor `0 < p <= 1` es ambiguo y se descarta
    (`probability=None`, `ambiguous_fraction`); solo en legacy v1 se interpreta
    como fracción (`×100`, `legacy_fraction_rescaled` y corrección registrada).
    Valores fuera de 0–100 o inválidos → `None`.
  - `calibration.actual` se calcula sobre exactamente las mismas `n` filas que
    entraron en `probability`/Brier (con `n_hits`/`n_misses`), no sobre todo
    `overall`. El feedback al prompt usa también ese mismo subconjunto.
  - `decision_engine` conserva el `confidence` original del LLM (clamp 0–100);
    `setup_score` sigue mandando en `signal_quality`; solo se rellena
    `confidence` con `setup_score` si faltaba.
- **Cierre a horizonte (v4, vigente desde 2026-12-30):** si la posición se
  llenó y no tocó stop ni TP, al completarse la ventana se cierra a mercado al
  `close` de la última vela: `outcome="none"`, `exit_reason="horizon_close"`,
  LONG `(exit-entry)/risk - cost_r`, SHORT `(entry-exit)/risk - cost_r`. Entra
  al R medio. Con ventana incompleta queda `pending` sin R.
- Costos por activo (spread/slippage) restados del R: `r_realized`.
- Yields (`US10Y`/`US02Y`) se miden en puntos porcentuales, no en % relativo,
  y usan velas diarias (`2YY=F` para el 2Y).
- Guard de anomalías: un movimiento imposible para el activo (p.ej. mezclar
  `^IRX` con `2YY=F`) se marca como `movimiento anómalo` y no se puntúa.
- Calibración sólo con `probability` declarada (Brier); `confidence` no se usa.
- **Versiones separadas (`eval_version`):** `perf.json` y el feedback al prompt
  usan solo la versión actual del evaluador (`EVAL_VERSION`); los históricos de
  versiones anteriores conviven en `eval_results.jsonl` y `calls.jsonl` sin
  pisarse (el merge y el write-back usan la versión como parte de la clave).
  `perf.json` incluye además `aggregated.by_eval_version` con el desglose
  separado de cada versión.
- Salidas: reporte en consola, `output/perf.json`, `output/eval_results.jsonl`
  y, con `--write`, el write-back a `calls.jsonl`.

```powershell
# Evaluar calls cerradas (>=24h) y recalcular perf.json + eval_results.jsonl
.\venv\Scripts\python.exe evaluate_calls.py

# Write-back: marca evaluated=true y adjunta eval[] en calls.jsonl
.\venv\Scripts\python.exe evaluate_calls.py --write

# Solo los últimos 7 días
.\venv\Scripts\python.exe evaluate_calls.py --last 7

# Ventana de evaluación en horas (default 24)
.\venv\Scripts\python.exe evaluate_calls.py --horizon 48

# Edad mínima requerida (default = horizon, evita ventanas incompletas)
.\venv\Scripts\python.exe evaluate_calls.py --min-hours 12

# Solo dirección (omite la validación de niveles)
.\venv\Scripts\python.exe evaluate_calls.py --no-levels

# Filtrar por sesión (tokio|londres|ny)
.\venv\Scripts\python.exe evaluate_calls.py --sessions ny

# Comparativo lado a lado por eval_version (solo lectura; no modifica históricos)
# Escribe comparison.json y perf_v<N>.json en --output-dir (default: output/compare)
.\venv\Scripts\python.exe evaluate_calls.py --compare
.\venv\Scripts\python.exe evaluate_calls.py --compare --output-dir .\tmp\compare
```

Output (consola):

```
RESULTADO ACUMULADO (decisión operativa al cierre del horizonte)
  eval_version activa: 6 (N filas; disponibles: {'2': X, '3': Y, '4': Z, '5': W, '6': V})
  Dirección filled (sin no_fill): win=1 loss=1 flat=1 n=3 | win=33.3% loss=33.3% flat=33.3% (win non-flat=50.0%) IC95=[6.1%, 79.2%] · MUESTRA INSUFICIENTE (n<30)
  Dirección todos (incl. no_fill): win=1 loss=2 flat=1 n=4 | win=25.0% loss=50.0% flat=25.0% (win non-flat=33.3%) IC95=[4.6%, 69.9%] · MUESTRA INSUFICIENTE (n<30)
    filled Siempre LONG: win=1 loss=1 flat=1 n=3 | ...
    filled Dirección previa: ...
    filled Azar: ...
  Calibración: 56.7% declarada vs 33.3% real · Brier=0.255 (n=3)
  Sesgo (informativo): hit= 10 miss= 32 skip=  2  →  23.8%
  Ejecución: tp1=1 stop=2 no_fill=10 pending=0 none=3
  R medio: -0.511 (n=3, suma=-1.53)
  Ejecución por bar_interval (no mezclar R entre resoluciones):
    15m: tp1=1 stop=0 ... · R medio=1.0 (n=1)
    1h: tp1=0 stop=2 ... · R medio=-1.0 (n=2)

POR ACTIVO / POR PROMPT VERSION / POR SESIÓN / POR EVAL VERSION
  ...
```

### Criterio de hit/miss (decisión)

- `band = threshold + cost` del activo (`ASSET_EVAL_CONFIG` en
  `modules/evaluator.py`).
- `direction_result` (v5):
  - `LONG`: `win` si `move > +band`; `loss` si `move < -band`; `flat` en el resto.
  - `SHORT`: `win` si `move < -band`; `loss` si `move > +band`; `flat` en el resto.
- `hit` legacy: `True` solo en `win`; `False` en `loss`/`flat`; `None` en
  `WAIT`/`NO TRADE`/sin movimiento.
- Universos: `direction_filled` (solo operaciones con fill; hit rate principal)
  y `direction_all` (todas las decisiones accionables con ventana completa,
  incluye `no_fill`, como referencia).
- Umbrales/costos por activo en `ASSET_EVAL_CONFIG` (`modules/evaluator.py`).

### Criterio de ejecución de niveles

- La dirección se toma de `decision` (legacy: inferida de entry/stop, o del
  setup+sesgo al normalizar).
- Fill obligatorio: la vela debe operar el `entry` (o solapar la zona de
  entrada); si nunca lo toca → `outcome="no_fill"`, `filled=false`, sin
  `r_realized`. Desde v5, `no_fill` queda fuera de `direction_filled` (hit rate
  principal) pero se conserva en `direction_all` para ver si la dirección
  acertó aunque la entrada no se llenara.
- Conservador: si stop y TP tocan la misma vela, gana el stop (se comprueba
  primero).
- `r_realized` = R:R al primer TP alcanzado (sin runner) − `cost_r`.
- **Cierre a mercado al horizonte (v4):** las posiciones llenadas que no tocan
  stop ni TP (`outcome="none"`, `exit_reason="horizon_close"`) se cierran con
  el `close` de la última vela de la ventana y `r_realized` = R flotante
  (`(exit-entry)/risk` o `(entry-exit)/risk`) − `cost_r`. Cuentan en el R medio;
  antes de `EVAL_VERSION=4` quedaban fuera. En ventana incompleta quedan
  `pending` sin R.
- Activos con historia: BTC/ETH/SOL/XRP (Binance Futures perp → Bybit linear
  perp → OKX USDT Swap → yfinance spot marcado) + SP500/NASDAQ/GOLD/OIL/DXY/
  VIX/SILVER (yfinance 15m/1h), BRENT/DOW (yfinance 15m/1h) y US10Y/US02Y
  (yfinance diario). Para activos sin historia configurada sólo se evalúa
  dirección. La resolución usada por fila queda en `bar_interval`.
- **Datos y calidad (Fase 2):** RSI Wilder devuelve 100/0/50 en rachas sin
  pérdidas/ganancias o serie plana; L/S y taker de Binance se ordenan por
  timestamp y castean strings; fallback de ingesta 100 % perpetuo
  (Bybit → OKX); correlaciones Pearson alineadas por fecha en ventana 90d con
  `n_eff` y sin `NaN→0`; CMC conserva `None` (no `0`); VWAP por sesión;
  fechas/zonas con `zoneinfo` (UTC/NY) y sesión fijada al inicio de la corrida
  con feriados de bolsa 2026–2027. `price`/`nivel` del LLM se valida contra el
  snapshot ±0.5 %, `llm_bias` y `engine_bias_score` quedan separados y las
  bandas de bias son únicas. El logbook guarda versiones de indicadores,
  bias y motor de decisión.

### Calibración

`perf.json` incluye `calibration`: la `probability` media declarada por el LLM
(0–100 normalizado) vs el `actual` (hit rate real **en el mismo subconjunto**
de filas que declararon probability, con `n_hits`/`n_misses`) y el Brier score.
Una `probability` alta con `actual` bajo indica sobreconfianza.

### Estudio offline de umbrales (fijo vs ATR, solo lectura)

`scripts/eval_threshold_study.py` compara el umbral fijo actual (`band` de cada
fila, `threshold + cost`) contra `k * f_atr14_pct + cost` (ATR14 D1 % del
logbook) con **walk-forward mensual**: para evaluar un mes elige `k` solo con
meses anteriores (rejilla prefijada `0.5, 0.75, 1.0, 1.25, 1.5`,
`min_train_rows=30`) y evalúa en el mes siguiente. No modifica `output/` ni los
umbrales de producción; reporta `n`, `win_rate`, IC95 de Wilson, `k` elegido por
mes y conteo de meses mejor/peor. Solo escribe JSON si se pasa `--output`.

```powershell
.\venv\Scripts\python.exe scripts\eval_threshold_study.py
.\venv\Scripts\python.exe scripts\eval_threshold_study.py --output $env:TEMP\threshold_study.json
```

Un cambio de umbrales en producción exige PR aparte aprobado y `EVAL_VERSION`
nuevo.

### Estudio offline de pesos del bias y cortes ADX (solo lectura)

`scripts/bias_weight_study.py` empareja `eval_results.jsonl` con
`calls.jsonl` por `call_id` + activo y evalúa escenarios prefijados de pesos del
bias y cortes ADX con **walk-forward mensual UTC** (el escenario se elige solo
con meses anteriores; rejilla fija: baseline, `trend_heavy`,
`momentum_heavy`, `adx_loose`, `adx_tight`, `no_adx`). La dirección predicha es
el signo del score y el resultado es `win`/`loss`/`flat` con la banda simétrica
`band` del evaluador.

- Usa `features[activo].bias_detail` cuando existe (filas nuevas).
- En filas legacy sin `bias_detail` reconstruye `trend`/`momentum`/`volatility`
  desde los indicadores de `features` y solo acepta las que reproducen el score
  guardado (±2), para no mezclar componentes ocultos (`positioning`/`sentiment`).
- Reporta `n`, `win_rate`, IC95 de Wilson, `MUESTRA INSUFICIENTE` si `n < 30`,
  desglose OOS por régimen ADX (`<15`, `15-25`, `25-30`, `>=30`) y tabla OOS
  descriptiva por escenario (no se usa para elegir).
- No modifica `output/` ni los pesos de producción; solo escribe JSON si se
  pasa `--output`. Cualquier ajuste real de pesos exige PR aparte con
  `BIAS_VERSION` nuevo.

```powershell
.\venv\Scripts\python.exe scripts\bias_weight_study.py
.\venv\Scripts\python.exe scripts\bias_weight_study.py --output $env:TEMP\bias_study.json
```

`--min-train` (default 100) y `--score-tolerance` (default 2) permiten repetir
el estudio con otros umbrales; requieren al menos dos meses con datos.

### Señal multi-TF en sombra (S1, solo observación)

`modules/shadow_signal.py` (`SHADOW_SIGNAL_VERSION = "1.0"`) calcula una señal
determinista para `BTCUSDT` a partir de los indicadores ya computados sobre
velas cerradas en 4H, 1H y 15M. Es solo observación: se persiste como campo
aditivo `shadow_signal` en `calls.jsonl` y **no** se inyecta al prompt ni
modifica `decision_engine`, evaluador, entregables ni dashboard.

- Por TF: `raw = clamp(0.6 * trend + 0.4 * momentum, -1, 1)` reutilizando
  `_trend_score` y `_momentum_score` de `bias_engine`; si `ADX14 < 15` (rango)
  se atenúa a la mitad (`score = raw * 0.5`); si falta ADX no se atenúa.
- Agregado: `composite = 0.50*4h + 0.30*1h + 0.20*15m` (redondeo 4 decimales).
- Dirección: `LONG` si `composite >= 0.20`; `SHORT` si `<= -0.20`; si no,
  `NEUTRAL`. `aligned` es `true` solo si los tres scores tienen el mismo signo
  estricto.
- Si falta o falla cualquier TF: `status="incomplete"`, `direction`,
  `composite` y `aligned` quedan `null`, y el detalle del TF guarda
  `available=false` con el motivo. Un fallo al calcular la señal en `brief.py`
  se loguea y se omite el campo sin abortar el brief.
- No cambia `PROMPT_VERSION`, `EVAL_VERSION`, `BIAS_VERSION` ni
  `DECISION_ENGINE_VERSION`.

### Estructura SMC/ICT en sombra (S2, solo observación)

`modules/smc_structure.py` (`SMC_STRUCTURE_VERSION = "1.0"`) calcula estructura
SMC/ICT determinista para `BTCUSDT` sobre velas cerradas en 4H, 1H y 15M (hasta
300 velas por TF) mientras los OHLCV completos existen en
`_compute_all_indicators_and_bias`. Se persiste como campo aditivo
`shadow_structure` en `calls.jsonl`; **no** se inyecta al prompt ni modifica
`decision_engine`, evaluador, entregables ni dashboard.

- **Swings:** fractal de 2 velas a cada lado con confirmación estricta
  (`high[i] > high[i±1]` y `high[i±2]`; lows con `<`). Se exponen los últimos
  2 de cada lado (más reciente primero) con `price` y `bars_ago`.
- **Tendencia:** `bullish` si los dos últimos swing highs y lows crecen
  (HH+HL); `bearish` si ambos decrecen (LH+LL); si no, `ranging`.
- **Último evento:** último cierre (últimas 20 velas) que rompe causalmente el
  último swing confirmado disponible antes de esa vela. Es `BOS` si el swing
  roto no cambia la dirección respecto al swing previo del mismo lado (high
  roto ≥ anterior; low roto ≤ anterior); si no, `CHoCH`. Guarda `kind`,
  `direction`, `level` y `bars_ago`.
- **Order block:** última vela opuesta antes del evento (hasta 10 velas atrás):
  bajista para ruptura al alza, alcista para ruptura a la baja. Zona
  `[low, high]` y `mitigated` si alguna vela posterior la solapa.
- **FVG:** patrón de 3 velas: alcista si `low[i] > high[i-2]` (zona
  `[high[i-2], low[i]]`), bajista si `high[i] < low[i-2]` (zona
  `[high[i], low[i-2]]`). Hasta los 3 no mitigados más recientes por TF (más
  reciente primero); mitigado si una vela posterior solapa la zona.
- **Sweeps:** en las últimas 5 velas, barrido alcista si `high > swing_high` y
  `close < swing_high`; bajista si `low < swing_low` y `close > swing_low`,
  usando el swing confirmado disponible en esa vela (sin look-ahead). Devuelve
  `active`, `level` y `bars_ago` por lado.
- Si falta un TF: ese TF queda `available=false` con motivo y el global
  `status="partial"`/`"incomplete"`; un fallo de cálculo se loguea y omite el
  campo sin abortar el brief. No cambia `PROMPT_VERSION`, `EVAL_VERSION`,
  `BIAS_VERSION`, `DECISION_ENGINE_VERSION` ni `SHADOW_SIGNAL_VERSION`.

### Features por call (aprendizaje)

Cada entrada nueva del logbook guarda `features` por activo (`modules/logbook.py`
→ `build_feature_snapshot`): RSI14, ATR%, EMA alignment, ADX, z-score, bias
score, `risk_pct`/`risk_atr` (distancia entry→stop en ATR), `tp1_rr` y
`entry_vs_price_pct`. El evaluador copia ese vector a las filas de resultado
(prefijo `f_`), y `perf.json` agrega buckets por `probability`, `confidence`,
`signal_quality`, `risk_atr` y `bias_score` para ver qué condiciones tienen edge
(además de la ejecución por activo: TP1/Stop/R medio).

### Feedback al prompt (loop de calibración)

Antes de generar el brief, `modules/performance_feedback.py` resume el
rendimiento real reciente (`eval_results.jsonl`, solo la `eval_version` activa)
y lo inyecta al final del prompt: dirección win/loss/flat con `n` e IC95 de
Wilson, ejecución de niveles, R medio y R por resolución (`bar_interval`), y
calibración sobre el mismo subconjunto. Las conclusiones son **observaciones
empíricas, no reglas duras**: solo se emiten con `n >= 30` y evidencia de
Wilson; las muestras pequeñas se marcan como `MUESTRA INSUFICIENTE` y no se
convierten en reglas fijas. El prompt pide calibrar `probability` según el
rango observado, sin techo automático `+10pp` (`PROMPT_VERSION = v2.0.1`).

- `PERF_FEEDBACK_ENABLED=true|false` (default `true`)
- `PERF_FEEDBACK_DAYS=14` (si hay <50 filas en la ventana usa todo el historial)

### Tests

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Cubren evaluador (horizonte/fill/stop conservador/costos/yields/buckets),
motor determinista, sesiones, logbook/features y feedback. No requieren red.
El workflow de GitHub Actions los corre antes de evaluar y generar el brief.

---


---

## Caché y rendimiento

Backend: `diskcache` con TTL por categoría definidos en `modules/cache.py`:

| Categoría | TTL | Justificación |
|-----------|-----|---------------|
| `yfinance_daily` | 1h | Velas diarias cambian poco intradía |
| `crypto_realtime` | 60s | Ticker, funding actual, OI |
| `crypto_ohlcv` | 5min | OHLCV crypto |
| `cmc_global` | 5min | Dominance, volumen global |
| `fear_greed` | 4h | F&G publica diario |
| `liquidations` | 5min | Proxy de wicks |
| `funding_history` | 30min | Histórico funding 90d |
| `macro_calendar` | 6h | Eventos del día |

Cualquier corrida adicional dentro del TTL es **virtually free** (<1s).
La caché se guarda en `.cache/` (gitignored).

### Limpiar la caché manualmente

```powershell
Remove-Item -Recurse -Force .\.cache
```

---

## Skills de diseño para OpenCode

El proyecto incluye tres skills locales para que OpenCode aplique criterios
consistentes al trabajar sobre la interfaz de los briefs. Están en
`.opencode/skills/` y solo afectan a este repositorio. Tras crear o modificar
un skill, reinicia OpenCode para que lo vuelva a cargar.

| Skill | Cuándo invocarlo | Qué hace |
|-------|------------------|----------|
| `frontend-design` | Crear o modificar HTML, CSS, layout, tarjetas, tablas, gráficos o comportamiento responsive | Implementa cambios visuales en el generador, preservando la jerarquía de datos financieros, accesibilidad y compatibilidad móvil/escritorio. |
| `design-system` | Unificar colores, tipografías, espaciados, badges, tablas o componentes compartidos | Mantiene y extiende los tokens CSS y patrones reutilizables de la plantilla HTML. |
| `frontend-review` | Revisar UI, UX, responsive, accesibilidad o regresiones antes de publicar | Audita la interfaz sin editar por defecto y entrega hallazgos priorizados con rutas, líneas y correcciones recomendadas. |

Ejemplos de invocación:

```text
Usa frontend-design para mejorar la visualización móvil de las tarjetas de activos.
Usa design-system para unificar los estados bullish, bearish y neutral en el HTML.
Usa frontend-review para revisar el brief HTML antes de desplegarlo.
```

La fuente de verdad para cambios visuales es `modules/delivery.py`; los
archivos `output/brief_*.html` son resultados generados y no deben editarse
directamente.

---

## Ejecución automática en la nube (GitHub Actions)

El brief corre solo en GitHub Actions — **no necesitas la PC encendida**.
Workflow: `.github/workflows/market-brief.yml`.

### Programación

Se ejecuta **de lunes a viernes, 30 minutos antes de la apertura de cada
sesión**:

| Sesión | Apertura | Brief (30 min antes) | Zona |
|--------|----------|----------------------|------|
| Asia (Tokio) | 9:00 JST | **8:30 JST** | Asia/Tokyo |
| Londres | 8:00 UK | **7:30 UK** | Europe/London |
| Nueva York | 9:30 ET | **9:00 ET** | America/New_York |

El **timing lo controla un scheduler externo (cron-job.org)**, no el cron de
GitHub Actions (que es poco puntual y retrasaba/descartaba disparos). Hay 3 jobs
en cron-job.org, uno por sesión, cada uno programado en la **zona horaria de su
bolsa** — así el horario de verano (DST) se ajusta solo, sin pares de cron ni
*guard*. Cada job hace un `POST` a la API de GitHub para disparar el workflow
(`workflow_dispatch`):

```
POST https://api.github.com/repos/<owner>/<repo>/actions/workflows/market-brief.yml/dispatches
Headers: Authorization: Bearer <PAT fine-grained, Actions: write>
         Accept: application/vnd.github+json
         X-GitHub-Api-Version: 2022-11-28
Body:    {"ref":"main"}
```

El workflow ya no tiene `schedule:` ni guard: solo `workflow_dispatch`, así que
cada disparo genera y entrega un brief. Si algo falla (Gemini 503 persistente,
geobloqueo, fallo de entrega o de logbook — estos dos últimos devuelven exit
code distinto de 0), un step `if: failure()` avisa por Telegram con el enlace al
run. También puedes dispararlo a mano desde la pestaña **Actions** de GitHub.

### Secrets

En GitHub → **Settings → Secrets and variables → Actions**:

| Secret | Requerido |
|--------|-----------|
| `GEMINI_API_KEY` | Sí (modelo por defecto) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Sí (entrega) |
| `CMC_API_KEY`, `FRED_API_KEY` | Recomendados |
| `FMP_API_KEY`, `CRYPTOPANIC_API_KEY`, `FINNHUB_API_KEY` | Opcionales |
| `GROQ_API_KEY`, `OPENROUTER_API_KEY` | Opcionales (fallbacks externos de IA) |

Variables opcionales del repositorio (**Settings → Secrets and variables →
Actions → Variables**) que el workflow pasa al step de generación, con su
default si no están definidas: `AI_MODEL` (`gemini`), `PROMPT_VERSION`
(`v2.0`), `OPENROUTER_MODEL` (`nvidia/nemotron-3-ultra-550b-a55b:free`) y
`GROQ_MODEL` (`llama-3.3-70b-versatile`). Sin las API keys de Groq/OpenRouter,
la cadena de fallback externo no puede activarse en la nube aunque haya
cuota agotada en Gemini.

`config.py` lee las variables del entorno, así que no hace falta `.env` en la nube.

### Continuidad del logbook

Como el runner es efímero, cada corrida hace `commit` de `output/`
(`calls.jsonl` + sidecars JSON) de vuelta al repo, para que `evaluate_calls.py`
acumule el historial entre ejecuciones. El workflow evalúa primero
(`python evaluate_calls.py --write`, con `continue-on-error` para no bloquear
la entrega) y después genera el brief (`python brief.py --telegram --no-open`),
de modo que el dashboard ya usa las métricas al día. El commit corre con
`if: always()` (aunque el brief falle, eval/logbook se preservan) y hace
`git pull --rebase --autostash` antes del push.

### Ejecución local (opcional, Windows Task Scheduler)

Si prefieres correrlo en tu máquina en vez de (o además de) la nube:

```powershell
# Instalar tarea diaria a 09:05 (default)
powershell -ExecutionPolicy Bypass -File .\install_scheduled_task.ps1 -Telegram

# Variantes: -Both  -NoOpen  |  Cambiar nombre/hora: -TaskName "..." -RunAt "09:05"

# Eliminar
powershell -ExecutionPolicy Bypass -File .\remove_scheduled_task.ps1
```

La tarea se crea con `StartWhenAvailable`, por lo que si el equipo estaba
apagado a las 09:05 Windows la ejecutará en cuanto vuelva.

---

## Troubleshooting

### `ModuleNotFoundError`

Activa el venv o usa el Python directamente:

```powershell
.\venv\Scripts\python.exe brief.py --html
```

### Falta una API key

Revisa `.env`. Se requiere al menos `GEMINI_API_KEY`, `GROQ_API_KEY` u `OPENROUTER_API_KEY`.
Las otras keys (CMC, FMP, CryptoPanic, Finnhub, Telegram) son opcionales
y la sección correspondiente se omite gracefully.

### Gemini devuelve `503 UNAVAILABLE`

Saturación temporal del proveedor. El cliente reintenta 3x con backoff exponencial.
Si el modelo primario (`GEMINI_MODEL`) sigue fallando, se activa la **cadena de
fallback solo-Gemini**: pasa al siguiente modelo de `GEMINI_FALLBACK_MODELS`
(por defecto `gemini-3.5-flash-lite`). Si **toda** la cadena falla en una pasada,
espera ~60s y la repite (2 pasadas). El título, el footer y un banner de
contingencia en el HTML muestran el modelo que **realmente** lo produjo
(ej. "Analizado con Gemini (gemini-3.5-flash-lite)"). Solo si **todos** los
modelos fallan en todas las pasadas se aborta la corrida (en la nube, eso
dispara el aviso de fallo por Telegram).

> Si Gemini falla por cuota (`RESOURCE_EXHAUSTED`) con Google Search activo, el
> cliente reintenta inmediatamente **sin** grounding antes de saltar al modelo
> siguiente de la cadena. El primer fallback es `gemini-3.5-flash` (definido en
> `config.py` y `.env.example`).

Si **toda** la cadena Gemini falla, se activa el fallback externo con
OpenRouter (`OPENROUTER_MODEL`) y después con Groq (`GROQ_MODEL`). Si no hay
keys externas o ambos fallan, se aborta la corrida. Para forzar un proveedor
usa `--model openrouter` o `--model groq`.

### El brief no incluye el bloque JSON estructurado

Verifica que el LLM no haya cortado por límite de tokens. Aumenta `MAX_TOKENS`
o revisa los logs. Si falta el JSON, `brief.py` genera un **fallback sintético**
desde los bias_scores (`build_synthetic_structured`) y lo registra en
`calls.jsonl` con `synthetic=true`; el Markdown y HTML se entregan igual.

### El dashboard de rendimiento no aparece en el HTML

El HTML lee `output/perf.json`, que genera `evaluate_calls.py`. Corre al menos
una vez el evaluador para poblarlo; si el archivo no existe o está corrupto,
el bloque se omite sin romper el resto del informe.

### `evaluate_calls.py` reporta `sin precio`

Algunos tickers (ej. DXY) pueden tardar en yfinance. Reintenta la evaluación;
los precios actuales se obtienen al vuelo en cada corrida.

### COT no encuentra un mercado

La CFTC publica viernes (data del martes). Si corres en lunes-jueves, los datos
son de la semana anterior. Algunos contratos (E-MINI vs MICRO) son filtrados
explícitamente en `modules/cot_report.py`.

### Crypto sin precio/indicadores en la nube (Binance `451`)

GitHub Actions corre en IPs de datacenter que Binance bloquea
(`HTTP 451 restricted location`). Está resuelto automáticamente: precio, OHLCV
multi-TF y derivados caen a **Bybit linear perpetual** y, si falla, a **OKX
USDT Swap** (sin mezclar spot con perp). En local sigue usando Binance. No
requiere configuración; en el log verás `usando fallback perpetuo Bybit -> OKX`
cuando aplique.

### Limpiar cache local

```powershell
Remove-Item -Recurse -Force .\.cache
```

---

## Roadmap

| Estado | Feature |
|--------|---------|
| Hecho | Fase 1: paralelización, caché TTL, liquidaciones, funding régimen, calendario macro, versionado de prompt |
| Hecho | Fase 2: indicadores pandas, bias engine numérico, JSON estructurado, logbook, `evaluate_calls.py` |
| Hecho | Fase 3: options flow Deribit, news sentiment, COT report semanal, A/B prompt testing |
| Hecho | Fase 4: tiers de activos (5 principales fijos + 3 macro + 4 watchlist), FRED (curva + liquidez), VIX term structure, sector rotation, frontend dark minimalista |
| Hecho | Fase 5: despliegue en la nube (GitHub Actions) — 3 corridas/día (Tokio/Londres/NY) disparadas por cron-job.org (DST por zona horaria) + fallbacks de geobloqueo (spot mirror + OKX) |
| Hecho | Fase 6: evaluador v2 (niveles/TP/SL/RR + calibración + write-back), `perf.json`/`eval_results.jsonl`, dashboard de rendimiento en HTML, matriz de correlación, z-score/drawdown/volatilidad, sanitización de contexto, `thinking_config` |
| Hecho | Fase 7: cadena de IA Gemini (fallback entre modelos + 2 pasadas con espera por cuota) |
| Hecho | Fase 8 (P0): medición confiable — evaluador v3 (horizonte fijo, decisión operativa, fill obligatorio, stop conservador, costos, yields en pp), motor determinista, US02Y `2YY=F`, nombres por sesión, evaluación en CI, tests + pytest |
| Hecho | Fase 9 (P1): loop de aprendizaje — features por call, buckets (probability/confidence/quality/risk-ATR/sesgo), ejecución por activo en dashboard, feedback medido al prompt, `call_id`/`session` en el logbook |
| Hecho | Fase 10 (P2 parcial): HTML del brief escapa markup crudo de la IA (anti-XSS + `</script>` en payloads), correlación sobre retornos diarios recientes truncados a 15 (sin alineación por fecha ni ventana 90d; ver `docs/FORMULAS.md`), reuso del historial diario 2y de yfinance (sin doble descarga), volumen diario parcial marcado (`vela_diaria_parcial` + ratio aparte), bias engine con pesos adaptativos por ADX y sin dilución por datos ausentes (F&G solo crypto) |
| Hecho | Fase 11: fallback multi-proveedor OpenRouter/Groq (OpenAI-compatible, `nvidia/nemotron-3-ultra-550b-a55b:free` / `llama-3.3-70b-versatile` / `meta-models/muse-spark-open`, retry y conmutación 403/404) |
| Hecho | Fase 12 (medición): separación estricta por `eval_version` (`perf.json`, feedback, merge/write-back, `--compare` solo lectura) y evaluador v4 (cierre a mercado al horizonte de operaciones llenadas que no tocan stop ni TP) |
| Hecho | Fase 13 (medición): evaluador v5 — clasificación direccional win/loss/flat con banda simétrica (`direction_result`, `move_raw`, `band`) y universos `direction_all` / `direction_filled` (hit rate principal sin `no_fill`) |
| Hecho | Fase 14 (medición): IC Wilson 95 % y aviso `n<30` en métricas direccionales; líneas base (siempre LONG, dirección previa, azar analítico) y panel HTML actualizado con n, intervalo y baselines (`stats_version=1`) |
| Hecho | Fase 15 (datos/medición): evaluador v6 — ventana exacta sin look-ahead, cobertura mínima cripto, historia de perpetuos Binance→Bybit→OKX→yfinance spot marcada y provenance por fila (`history_source`, `instrument_type`, `basis_warning`; snapshot con `instruments`/`sources`) |
| Hecho | Fase 16 (medición): evaluador v7 — orden intravela conservador (stop primero; sin TP1 en la vela de fill) y TP2 solo informativo fuera de la contabilidad |
| Hecho | Fase 17 (medición): evaluador v8 — resolución intravela 15m con fallback 1h/1d, `bar_interval` por fila y ejecución/R desglosados por resolución (`execution.by_bar_interval`) |
| Hecho | Fase 18 (medición): evaluador v9 — `infer_direction` no inventa trades con texto libre (solo `decision` accionable; inferencia por entry/stop solo en legacy explícito) y `levels_valid` único compartido con `decision_engine` (`modules/validation.py`) |
| Hecho | Fase 19 (medición): evaluador v10 — calibración sobre el mismo subconjunto `n` que declaró `probability`; contrato `probability` 0–100 (fracción solo legacy) y `confidence` original conservada en `decision_engine` |
| Hecho | Fase 20 (medición): feedback al prompt sin reglas obligatorias con muestras pequeñas — observaciones empíricas solo con `n>=30` y evidencia de Wilson; IC95 y n visibles; contrato de `probability` y sin techo fijo `+10pp`; `PROMPT_VERSION = v2.0.1` |
| Hecho | Fase 21 (medición): muestra no solapada por activo (`n_calls` vs `n_eff`, Wilson sobre `n_eff`) para calls 4h/24h solapados; `stats_version=2` en `perf.json`, consola y panel HTML |
| Hecho | Fase 22 (medición): estudio offline walk-forward de umbrales fijo vs `k*ATR14` (`scripts/eval_threshold_study.py`, solo lectura, sin cambios en producción) |
| Hecho | Fase 23 (datos/calidad): RSI sin bug de racha pura; indicadores multi-TF solo con velas cerradas (1w/1d/4h/1h/15m); métricas 30d reales y anualización por TF/mercado; L/S y taker Binance ordenados/casteados; fallback de ingesta Bybit→OKX perpetuos; correlación alineada 90d con `n_eff`; CMC `None`; VWAP por sesión; fechas/DST/feriados y sesión fijada al inicio; QC determinista pre-LLM con NO TRADE automático; validación de `price` ±0.5 % vs snapshot; `llm_bias` vs `engine_bias_score` y bandas únicas; versiones de motores en `calls.jsonl` |
| Hecho | Fase 24 (señal/motor, V2a): coherencia de `decision_engine` — `rr_min_ok` (R:R ≥ 2:1); `aggregate` solo vota activos tier P con datos, niveles válidos, R:R ≥ 2 y score ≥ 70; `scoring.total=null` si falta una dimensión; `best_setup` solo si niveles válidos, R:R ≥ 2, score ≥ 85 y scoring completo/total ≥ 85 (si no, `NO TRADE` y frase fija); `DECISION_ENGINE_VERSION=1.2` |
| Hecho | Fase 25 (señal/motor, V2c-1): trazabilidad aditiva del bias — `bias_detail` por activo en `snapshot` y `features` con componentes crudos, pesos efectivos y pre-ADX, faltantes/redistribución, ADX e `is_crypto`; sin cambios de fórmula ni prompt (`BIAS_VERSION=1.1`) |
| Hecho | Fase 26 (señal/motor, V2c-2): estudio offline walk-forward de pesos del bias y cortes ADX (`scripts/bias_weight_study.py`, solo lectura, sin cambios en producción) |
| Hecho | Fase 27 (señal/motor, S1): señal multi-TF 4H/1H/15m de BTC en modo sombra (`modules/shadow_signal.py`, campo aditivo `shadow_signal` en `calls.jsonl`, sin efecto en prompt/decisión/evaluador; `SHADOW_SIGNAL_VERSION=1.0`) |
| Hecho | Fase 28 (señal/motor, S2): estructura SMC/ICT determinista de BTC en modo sombra (`modules/smc_structure.py`, campo aditivo `shadow_structure` en `calls.jsonl`: swings, tendencia, BOS/CHoCH, order block, FVG y sweeps; sin efecto en prompt/decisión/evaluador; `SMC_STRUCTURE_VERSION=1.0`) |
| Hecho | Fase 29 (señal/motor, V2c-3): contexto de bias para el LLM con pesos efectivos, pesos pre-ADX, faltantes/redistribución, `ADX14` e `is_crypto` en `format_data_context`; dicts legacy sin trazabilidad mantienen la línea compacta; `PROMPT_VERSION = v2.0.2` |
| Pendiente | Alertas intradía (re-runs cada 30 min con bias score delta > threshold) |
| Pendiente | Análisis de cohortes por modelo IA (hit rate por proveedor/modelo en el dashboard) |

---

## Limitaciones conocidas

- `--no-search` afecta a Gemini (desactiva Google Search Grounding).
- El fallback Groq respeta el TPM del plan contratado: en Free/Developer,
  `openai/gpt-oss-120b` limita a 8K TPM y un prompt largo puede devolver
  `HTTP 413 Request too large`. Muse Spark Open requiere acceso Enterprise.
- OpenRouter con modelos `:free` tiene límites de requests por minuto/día.
  Si se agota la cuota, el fallback pasa a Groq (si hay `GROQ_API_KEY`).
- `thinking_config.thinking_budget=0` sólo aplica a modelos Gemini Flash/Lite/Flex
  soportados por el SDK; si el SDK no expone `ThinkingConfig`, se continúa sin él.
- La validación de niveles del evaluador requiere historia: BTC/ETH/SOL/XRP
  (Binance Futures perp → Bybit linear perp → OKX USDT Swap → yfinance spot) y
  SP500/NASDAQ/GOLD/OIL/DXY/VIX/SILVER/BRENT/DOW (yfinance 15m/1h); US10Y/US02Y
  usan velas diarias (`2YY=F`). La cobertura mínima de 85 % solo se exige a
  cripto 24/7; en tradicionales los huecos por sesión/festivo no se penalizan
  (pendiente calendario). yfinance limita 15m/5m a ~60 días: llamadas más
  antiguas usan `1h` (queda en `bar_interval`, y el R se desglosa por
  resolución). Si historia y snapshot mezclan spot/perp se marca
  `basis_warning` y se excluye el R de niveles. yfinance puede limitar el
  intradía en rangos muy antiguos (`--horizon` acota la ventana).
- La calibración del dashboard usa la `probability` declarada por el LLM
  (contrato 0–100; `0<p<=1` solo se acepta como fracción en legacy v1, en v2 se
  descarta por ambigua) y calcula `actual` sobre el mismo subconjunto de filas
  que la declararon; si el modelo no la emite, no se calcula (no usa
  `confidence`).
- El conversor Markdown→HTML es propio (sin dependencias). Soporta lo esencial
  (headers, bold, italic, listas, tablas, code blocks, blockquotes). Cualquier
  HTML crudo que emita la IA se **escapa** (se muestra literal): solo el
  Markdown se convierte a markup, y los payloads JSON del dashboard neutralizan
  `</script>` (anti-XSS).
- Las liquidaciones son **proxy** (wicks 1h) — ningún exchange expone
  liquidaciones agregadas vía REST público gratuito. En local usa velas de
  Binance; en la nube, de OKX. Para data real se requeriría WebSocket
  `@forceOrder` o un proveedor pago tipo Coinglass.
- En la nube los datos de precio/OHLCV/derivados provienen de **Bybit linear
  perp** y, si falla, de **OKX USDT Swap**, porque Binance geobloquea las IPs de
  GitHub Actions. El L/S de OKX es un ratio de cuentas agregado, sin el
  desglose top-trader account/position que da Binance (el bias engine no lo usa).
- COT se publica solo viernes. En lunes-jueves los datos son de la semana anterior.
- News sentiment requiere keys de CryptoPanic y Finnhub para habilitarse;
  sin ellas, esa sección queda vacía y el LLM cae al web grounding de Gemini.
