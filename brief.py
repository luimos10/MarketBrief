"""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║              📊  MARKET BRIEF ENGINE  v1.0                   ║
║                                                              ║
║   Briefing pre-market institucional automatizado             ║
║   BTC · Gold · Silver · S&P 500 · NASDAQ · Oil              ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝

Uso:
    python brief.py              → Genera brief con método de entrega por defecto
    python brief.py --html       → Genera y abre en navegador
    python brief.py --html --no-open
                                 → Genera HTML sin abrir navegador
    python brief.py --telegram   → Genera y envía por Telegram
    python brief.py --both       → Ambos
"""

import sys
import os
import logging
import argparse
from datetime import datetime, timezone

# ═══════════════════════════════════════════════════════
# SETUP DE LOGGING
# ═══════════════════════════════════════════════════════


def setup_logging():
    """Configura logging a consola y archivo."""
    from config import LOGS_DIR
    os.makedirs(LOGS_DIR, exist_ok=True)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    log_file = os.path.join(
        LOGS_DIR,
        f"brief_{datetime.now(timezone.utc).strftime('%Y-%m-%d_%H%M%S')}Z.log"
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(levelname)-7s │ %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    return logging.getLogger("MarketBrief")


# ═══════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════


EXIT_OK = 0
EXIT_DELIVERY_ERROR = 2
EXIT_LOGBOOK_ERROR = 3


def _load_perf(output_dir: str) -> dict | None:
    """Carga output/perf.json (generado por evaluate_calls.py) para el dashboard."""
    import json
    path = os.path.join(output_dir, "perf.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def delivery_failures(method: str, results: dict) -> list[str]:
    """Devuelve los motivos por los que falló el canal de entrega solicitado."""
    failures: list[str] = []
    if method not in ("html", "telegram", "both"):
        return [f"método de entrega desconocido: {method}"]
    if method in ("html", "telegram", "both") and not results.get("html"):
        failures.append("html no generado")
    if method in ("telegram", "both") and results.get("telegram") != "enviado":
        failures.append(
            f"telegram={results.get('telegram', 'sin resultado')}"
        )
    return failures


def main():
    # Parsear argumentos
    parser = argparse.ArgumentParser(description="📊 Market Brief Engine")
    parser.add_argument("--html", action="store_true",
                        help="Abrir brief en navegador")
    parser.add_argument("--telegram", action="store_true",
                        help="Enviar por Telegram")
    parser.add_argument("--both", action="store_true", help="HTML + Telegram")
    parser.add_argument("--no-search", action="store_true",
                        help="Desactivar web search de Gemini")
    parser.add_argument("--no-open", action="store_true",
                        help="No abrir el HTML en el navegador")
    parser.add_argument(
        "--model",
        choices=["gemini", "groq", "openrouter"],
        help="Proveedor de IA a usar (gemini, groq u openrouter)",
    )
    args = parser.parse_args()

    # Instante fijo de la corrida: sesión, fechas, sidecar, logbook y entrega
    # usan el mismo reloj aunque la corrida cruce medianoche/DST.
    run_utc = datetime.now(timezone.utc)

    # Setup
    logger = setup_logging()

    logger.info("╔══════════════════════════════════════════════╗")
    logger.info("║        📊  MARKET BRIEF ENGINE  v1.0         ║")
    logger.info("╚══════════════════════════════════════════════╝")
    logger.info("")

    # Importar config
    import config

    # Determinar método de entrega
    if args.both:
        delivery_method = "both"
    elif args.telegram:
        delivery_method = "telegram"
    elif args.html:
        delivery_method = "html"
    else:
        delivery_method = config.DELIVERY_METHOD

    logger.info(f"Método de entrega: {delivery_method.upper()}")
    logger.info("")

    # ── PASO 1: Recolectar datos ──
    logger.info("━━━ PASO 1/4: Recolectando datos de mercado ━━━")
    from modules.data_fetcher import collect_all_data

    try:
        market_data = collect_all_data()
    except Exception as e:
        logger.error(f"✗ Error recolectando datos: {e}")
        logger.info("Continuando con datos parciales...")
        market_data = {
            "timestamp": run_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "traditional_markets": {},
            "crypto_derivatives": {},
            "fear_greed_index": {"value": "N/A"},
            "correlation_data": {},
        }

    # ── PASO 2: Construir prompt (con A/B rotation opcional) ──
    logger.info("")
    logger.info("━━━ PASO 2/4: Construyendo prompt ━━━")
    from modules.prompt_builder import load_prompt_template, build_full_prompt, get_system_prompt

    chosen_template_path = config.PROMPT_FILE
    chosen_version = getattr(config, "PROMPT_VERSION", "v2.0")

    logger.info(f"Template: {os.path.basename(chosen_template_path)} "
                f"(versión {chosen_version})")
    prompt_template = load_prompt_template(chosen_template_path)

    # ── Feedback de rendimiento medido (calibración del LLM) ──
    perf_feedback = ""
    feedback_enabled = os.getenv(
        "PERF_FEEDBACK_ENABLED", "true").lower() in ("1", "true", "yes", "on")
    if feedback_enabled:
        try:
            from modules.performance_feedback import build_feedback_block
            perf_feedback = build_feedback_block(
                config.OUTPUT_DIR,
                days=int(os.getenv("PERF_FEEDBACK_DAYS", "14")),
            )
            if perf_feedback:
                logger.info(
                    f"Feedback de rendimiento inyectado "
                    f"({len(perf_feedback)} caracteres)")
            else:
                logger.info("Sin historial evaluado — feedback omitido")
        except Exception as e:
            logger.warning(f"No se pudo construir el feedback de rendimiento: {e}")

    full_prompt = build_full_prompt(
        market_data, prompt_template, chosen_template_path,
        feedback=perf_feedback, now_utc=run_utc)
    system_prompt = get_system_prompt(chosen_template_path)

    logger.info(f"Prompt construido ({len(full_prompt)} caracteres)")

    # ── Validar modelo de IA ──
    ai_model = os.getenv("AI_MODEL", "gemini").lower()
    if ai_model not in ("gemini", "groq", "openrouter"):
        logger.error(
            f"✗ AI_MODEL inválido: {ai_model}. "
            "Solo se soporta 'gemini', 'groq' u 'openrouter'.")
        sys.exit(1)

    forced_provider = args.model or (
        ai_model if ai_model in ("groq", "openrouter") else None
    )

    # ── PASO 3: Generar brief (cadena de fallback multi-proveedor) ──
    logger.info("")
    if forced_provider == "openrouter":
        primary_provider = "openrouter"
        primary_model = config.OPENROUTER_MODEL
    elif forced_provider == "groq":
        primary_provider = "groq"
        primary_model = config.GROQ_MODEL
    else:
        primary_provider = "gemini"
        primary_model = config.GEMINI_MODEL

    fallbacks_label = ", ".join(config.GEMINI_FALLBACK_MODELS) or "ninguno"
    external_notes = []
    if getattr(config, "OPENROUTER_API_KEY", ""):
        external_notes.append(f"openrouter/{config.OPENROUTER_MODEL}")
    if getattr(config, "GROQ_API_KEY", ""):
        external_notes.append(f"groq/{config.GROQ_MODEL}")
    external_note = f", externo: {', '.join(external_notes)}" if external_notes else ""
    if forced_provider in ("openrouter", "groq"):
        provider_summary = f"forzado: {primary_provider} / {primary_model}"
    else:
        provider_summary = (
            f"primario: gemini / {primary_model}, "
            f"fallbacks: {fallbacks_label}{external_note}"
        )
    logger.info(f"━━━ PASO 3/4: Generando brief ({provider_summary}) ━━━")

    if not any((
        config.GEMINI_API_KEY,
        getattr(config, "GROQ_API_KEY", ""),
        getattr(config, "OPENROUTER_API_KEY", ""),
    )):
        logger.error(
            "✗ Ninguna API key de IA configurada "
            "(GEMINI_API_KEY, GROQ_API_KEY u OPENROUTER_API_KEY). "
            "Revisa tu .env o los secrets.")
        sys.exit(1)

    from modules.brief_generator import generate_brief_with_fallback
    brief_text, used_provider, used_model = generate_brief_with_fallback(
        system_prompt=system_prompt,
        user_prompt=full_prompt,
        gemini_api_key=config.GEMINI_API_KEY or "",
        gemini_model=config.GEMINI_MODEL,
        gemini_fallback_models=config.GEMINI_FALLBACK_MODELS,
        gemini_max_tokens=config.MAX_TOKENS,
        enable_search=not args.no_search,
        groq_api_key=getattr(config, "GROQ_API_KEY", "") or "",
        groq_model=getattr(config, "GROQ_MODEL", "llama-3.3-70b-versatile"),
        openrouter_api_key=getattr(config, "OPENROUTER_API_KEY", "") or "",
        openrouter_model=getattr(
            config, "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"
        ),
        forced_provider=forced_provider,
    )

    if not brief_text:
        logger.error("✗ Ningún proveedor de IA pudo generar el brief.")
        sys.exit(1)

    logger.info(
        f"Brief generado ({len(brief_text)} caracteres) "
        f"con {used_provider} ({used_model})")

    # ── Reparación post-generación: JSON truncado + cierre (sección 14) ──
    # Si el LLM se quedó sin tokens (MAX_TOKENS) puede dejar el bloque
    # ```json``` sin cerrar y no escribir las secciones 13-14.
    repaired_md = _repair_md_json_and_cierre(brief_text)
    if repaired_md != brief_text:
        logger.warning(
            "⚠ Brief truncado/JSON sin cerrar — reparado post-generación "
            "(bloque ```json``` cerrado y cierre 13-14 asegurado)")
        brief_text = repaired_md

    # ── PASO 3.5: Extraer JSON estructurado + logbook (con fallback sintético) ──
    from modules.logbook import (
        extract_json_block, strip_json_block_from_md, normalize_structured,
        append_call, save_json_sidecar, build_market_snapshot,
        build_synthetic_structured, build_feature_snapshot,
    )

    ai_label = f"{used_provider}:{used_model}"
    structured = extract_json_block(brief_text)
    is_synthetic = False

    if structured:
        logger.info("✓ Bloque JSON estructurado extraído del brief")
        # Unificar al esquema rico (Prompt Maestro .md) para logbook/dashboard
        structured = normalize_structured(structured)
        # Limpiar el JSON crudo del MD/HTML entregado al usuario
        brief_text = strip_json_block_from_md(brief_text)
    else:
        logger.warning(
            "⚠ No se encontró bloque JSON en el brief — generando fallback "
            "sintético desde bias_scores para mantener el logbook poblado")
        # No entregar JSON crudo/partials al usuario (sección 10 va al
        # logbook/sidecar, no al informe)
        brief_text = strip_json_block_from_md(brief_text)
        structured = build_synthetic_structured(
            market_data,
            prompt_version=getattr(config, "PROMPT_VERSION", "unknown"),
            ai_model=used_provider,
            now_utc=run_utc,
        )
        is_synthetic = True

    market_snapshot = None
    try:
        from modules.decision_engine import apply_decision_engine
        from modules.logbook import build_market_snapshot
        market_snapshot = build_market_snapshot(market_data)
        structured, dec_corrections = apply_decision_engine(
            structured,
            ai_label=ai_label,
            prompt_version=getattr(config, "PROMPT_VERSION", ""),
            now=run_utc,
            snapshot=market_snapshot,
            data_quality=market_data.get("data_quality"),
        )
        for c in dec_corrections:
            logger.warning(f"  [decision_engine] {c}")
        if dec_corrections:
            logger.info(
                f"  Motor determinista aplicó {len(dec_corrections)} "
                f"correcciones al structured")
    except Exception as e:
        logger.warning(f"  [decision_engine] Falló: {e}")

    logbook_error: Exception | None = None
    try:
        sidecar = save_json_sidecar(
            config.OUTPUT_DIR, structured, now_utc=run_utc)
        logger.info(f"  JSON sidecar: {sidecar}")
        snapshot = market_snapshot or build_market_snapshot(market_data)
        features = build_feature_snapshot(market_data, structured)
        try:
            from modules.shadow_signal import build_shadow_signal
            shadow_signal = build_shadow_signal(market_data)
        except Exception as e:
            logger.warning(f"  [shadow_signal] Falló: {e}")
            shadow_signal = None
        shadow_structure = market_data.get("shadow_structure")
        if not isinstance(shadow_structure, dict):
            shadow_structure = None
        calls_path = append_call(
            config.OUTPUT_DIR,
            structured,
            market_snapshot=snapshot,
            metadata={
                "ai_label": ai_label,
                "prompt_version": getattr(config, "PROMPT_VERSION", ""),
                "prompt_schema_version": getattr(
                    config, "PROMPT_SCHEMA_VERSION", ""),
            },
            synthetic=is_synthetic,
            features=features,
            shadow_signal=shadow_signal,
            shadow_structure=shadow_structure,
            now_utc=run_utc,
        )
        flag = " (synthetic)" if is_synthetic else ""
        logger.info(f"  Logbook{flag}: {calls_path} "
                    f"(features: {len(features)} activos)")
    except Exception as e:
        logbook_error = e
        logger.error(f"  ✗ Logbook falló: {e}")

    # ── PASO 4: Entregar ──
    logger.info("")
    logger.info("━━━ PASO 4/4: Entregando brief ━━━")
    from modules.delivery import deliver_brief

    is_fallback = (used_provider, used_model) != (primary_provider, primary_model)
    if is_fallback:
        logger.warning(
            f"⚠ Modo de contingencia activo: brief generado con "
            f"{used_provider} ({used_model}) en lugar del primario "
            f"{primary_provider} ({primary_model})"
        )

    delivery_config = {
        "output_dir": config.OUTPUT_DIR,
        "telegram_token": config.TELEGRAM_BOT_TOKEN,
        "telegram_chat_id": config.TELEGRAM_CHAT_ID,
        "open_browser": not args.no_open,
        "ai_provider": used_provider,
        "ai_model": used_model,
        "is_fallback": is_fallback,
        "primary_label": f"{primary_provider}:{primary_model}",
        "prompt_version": getattr(config, "PROMPT_VERSION", ""),
        "structured": structured,
        "perf": _load_perf(config.OUTPUT_DIR),
        "run_utc": run_utc,
    }

    results = deliver_brief(brief_text, delivery_method, delivery_config)

    failures = delivery_failures(delivery_method, results)
    if failures:
        logger.error(
            f"✗ Entrega falló ({'; '.join(failures)}) — resultados: {results}")
    if logbook_error is not None:
        logger.error(f"✗ Logbook no registrado: {logbook_error}")

    if failures:
        exit_code = EXIT_DELIVERY_ERROR
    elif logbook_error is not None:
        exit_code = EXIT_LOGBOOK_ERROR
    else:
        exit_code = EXIT_OK

    # ── Resumen final ──
    logger.info("")
    if exit_code == EXIT_OK:
        logger.info("╔══════════════════════════════════════════════╗")
        logger.info("║              ✓  BRIEF COMPLETADO             ║")
        logger.info("╚══════════════════════════════════════════════╝")
    else:
        logger.error("╔══════════════════════════════════════════════╗")
        logger.error("║           ✗  BRIEF CON ERRORES               ║")
        logger.error("╚══════════════════════════════════════════════╝")
    for key, value in results.items():
        logger.info(f"  {key}: {value}")
    logger.info("")

    return exit_code


def _salvage_truncated_json(raw: str) -> str | None:
    """Intenta rescatar un JSON truncado (MAX_TOKENS) cerrando strings/brackets.

    Estrategia:
    1. Cerrar string abierto + eliminar coma/2-puntos colgantes + cerrar
       brackets pendientes según la pila de anidamiento.
    2. Si falla, probar recortes en los últimos `}`/`]` del texto.
    Retorna el JSON reparado (str) o None si no es posible.
    """
    import json

    s = raw.strip()
    if not s:
        return None

    # Estrategia 1: cerrar estructuras abiertas
    stack = []
    in_str = False
    esc = False
    for ch in s:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if stack:
                stack.pop()

    candidate = s
    if in_str:
        candidate += '"'
    candidate = candidate.rstrip()
    while candidate and candidate[-1] in ",:":
        candidate = candidate[:-1]
    for ch in reversed(stack):
        candidate += "}" if ch == "{" else "]"
    try:
        json.loads(candidate)
        return candidate
    except Exception:
        pass

    # Estrategia 2: recortar en los últimos cierres de objeto/arreglo
    positions = [i for i, ch in enumerate(s) if ch in "}]"]
    for pos in reversed(positions[-80:]):
        frag = s[: pos + 1]
        if not frag.strip():
            continue
        try:
            json.loads(frag)
            return frag
        except Exception:
            continue
    return None


def _repair_md_json_and_cierre(md_text, sidecar_structured=None):
    """Repara bloque JSON sin cerrar y asegura el cierre (secciones 13-14).

    Protege contra truncamiento (finish_reason=MAX_TOKENS): cierra el bloque
    ```json``` con el JSON válido recuperable y añade las secciones 13
    (CONCLUSIÓN Y PLAN DE ACCIÓN) y/o 14 (REGLAS DE CALIDAD Y TRANSPARENCIA)
    del Prompt Maestro v2.0 si el modelo no las escribió. Las inserta antes
    del bloque JSON para respetar el orden del contrato.
    """
    import json
    import re

    if not md_text:
        return md_text

    if re.search(r"```json\s*(.*?)\s*```", md_text, re.DOTALL | re.IGNORECASE):
        text = md_text
    else:
        s = md_text.find("```json")
        if s >= 0:
            c = md_text[s + 7:]
            best = None
            try:
                dec = json.JSONDecoder()
                obj, idx = dec.raw_decode(c.strip())
                best = c[:idx]
            except Exception:
                best = _salvage_truncated_json(c)
            if best is not None:
                text = md_text[:s] + "```json\n" + best.strip() + "\n```"
            else:
                text = md_text[:s] + "```json\n{}\n```"
        else:
            text = md_text

    tl = text.lower()
    has_conclusion = (
        "## 13" in tl
        or "conclusión y plan de acción" in tl
        or "conclusion y plan de accion" in tl
    )
    has_quality = (
        "## 14" in tl
        or "reglas de calidad y transparencia" in tl
    )

    blocks = []
    if not has_conclusion:
        blocks.append(
            "## 13. CONCLUSIÓN Y PLAN DE ACCIÓN\n\n"
            "- Estado general del mercado: según el régimen y los datos disponibles.\n"
            "- Principal riesgo del día: evento macro o conflicto de posicionamiento.\n"
            "- Solo operar si se cumple la condición de activación y el R:R mínimo 2:1.\n"
            "- Si no hay oportunidad clara: NO HAY OPORTUNIDAD DEL DÍA. "
            "NO OPERAR TAMBIÉN ES UNA DECISIÓN."
        )
    if not has_quality:
        blocks.append(
            "## 14. REGLAS DE CALIDAD Y TRANSPARENCIA\n\n"
            "- Datos reales y verificables; separar hechos, interpretaciones "
            "y escenarios.\n"
            "- No inventar precios, indicadores, niveles ni noticias.\n"
            "- Si un dato no se puede verificar, decirlo.\n"
            "- No forzar operaciones: si no hay edge, NO TRADE."
        )

    if blocks:
        # Insertar antes del JSON (o antes de la sección 14 si solo falta 13).
        insert_at = len(text)
        json_match = re.search(r"\n```json", text, re.IGNORECASE)
        if json_match:
            insert_at = json_match.start()
        sec14 = re.search(r"\n#{1,3}\s*14\.", text, re.IGNORECASE)
        if sec14:
            insert_at = min(insert_at, sec14.start())
        addition = "\n\n" + "\n\n".join(blocks) + "\n"
        tail = text[insert_at:]
        text = text[:insert_at].rstrip() + addition
        if tail:
            text += "\n" + tail.lstrip("\n")
    return text


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n⚠ Cancelado por el usuario")
        sys.exit(130)
    except Exception as e:
        print(f"\n✗ Error fatal: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
