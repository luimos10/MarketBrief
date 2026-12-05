# AGENTS.md — Market Brief Engine

Instrucciones para agentes de código (y para humanos) que modifiquen este repo.
El `README.md` explica qué hace el sistema; este archivo define **cómo cambiarlo**.

Si el código contradice este archivo o el `README.md`, avisa **antes** de decidir
cuál es el correcto.

---

## 1. Proyecto en breve

Motor de briefing pre-market en Python: recolecta datos multi-asset, calcula
indicadores y bias scores deterministas, genera el informe con un LLM, lo
entrega (Markdown, HTML, Telegram) y registra cada call para medir su hit rate.

Corre en GitHub Actions de lunes a viernes, antes de Tokio, Londres y Nueva York,
disparado por cron-job.org (`workflow_dispatch` sobre `main`). Es un sistema en
producción: un error en `main` puede dejarlo sin brief.

### Prioridades, en orden

1. **Datos y mediciones correctos.**
2. **Que el brief llegue siempre**, aunque falle una fuente o un modelo.
3. **Código simple y fácil de cambiar.**
4. **Velocidad y costo** (tokens, cuota de APIs).

---

## 2. Comandos (Windows, PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

.\venv\Scripts\python.exe -m pytest -q                      # check obligatorio, sin red
.\venv\Scripts\python.exe brief.py --html --no-open         # corrida real (pedir permiso)
.\venv\Scripts\python.exe evaluate_calls.py                 # evaluación sin write-back
```

### Efectos secundarios

- `brief.py` consume cuota de APIs y agrega una entrada a `output/calls.jsonl`.
  Una corrida de prueba contamina las métricas: **no ejecutarlo sin permiso** y
  **no commitear lo que genere**.
- `brief.py` sin flags entrega según `DELIVERY_METHOD`. No usar `--telegram` ni
  `--both` salvo que se pida.
- `evaluate_calls.py` sin `--write` igualmente regenera `output/perf.json` y
  `output/eval_results.jsonl`. `--write` además modifica `calls.jsonl`.

---

## 3. Flujo de trabajo obligatorio

1. **Entender:** leer los módulos afectados y sus tests antes de editar.
2. **Planear:** si el cambio toca más de 2 módulos, un esquema de datos, el
   evaluador o el workflow, proponer el plan y esperar aprobación.
3. **Rama:** partir de `main` actualizado: `feat/…`, `fix/…`, `refactor/…`,
   `chore/…`. **Nunca trabajar en `main`.**
4. **Cambiar:** un objetivo por PR. No mezclar refactor con cambios de
   comportamiento.
5. **Verificar:** `pytest -q` en verde. Todo bug corregido lleva un test que lo
   habría detectado.
6. **PR:** solo cuando **luimos** lo pida. Incluir qué cambia, por qué, cómo se
   probó, riesgos y cómo revertir.
7. **CI en verde → luimos hace el merge.**

### Prohibido sin permiso explícito

Abrir PRs, hacer push o merge a `main`, force-push, disparar el workflow o
enviar mensajes reales (Telegram).

El commit de `output/` que hace el workflow es parte del sistema; no replicarlo
a mano.

---

## 4. Dónde va cada cambio

| Si el cambio es sobre… | Va en… |
|------------------------|--------|
| CLI y orquestación (sin lógica de negocio) | `brief.py` |
| Variables, símbolos, rutas, zona horaria | `config.py` |
| Fuentes de datos | `modules/data_fetcher.py`, `options_flow.py`, `news_sentiment.py`, `cot_report.py` |
| TTL y caché | `modules/cache.py` |
| Indicadores y bias | `modules/indicators.py`, `bias_engine.py` |
| rr, ev_r, aggregate, decision | `modules/decision_engine.py` |
| Contexto del LLM | `modules/prompt_builder.py` y el `Prompt Maestro` |
| Modelos, reintentos, fallback | `modules/brief_generator.py` |
| Esquema JSON y logbook | `modules/logbook.py` |
| Medición de resultados | `modules/evaluator.py`, `performance_feedback.py` |
| HTML, dashboard, Telegram | `modules/delivery.py` |
| Sesiones y nombres de archivo | `modules/session.py` |
| CI en PR | `.github/workflows/ci.yml` |
| CI en producción | `.github/workflows/market-brief.yml` |

---

## 5. Invariantes (no romper)

### Datos y cálculo

- **El LLM interpreta; Python calcula.** Indicadores, scores y métricas nunca
  dependen del modelo. Los niveles que proponga se validan en
  `decision_engine.py`.
- Un dato ausente es `None`, nunca `0` ni un valor inventado. Mantener la
  sanitización (`_sanitize_node`) y la redistribución de pesos del bias engine.
- Yields en **puntos porcentuales**. No mezclar tickers de escalas distintas
  (`^IRX` vs `2YY=F`).
- Fechas con zona horaria (`zoneinfo`); no sumar offsets a mano.

### Logbook y evaluación

- `output/calls.jsonl` es **append-only**: no borrar, reordenar ni editar a
  mano. La única reescritura permitida es el write-back del evaluador.
- Se deben seguir leyendo los esquemas v1.3, v1.4 y v2.0.
- El evaluador no usa información posterior al horizonte. Mantener fill
  obligatorio, stop primero en empate y costos restados.
- Cambiar reglas de evaluación rompe la comparabilidad del hit rate: pedir
  aprobación y documentar desde qué fecha rige.

### Prompt

- Todo cambio de contenido del Prompt Maestro sube `PROMPT_VERSION`.
- Cambiar el contrato JSON sube además `PROMPT_SCHEMA_VERSION` y obliga a
  revisar `prompt`, `logbook.py`, `decision_engine.py`, `evaluator.py`,
  `delivery.py` y tests.
- No relajar las reglas de riesgo (máximo 2% del capital por operación,
  R:R mínimo 2:1) sin que luimos lo pida.

### Resiliencia y seguridad

- Una fuente caída omite su sección y deja un log; no aborta el brief.
- Toda llamada de red tiene timeout y reintentos acotados.
- Conservar los fallbacks por geobloqueo de Binance y la cadena de modelos.
- **Nunca** imprimir, loguear ni commitear `.env`, API keys, tokens o chat IDs.
- El texto de la IA y de las noticias es no confiable: mantener el escape de
  HTML.

---

## 6. Recetas para crecer

### Nueva fuente de datos

1. Fetcher aislado con `@cached("categoria")`, timeout y `None` ante fallo.
2. Registrar el TTL en `cache.py` y la tarea en `collect_all_data`.
3. Confirmar que responda desde GitHub Actions, no solo en local.
4. Pasarla al prompt solo si aporta a una decisión del brief.
5. Variable nueva: `config.py`, `.env.example`, `README`, `secrets` y `env:`
   del workflow.
6. Tests con respuestas simuladas: éxito, vacío y error.

### Nuevo activo

Símbolo y tier en `config.py`; revisar indicadores, bias, esquema,
`ASSET_EVAL_CONFIG` (umbral y costo), historial de precios del evaluador,
dashboard y tests. Si obliga a editar listas repetidas, proponer un registro
único de activos.

### Nuevo proveedor LLM

Misma interfaz y manejo de errores que los actuales; el título y el logbook
deben registrar el modelo que realmente respondió.

### Cambio visual

Editar `modules/delivery.py`, **nunca** `output/*.html`. En OpenCode, usar los
skills `frontend-design`, `design-system` y `frontend-review`
(`.opencode/skills/`).

---

## 7. Estándares de código

- Type hints y docstring breve en funciones nuevas o modificadas.
- Lógica pura separada de la red y del disco, para poder testearla.
- `logging` en vez de `print` (salvo la salida de la CLI). Sin `except: pass`.
- Umbrales y pesos como constantes con nombre, sin números mágicos.
- Preferir la biblioteca estándar. Una dependencia nueva se justifica y se
  anota en `requirements.txt`.
- No reescribir módulos completos si basta un cambio localizado.

---

## 8. Eficiencia

- Medir antes de optimizar: duración por etapa, tamaño del prompt, tokens,
  fallbacks.
- Reusar datos ya descargados; no repetir llamadas dentro de una corrida.
- Al prompt van datos resumidos, no series crudas. Avisar si un cambio aumenta
  de forma notable su tamaño.
- No agregar paralelismo, colas ni base de datos sin un problema medido.

---

## 9. Definición de terminado

- [ ] Cumple lo pedido y nada más.
- [ ] `pytest -q` en verde, con tests nuevos si cambió el comportamiento.
- [ ] El diff no incluye secretos ni archivos de `output/`.
- [ ] `README`, `.env.example` y workflow actualizados si corresponde.
- [ ] Reporte final: qué cambió, qué se probó, qué no se probó y riesgos.

---

## 10. Deuda conocida (verificar contra el código)

Una a la vez, cada una en su PR y solo cuando luimos la pida.

| Ítem | Detalle |
|------|---------|
| CI en PR | El workflow de producción solo usa `workflow_dispatch`, así que los tests corren recién en producción. `.github/workflows/ci.yml` ya existe con `on: pull_request` que ejecuta `pytest` sin secretos. |
| Fallback Gemini | Unificado: `config.py`, `.env.example` y `README.md` usan `gemini-3.5-flash` como primer fallback de la cadena Gemini. |
| Tiers | El esquema JSON acepta `P/M/W/E`. `config.py` define P, M y W. El tier E requiere agregar el símbolo a `config.py` antes de usarse. |

---

## 11. Resumen de mejoras recientes (últimos cambios de código)

Los commits con `[skip ci` son corridas automáticas de `output/` (logbook) y
no cuentan como cambios de código. Los últimos cambios reales son:

| Commit | Fecha | Qué cambió |
|--------|-------|------------|
| `c1b32fd` | 2026-11-04 | feat: integrar OpenRouter y modelo Nemotron 3 Ultra |
| `50e114e` | 2026-11-04 | feat: fallback Groq multi-proveedor y modelo configurable |
| `4a931f4` | 2026-11-04 | docs: documentar Groq y configuración de modelos de IA |

### Qué ha mejorado

1. **Fallback multi-proveedor de IA:** Gemini → OpenRouter → Groq. El brief
   nunca se queda sin proveedor si al menos uno tiene key.
2. **Modelo configurable:** por `AI_MODEL` en `.env` o `--model` en la CLI.
3. **Más cobertura de tests:** `tests/test_brief_generator.py` cubre fallbacks
   entre proveedores, selección de modelos y reparación de JSON truncado.
4. **Tolerancia al truncamiento de salida:** `_repair_md_json_and_cierre()` en
   `brief.py` cierra bloques ```json sin cerrar y asegura las secciones 13 y 14
   del Prompt Maestro v2.0.

---

## 12. Prompt activo

La app trabaja con un **solo** prompt:

```
Prompt Maestro — Daily Market Intelligence & Trading Opportunities.md   (v2.0)
```

No hay rotación A/B, no hay templates legacy (`prompt_template.txt`,
`prompt_template_v2.txt` y el v1.5 fueron eliminados). Cada corrida usa
siempre el mismo prompt v2.0. Para cambiarlo, editar ese archivo, subir
`PROMPT_VERSION` y documentar en el `Roadmap` del `README.md`.
