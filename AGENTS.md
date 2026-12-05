# AGENTS.md — Market Brief Engine

Sistema de trabajo ordenado para este proyecto. Úsalo como referencia cada vez que vayas a tocar código, abrir un PR o desplegar. Objetivo: avanzar rápido **sin romper el brief, el logbook ni el dashboard de rendimiento**.

---

## 1. Resumen de mejoras (últimos cambios de código)

Los commits con `[skip ci` son corridas automáticas de `output/` (logbook) y **no** cuentan como cambios de código. Los últimos cambios reales de funcionalidad son:

| Commit | Fecha | Qué cambió |
|--------|-------|------------|
| `c1b32fd` | 2026-11-04 | **feat: integrar OpenRouter y modelo Nemotron 3 Ultra** — `modules/brief_generator.py`, `config.py`, `.env.example`, `brief.py`, `README.md` + tests |
| `50e114e` | 2026-11-04 | **feat: fallback Groq multi-proveedor y modelo configurable** — cadena externa OpenAI-compatible, `--model` en CLI, `AI_MODEL`, `OPENROUTER_MODEL`, `GROQ_MODEL` |
| `4a931f4` | 2026-11-04 | **docs: documentar Groq y configuración de modelos de IA** — README (sección IA, fallbacks, límites de tokens) |

### Qué ha mejorado desde esos cambios

1. **Fallback multi-proveedor de IA.** Ya no depende solo de Gemini. La cadena es:
   - Primario: **Gemini** (cadena interna de modelos + 2 pasadas con ~60s de espera por cuota).
   - Si toda la cadena Gemini falla: **OpenRouter** (`nvidia/nemotron-3-ultra-550b-a55b:free`, 1M de contexto).
   - Si OpenRouter falla o no hay key: **Groq** (`llama-3.3-70b-versatile`, `muse-spark-open`, `gpt-oss-120b` con conmutación automática 403/404).
   - El título, el footer y el banner de contingencia del HTML muestran el modelo que **realmente** generó el brief.

2. **Modelo configurable.** Se elige por `AI_MODEL` en `.env` y se sobrescribe con `brief.py --model {gemini,groq,openrouter}`. `OPENROUTER_MODEL` y `GROQ_MODEL` son sobrescribibles por variable de entorno.

3. **Más cobertura de tests.** `tests/test_brief_generator.py` cubre fallbacks entre proveedores, selección de modelos y reparación de JSON truncado.

4. **Tolerancia al truncamiento de salida.** `_repair_md_json_and_cierre()` en `brief.py` cierra bloques ```json sin cerrar y añade las secciones 13 (conclusión) y 14 (reglas de calidad) del Prompt Maestro v2.0 cuando el LLM se queda sin tokens.

---

## 2. Stack tecnológico (fuente de verdad para reglas)

| Capa | Tecnología | Notas |
|------|-----------|-------|
| Lenguaje | **Python 3.12** | `venv` obligatorio |
| Orquestador | `brief.py` | CLI entry point, 4 pasos: datos → prompt → IA → entrega |
| Módulos | `modules/*.py` | 11 módulos: caché, fetchers, indicadores, bias, prompt, IA, entrega, evaluador, motor de decisión, logbook, feedback, sesiones |
| IA | `google-genai` (Gemini) + OpenAI-compatible (OpenRouter, Groq) | `httpx`, `requests` |
| Datos mercado | `yfinance`, `ccxt` (Binance / OKX fallback en la nube) | 11 fetchers en paralelo (`ThreadPoolExecutor(max_workers=8)`) |
| Cálculo | `pandas`, `numpy` | EMA/RSI/MACD/ATR/BB/ADX, z-score, drawdown, volatilidad 30d |
| Caché | `diskcache` (TTL por categoría, `.cache/` gitignored) | yfinance 1h, crypto 60s, macro 6h, etc. |
| Tests | `pytest` (11 archivos, **sin red**) | CI corre antes del brief; no requiere API keys |
| Delivery | HTML (parser propio, sin dependencias), Telegram, Markdown | `output/brief_*.html` es **generado, no editar a mano** |
| Logbook | `output/calls.jsonl`, `perf.json`, `eval_results.jsonl`, sidecars JSON | Append-only; se commitea en la nube para acumular historial |
| CI | **GitHub Actions** (`workflow_dispatch`, disparado por cron-job.org externo) | 3 corridas/día (Tokio, Londres, NY) 30 min antes de apertura, zona horaria de cada bolsa → DST automático |
| Variables | `.env` (local, no commit) / Secrets de GitHub (nube) | `.env.example` es la plantilla |

---

## 3. Estructura del proyecto (resumen)

```
MarketBrief/
├── brief.py                  # Orquestador principal (CLI)
├── config.py                 # Variables, símbolos, paths, timezone (lee .env)
├── evaluate_calls.py         # CLI del evaluador v3 (decisión + niveles + R)
├── prompt_template.txt       # Template legacy v1 (A/B)
├── prompt_template_v2.txt    # Template legacy v2 (deprecado)
├── Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md   # Default v2.0
├── Prompt Maestro — Institutional Pre-Market Trading Intelligence Engine.md # Legacy v1.5 (rollback/A-B)
├── requirements.txt          # Dependencias con versión
├── install_scheduled_task.ps1   # Tarea programada Windows (opcional)
├── remove_scheduled_task.ps1
├── run_brief.bat             # Launcher HTML
├── run_brief_telegram.bat    # Launcher Telegram
├── modules/
│   ├── cache.py              # diskcache TTL + decorador @cached
│   ├── data_fetcher.py       # 11 fetchers + collect_all_data (paralelo x8)
│   ├── indicators.py         # EMA, RSI, MACD, ATR, BB%, ADX, z/dd/vol
│   ├── bias_engine.py        # Score -100..+100 con desglose por componente
│   ├── options_flow.py       # Deribit BTC: PC ratio, max pain, pin day
│   ├── news_sentiment.py     # CryptoPanic + Finnhub
│   ├── cot_report.py         # CFTC Socrata (viernes)
│   ├── prompt_builder.py     # Contexto sanitizado + esquema JSON
│   ├── brief_generator.py    # Gemini + fallback OpenRouter/Groq
│   ├── delivery.py           # MD→HTML, dashboard, Telegram (fuente de verdad UI)
│   ├── evaluator.py          # Eval v3: horizonte fijo, fill, stop conservador, costos
│   ├── decision_engine.py    # Motor determinista: rr/ev_r/aggregate/decision
│   ├── performance_feedback.py # Feedback medido → prompt (calibración LLM)
│   ├── session.py            # Tokio/Londres/NY + nombres por sesión
│   └── logbook.py            # JSON normalizado + sidecar + calls.jsonl + features
├── tests/                    # pytest (lógica sin red, 11 archivos)
├── conftest.py               # sys.path raíz para pytest
├── output/                   # Generado: briefs, JSON, calls.jsonl, perf.json (NO editar a mano)
├── logs/                     # Logs por corrida (NO editar a mano)
├── docs/                     # Notas puntuales
├── .cache/                   # diskcache local (gitignored)
├── .env                      # API keys locales (gitignored, NO subir)
├── .env.example              # Plantilla de variables (SÍ subir)
└── .github/workflows/market-brief.yml   # CI en GitHub Actions
```

---

## 4. Reglas de trabajo (para no romper nada)

### 4.1 Antes de tocar cualquier archivo

1. **Lee primero.** Lee `README.md`, el módulo que vas a modificar y el test correspondiente en `tests/`.
2. **Verifica el estado limpio.** `git status` debe mostrar solo lo que tú vas a tocar. No dejes cambios sueltos de otras sesiones.
3. **Ejecuta los tests de referencia.** `python -m pytest -q` debe pasar en verde antes de empezar.
4. **Crea una rama desde `main`.** Nunca trabajes directamente sobre `main`.
   ```powershell
   git checkout -b feat/descripcion-corta
   ```
5. **Nunca edites `output/` ni `logs/` directamente.** Son artefactos generados. Si necesitas corregir datos de un brief, corrige el código que los genera y vuelve a correr.

### 4.2 Durante el cambio

| Regla | Por qué |
|-------|---------|
| **Un cambio = un commit atómico** | Facilita revertir si algo rompe el evaluador o el brief. |
| **No mezcles refactor con feature** | Si refactorizas `indicators.py`, hazlo en un commit aparte de agregar un indicador nuevo. |
| **Sin red en tests** | Los tests de `tests/` no hacen llamadas reales a APIs. Si agregas un fetcher, mockea la red. |
| **Cambios en `modules/delivery.py`** → usa `frontend-review` | La UI del brief HTML se genera ahí. No edites `output/brief_*.html` a mano. |
| **Cambios en prompt templates** | Bump `PROMPT_VERSION` en `.env`/`config.py` y documenta en el `Roadmap` de `README.md`. |
| **Nueva dependencia** | Agrégala a `requirements.txt` con versión fijada (ej. `pandas>=2.0.0`). |
| **Nueva variable de entorno** | Agrégala a `.env.example`, léela en `config.py` con `os.getenv` y default vacío. |
| **No subas `.env`** | Está en `.gitignore`. Solo `.env.example` va al repo. |

### 4.3 Antes de commitear / push (checklist obligatorio)

- [ ] `python -m pytest -q` → **0 fallos**.
- [ ] Si tocaste generación/entrega: `python .\venv\Scripts\python.exe brief.py --html --no-open` corre sin errores y genera `output/brief_*.html`.
- [ ] Si tocaste `logbook.py`, `evaluator.py` o `decision_engine.py`: `python .\venv\Scripts\python.exe evaluate_calls.py` no rompe.
- [ ] `git diff` no incluye: `.env`, `.cache/`, `__pycache__/`, `.pytest_cache/`, `output/*.html` generados, `logs/`.
- [ ] Mensaje de commit convencional: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.
  - Ejemplos: `feat: agregar fetcher de funding OKX`, `fix: cerrar bloque JSON truncado en brief.py`, `docs: actualizar roadmap Fase 11`.

### 4.4 Después del push

1. El workflow de GitHub Actions corre: **tests → evaluador → brief → commit del logbook**.
2. Revisa la pestaña **Actions** de GitHub. Si falla algo, el step `Notify on failure` avisa por Telegram (si configuraste los secrets).
3. El commit del logbook lleva `[skip ci]` para no crear un bucle infinito de disparos.

---

## 5. CI — GitHub Actions (flujo de trabajo)

Archivo: `.github/workflows/market-brief.yml`

### Disparo
- `workflow_dispatch` únicamente (no hay `schedule:` de GitHub porque es poco puntual).
- El timing lo controla un **scheduler externo (cron-job.org)**: 3 jobs, uno por sesión (Tokio 8:30 JST, Londres 7:30 UK, NY 9:00 ET), cada uno en la zona horaria de su bolsa → el DST se ajusta solo.
- Cada job hace `POST` a la API de GitHub para disparar el workflow en `main`.
- También puedes dispararlo a mano desde la pestaña **Actions** de GitHub.

### Job `brief` (ubuntu-latest, Python 3.12, timeout 30 min)

| Paso | Qué hace | Si falla |
|------|----------|----------|
| `actions/checkout@v4` | Clona el repo | — |
| `actions/setup-python@v5` | Python 3.12 + caché de pip | — |
| `Install dependencies` | `pip install -r requirements.txt` (reintenta 1x tras 10s) | Fallo del job |
| `Run tests` | `python -m pytest -q` (sin red) | Fallo del job |
| `Evaluate pending calls` | `python evaluate_calls.py --write` (actualiza `perf.json`, `eval_results.jsonl`, write-back a `calls.jsonl`) | `continue-on-error: true` (no bloquea la entrega) |
| `Generate & deliver brief` | `python brief.py --telegram --no-open` (con secrets de IA y Telegram) | Fallo del job |
| `Commit logbook` | `git add output/` → commit `[skip ci]` → pull rebase → push | `if: always()` (se ejecuta aunque el brief falle) |
| `Notify on failure` | Mensaje de Telegram con enlace al run | Solo si `failure()` |

### Secrets requeridos en GitHub (Settings → Secrets and variables → Actions)

| Secret | Requerido | Para qué |
|--------|-----------|----------|
| `GEMINI_API_KEY` | Sí | Proveedor de IA primario |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Sí | Entrega y avisos de fallo |
| `CMC_API_KEY`, `FRED_API_KEY` | Recomendados | Datos crypto y curva yield FRED |
| `FMP_API_KEY`, `CRYPTOPANIC_API_KEY`, `FINNHUB_API_KEY` | Opcionales | Calendario macro y news |

> `config.py` lee las variables del entorno, así que en la nube **no hace falta `.env`**.

### Continuidad del logbook
El runner de GitHub Actions es efímero. Cada corrida hace `commit` de `output/` (`calls.jsonl` + sidecars JSON + `perf.json`) de vuelta al repo, para que `evaluate_calls.py` acumule el historial entre ejecuciones.

---

## 6. Comandos útiles (PowerShell, con venv activado)

```powershell
# Activar entorno
.\venv\Scripts\Activate.ps1

# Instalar dependencias
pip install -r requirements.txt

# Correr brief local (HTML, sin abrir navegador)
.\venv\Scripts\python.exe brief.py --html --no-open

# Enviar por Telegram
.\venv\Scripts\python.exe brief.py --telegram

# Forzar proveedor de IA (prueba manual)
.\venv\Scripts\python.exe brief.py --model openrouter
.\venv\Scripts\python.exe brief.py --model groq

# Sin web search (Gemini)
.\venv\Scripts\python.exe brief.py --no-search

# Tests
.\venv\Scripts\python.exe -m pytest -q

# Evaluador (write-back al logbook)
.\venv\Scripts\python.exe evaluate_calls.py --write
.\venv\Scripts\python.exe evaluate_calls.py --last 7 --horizon 48

# Limpiar caché local si hay datos raros
Remove-Item -Recurse -Force .\.cache

# Estado de git antes de commitear
git status
git diff --stat
```

---

## 7. Checklist de cambio seguro (copiar y pegar en tu commit)

```
Cambio seguro - Market Brief
- [ ] Rama creada desde main
- [ ] pytest -q en verde (0 fallos)
- [ ] brief.py --html --no-open genera sin errores (si tocó generación/entrega)
- [ ] evaluate_calls.py no rompe (si tocó logbook/evaluator/decision_engine)
- [ ] git diff no incluye .env, .cache/, output/*.html, logs/
- [ ] Commit convencional: feat:/fix:/docs:/refactor:/test:/chore:
- [ ] PROMPT_VERSION bumped si se modificó el template (y documentado en README)
- [ ] Nueva dependencia añadida a requirements.txt con versión
- [ ] Nueva variable de entorno añadida a .env.example y config.py
```

---

## 8. Qué NO hacer (reglas de oro)

1. **No edites `output/brief_*.html` directamente.** Se regenera en cada corrida. Los cambios visuales van en `modules/delivery.py`.
2. **No subas `.env`.** Contiene API keys. Solo `.env.example` va al repo.
3. **No agregues `schedule:` al workflow.** El timing es externo (cron-job.org) y por zona horaria de cada bolsa.
4. **No hagas commit directamente sobre `main`.** Usa ramas y revisa el diff antes de mergear.
5. **No ignores un test rojo.** Si `pytest` falla, detente y arregla antes de seguir.

---

### ¿Necesitas ayuda visual en el brief HTML?

El proyecto tiene tres skills locales en `.opencode/skills/`:
- `frontend-design` — crear/modificar HTML, CSS, layout, tarjetas, tablas, gráficos.
- `design-system` — unificar colores, tipografías, espaciados, badges.
- `frontend-review` — auditar UI/UX/accesibilidad antes de publicar.

Invócalos antes de tocar `modules/delivery.py`.
