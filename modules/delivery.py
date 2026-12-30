"""
╔══════════════════════════════════════════════════════╗
║         MÓDULO DE ENTREGA DEL BRIEF                   ║
║  Envía por Telegram y/o genera HTML local              ║
╚══════════════════════════════════════════════════════╝
"""

import json
import os
import re
import logging
import webbrowser
import requests
from datetime import datetime
from html import escape as html_escape

from modules.session import dated_name, session_snapshot

logger = logging.getLogger("MarketBrief")


# ═══════════════════════════════════════════════════════
# SUBTÍTULO: RELOJES DE CADA BOLSA + PRÓXIMA APERTURA
# ═══════════════════════════════════════════════════════

# Meses en español (el runner de la nube no tiene locale 'es', así que
# strftime("%B") devolvería "June" en inglés).
SPANISH_MONTHS = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def build_header_subtitle(now_utc: datetime | None = None) -> str:
    """Construye el subtítulo HTML del header: fecha, próxima bolsa en abrir
    y la hora local actual de cada bolsa.

    Ej:
        01 de junio 2026
        🔔 Próxima apertura: NUEVA YORK
        Tokio 23:30 · Londres 14:30 · Nueva York 09:00
    """
    snap = session_snapshot(now_utc)

    # Fecha en español, tomada de la bolsa que está por abrir (la más relevante).
    ref_date = snap["date"]
    date_line = f"{ref_date.day:02d} de {SPANISH_MONTHS[ref_date.month]} {ref_date.year}"
    session_name = snap["name"].upper()
    clocks_line = " · ".join(f"{name} {hhmm}" for name, hhmm in snap["clocks"])

    return (
        f'<span class="header-day">{date_line}</span>'
        f'<span class="header-sep">·</span>'
        f'<span class="header-session">🔔 Próxima apertura: {session_name}</span>'
        f'<span class="header-sep">·</span>'
        f'<span class="header-clocks">{clocks_line}</span>'
    )


# ═══════════════════════════════════════════════════════
# HTML LOCAL
# ═══════════════════════════════════════════════════════

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{report_title} — {date}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        :root {{
            /* Institutional steel scale (dark, refined) */
            --bg:           #080b10;
            --surface:      #0f151e;
            --surface-2:    #141c28;
            --surface-3:    #1a2432;
            --border:       #263240;
            --border-soft:  #1b2633;
            --border-focus: #4a86e8;

            /* Text scale (AA sobre --bg) */
            --text:         #e4eaf0;
            --text-muted:   #8f9db0;
            --text-dim:     #5f7082;

            /* Functional accent and market states */
            --accent:       #4a86e8;
            --accent-rgb:   74, 134, 232;
            --bull:         #2ea043;
            --bear:         #d73a49;
            --neutral:      #8b949e;
            --warning:      #d29922;
            --warning-strong: #f5d38a;
            --grid:         rgba(38, 50, 64, 0.55);

            /* Elevated surface for cards / dropdowns */
            --surface-elevated: #162030;

            /* Spacing scale (tighter for information density) */
            --space-xs:     0.2rem;
            --space-sm:     0.4rem;
            --space-md:     0.85rem;
            --space-lg:     1.25rem;
            --space-xl:     1.75rem;
            --space-2xl:    2.5rem;

            --header-height:  auto;

            /* Radius scale (tighter) */
            --radius-sm:    3px;
            --radius-md:    6px;
            --radius-lg:    9px;

            /* Shadow scale (subtler) */
            --shadow-sm:    0 1px 3px rgba(0,0,0,0.35);
            --shadow-md:    0 4px 10px rgba(0,0,0,0.3);
            --shadow-lg:    0 8px 20px rgba(0,0,0,0.35);

            --font-sans: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            --font-mono: ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace;
        }}

        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
                animation-duration: 0.01ms !important;
                transition-duration: 0.01ms !important;
            }}
        }}

        * {{ margin: 0; padding: 0; box-sizing: border-box; }}

        html {{
            font-size: clamp(14px, 1.2vw, 16px);
            scroll-behavior: smooth;
        }}

        body {{
            font-family: var(--font-sans);
            background: var(--bg);
            color: var(--text);
            line-height: 1.7;
            -webkit-font-smoothing: antialiased;
            text-rendering: optimizeLegibility;
        }}

        /* ─── LAYOUT ─── */
        .main-container {{
            max-width: 1080px;
            margin: 0 auto;
            width: 100%;
            padding: var(--space-xl) var(--space-lg);
        }}

        /* ─── SECTION CARDS — separación clara entre 1 / 2 / 3 ─── */
        .section-card {{
            background: var(--surface);
            border: 1px solid var(--border);
            border-left: 3px solid var(--border-soft);
            border-radius: var(--radius-lg);
            padding: var(--space-lg);
            margin-bottom: 2.5rem;
            box-shadow: var(--shadow-sm);
            transition: border-color 0.15s, box-shadow 0.15s;
            scroll-margin-top: calc(var(--space-lg) + 60px);
        }}
        .section-card:last-child {{ margin-bottom: 0; }}
        .section-card:hover {{
            border-color: var(--border-focus);
            border-left-color: var(--border-focus);
            box-shadow: var(--shadow-md);
        }}

        .section-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: var(--space-md);
            margin-bottom: var(--space-md);
            padding-bottom: var(--space-sm);
            border-bottom: 1px solid var(--border-soft);
            flex-wrap: wrap;
        }}

        .section-title {{
            font-size: clamp(1.1rem, 1.6vw, 1.3rem);
            font-weight: 700;
            color: var(--text);
            letter-spacing: -0.01em;
            margin: 0;
        }}

        .section-badge {{
            font-size: 0.62rem;
            font-weight: 700;
            letter-spacing: 1.3px;
            text-transform: uppercase;
            color: var(--accent);
            background: rgba(var(--accent-rgb), 0.1);
            border: 1px solid rgba(var(--accent-rgb), 0.25);
            padding: 0.15rem 0.5rem;
            border-radius: var(--radius-sm);
            white-space: nowrap;
        }}

        .section-content {{
            font-size: clamp(0.85rem, 0.95vw, 0.92rem);
            line-height: 1.7;
            text-align: left;
        }}

        /* ─── HEADER ─── */
        .site-header {{
            background: var(--surface);
            border-bottom: 1px solid var(--border);
            padding: var(--space-md) var(--space-xl);
            text-align: center;
            position: sticky;
            top: 0;
            z-index: 100;
            box-shadow: var(--shadow-sm);
        }}
        .header-badge {{
            display: inline-block;
            background: var(--surface-2);
            border: 1px solid var(--border);
            color: var(--text-muted);
            font-size: 0.62rem;
            font-weight: 700;
            letter-spacing: 1.8px;
            text-transform: uppercase;
            padding: 0.12rem 0.55rem;
            border-radius: var(--radius-sm);
            margin-bottom: var(--space-xs);
        }}
        .header-title {{
            font-size: clamp(1rem, 1.6vw, 1.2rem);
            font-weight: 700;
            color: var(--text);
            letter-spacing: -0.015em;
            margin-bottom: var(--space-xs);
        }}
        .header-date {{
            color: var(--text-dim);
            font-size: clamp(0.7rem, 0.8vw, 0.78rem);
            line-height: 1.45;
        }}
        .header-day {{ display: inline; }}
        .header-session {{
            display: inline;
            color: var(--text);
            font-weight: 600;
        }}
        .header-clocks {{
            display: inline;
            color: var(--text-dim);
            font-size: clamp(0.65rem, 0.8vw, 0.72rem);
            font-family: var(--font-mono);
        }}
        .header-sep {{
            color: var(--text-dim);
            margin: 0 0.35em;
        }}

        /* ─── FALLBACK BANNER ─── */
        .fallback-banner {{
            background: rgba(245, 158, 11, 0.10);
            border: 1px solid rgba(245, 158, 11, 0.40);
            border-radius: var(--radius-md);
            color: var(--warning);
            padding: 9px 16px;
            margin: 14px auto 0 auto;
            max-width: 700px;
            font-size: 0.82rem;
            display: flex;
            align-items: center;
            gap: 8px;
            line-height: 1.4;
        }}
        .fallback-banner strong {{ color: var(--warning-strong); }}

        /* ─── DASHBOARD ─── */
        .dashboard-section {{ margin-bottom: 2.5rem; }}
        .dashboard-title {{
            font-size: 0.62rem;
            font-weight: 700;
            letter-spacing: 1.4px;
            text-transform: uppercase;
            color: var(--text-dim);
            margin-bottom: var(--space-sm);
            padding-bottom: var(--space-xs);
            border-bottom: 1px solid var(--border-soft);
        }}
        .asset-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
            gap: var(--space-xs);
            margin-bottom: var(--space-sm);
        }}

        /* ─── PERF (RENDIMIENTO HISTÓRICO) ─── */
        .perf-summary {{
            font-size: 0.78rem;
            color: var(--text-dim);
            margin: 3px 0 8px 0;
        }}
        .perf-summary.sub {{
            margin-top: -5px;
            font-size: 0.72rem;
        }}
        .perf-summary strong {{ color: var(--accent); }}
        .perf-table-scroll {{
            overflow-x: auto;
            margin-bottom: var(--space-sm);
        }}
        .perf-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.74rem;
            font-variant-numeric: tabular-nums;
        }}
        .perf-table th, .perf-table td {{
            padding: 5px 9px;
            border-bottom: 1px solid var(--border);
            text-align: left;
        }}
        .perf-table th {{
            color: var(--text-dim);
            text-transform: uppercase;
            letter-spacing: 0.9px;
            font-size: 0.62rem;
        }}
        .perf-kpis {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: var(--space-xs);
            margin: var(--space-sm) 0;
        }}
        .perf-kpi {{
            background: var(--surface-2);
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            padding: var(--space-xs) var(--space-sm);
            display: flex;
            flex-direction: column;
            gap: 2px;
        }}
        .perf-kpi .kpi-label {{
            font-size: 0.58rem;
            font-weight: 700;
            letter-spacing: 0.9px;
            text-transform: uppercase;
            color: var(--text-dim);
        }}
        .perf-kpi .kpi-value {{
            font-size: 0.95rem;
            font-weight: 700;
            color: var(--text);
            font-variant-numeric: tabular-nums;
        }}
        .perf-kpi .kpi-sub {{
            font-size: 0.62rem;
            color: var(--text-muted);
            font-variant-numeric: tabular-nums;
        }}
        .calib-block {{ margin: var(--space-sm) 0 var(--space-md); }}
        .calib-track {{
            position: relative;
            height: 8px;
            border-radius: 4px;
            background: var(--surface-3);
            overflow: hidden;
        }}
        .calib-declared {{
            position: absolute;
            inset: 0 auto 0 0;
            background: rgba(var(--accent-rgb), 0.55);
            border-radius: 4px;
        }}
        .calib-actual {{
            position: absolute;
            top: -3px;
            bottom: -3px;
            width: 3px;
            background: var(--warning);
            border-radius: 2px;
        }}
        .calib-legend {{
            display: flex;
            gap: var(--space-md);
            font-size: 0.68rem;
            color: var(--text-muted);
            margin-top: 6px;
            flex-wrap: wrap;
        }}
        .calib-dot {{
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 2px;
            margin-right: 5px;
            vertical-align: middle;
        }}

        /* ─── ASSET CARDS ─── */
        .asset-card {{
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            padding: var(--space-sm) var(--space-md);
            transition: border-color 0.15s, box-shadow 0.15s;
            cursor: default;
            display: flex;
            flex-direction: column;
            gap: var(--space-sm);
        }}
        .asset-card:hover {{
            border-color: var(--border-focus);
            box-shadow: var(--shadow-sm);
        }}
        .asset-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: var(--space-sm);
        }}
        .asset-name {{
            font-size: 0.9rem;
            font-weight: 700;
            letter-spacing: 0.3px;
            color: var(--text);
        }}
        .asset-sesgo {{
            font-size: 0.6rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.7px;
            white-space: nowrap;
        }}
        .asset-setup {{
            font-size: 0.58rem;
            font-weight: 700;
            letter-spacing: 0.4px;
            text-transform: uppercase;
            padding: 0.12rem 0.45rem;
            border-radius: var(--radius-sm);
            display: inline-flex;
            align-items: center;
            gap: 0.25rem;
        }}
        .setup-long {{ background: rgba(46, 160, 67, 0.14); color: var(--bull); }}
        .setup-short {{ background: rgba(215, 58, 73, 0.14); color: var(--bear); }}
        .setup-wait {{ background: rgba(139, 148, 158, 0.14); color: var(--neutral); }}
        .asset-bias {{
            display: flex;
            align-items: baseline;
            gap: 0.3rem;
            white-space: nowrap;
        }}
        .asset-bias-score {{
            font-family: var(--font-mono);
            font-size: 0.72rem;
            font-weight: 700;
            font-variant-numeric: tabular-nums;
        }}
        .asset-badges {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.25rem;
        }}
        .asset-chip {{
            font-size: 0.58rem;
            font-weight: 600;
            letter-spacing: 0.3px;
            color: var(--text-muted);
            background: var(--surface-2);
            border: 1px solid var(--border);
            padding: 0.1rem 0.4rem;
            border-radius: var(--radius-sm);
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
        }}
        .asset-meter {{
            display: flex;
            align-items: center;
            gap: 0.4rem;
            font-size: 0.6rem;
            color: var(--text-dim);
        }}
        .asset-meter .meter-track {{
            flex: 1;
            height: 3px;
            background: var(--surface-3);
            border-radius: 1.5px;
            overflow: hidden;
        }}
        .asset-meter .meter-fill {{
            height: 100%;
            border-radius: 1.5px;
        }}
        .asset-meter .meter-val {{
            font-family: var(--font-mono);
            color: var(--text-muted);
            font-variant-numeric: tabular-nums;
        }}
        .asset-empty {{
            font-size: 0.68rem;
            color: var(--text-dim);
            padding: var(--space-xs) 0;
            border-top: 1px solid var(--border-soft);
            margin-top: var(--space-xs);
        }}
        button.asset-levels-toggle {{
            background: none;
            border-left: 0;
            border-right: 0;
            border-bottom: 0;
            width: 100%;
            font: inherit;
            font-size: 0.7rem;
            color: var(--text-muted);
            text-align: left;
        }}
        .asset-levels-toggle {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: var(--space-xs);
            padding: var(--space-xs) 0;
            margin-top: var(--space-xs);
            color: var(--text-muted);
            font-size: 0.7rem;
            cursor: pointer;
            border-top: 1px solid var(--border-soft);
            transition: color 0.15s;
        }}
        .asset-levels-toggle:hover {{ color: var(--text); }}
        .asset-levels-toggle:focus-visible {{
            outline: 2px solid var(--border-focus);
            outline-offset: 2px;
            border-radius: var(--radius-sm);
        }}
        .asset-levels-toggle .chevron {{
            flex-shrink: 0;
            transition: transform 0.2s ease;
            stroke: var(--text-dim);
        }}
        .asset-card.expanded .asset-levels-toggle .chevron {{
            transform: rotate(180deg);
        }}
        .asset-levels {{
            display: none;
            flex-direction: column;
            gap: 0;
            padding-top: var(--space-xs);
            border-top: 1px solid var(--border-soft);
            margin-top: var(--space-xs);
        }}
        .asset-card.expanded .asset-levels {{
            display: flex;
            animation: slideDown 0.2s ease;
        }}
        @keyframes slideDown {{
            from {{ opacity: 0; transform: translateY(-4px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        .level-row {{
            display: flex;
            justify-content: space-between;
            padding: var(--space-xs) 0;
            border-bottom: 1px solid var(--border-soft);
            font-size: 0.72rem;
        }}
        .level-row:last-child {{ border-bottom: none; }}
        .level-row span:first-child {{ color: var(--text-dim); }}
        .level-val {{ font-family: var(--font-mono); font-weight: 500; color: var(--text); }}
        .level-bull {{ color: var(--bull); }}
        .level-bear {{ color: var(--bear); }}
        .level-muted {{ color: var(--text-muted); }}

        /* ─── TYPOGRAPHY INSIDE SECTIONS ─── */
        .section-content h2,
        .section-content h3,
        .section-content h4 {{
            margin: var(--space-lg) 0 var(--space-md);
            color: var(--text);
            text-align: left;
        }}

        .section-content .sub-section-title {{
            font-size: clamp(1.05rem, 1.4vw, 1.25rem);
            font-weight: 700;
            color: var(--accent);
            margin: var(--space-2xl) 0 var(--space-md) 0;
            padding-bottom: var(--space-xs);
            border-bottom: 1px solid var(--border);
            text-align: left;
            display: flex;
            align-items: center;
            gap: var(--space-xs);
        }}

        .section-content h2 {{
            font-size: clamp(1.1rem, 1.6vw, 1.35rem);
            font-weight: 700;
            padding-bottom: var(--space-sm);
            border-bottom: 2px solid var(--accent);
            text-align: left;
        }}

        .section-content h3 {{
            font-size: clamp(0.95rem, 1.2vw, 1.08rem);
            font-weight: 600;
            color: var(--text);
            text-align: left;
        }}

        .section-content h4 {{
            font-size: clamp(0.82rem, 0.98vw, 0.9rem);
            font-weight: 600;
            color: var(--accent);
            text-transform: uppercase;
            letter-spacing: 0.8px;
            margin: var(--space-md) 0 var(--space-xs) 0;
            text-align: left;
        }}

        .section-content p {{ margin: var(--space-md) 0; color: var(--text); font-size: clamp(0.85rem, 0.95vw, 0.92rem); line-height: 1.7; text-align: left; }}
        .section-content ul, .section-content ol {{ padding-left: var(--space-xl); margin: var(--space-md) 0; font-size: clamp(0.85rem, 0.95vw, 0.92rem); line-height: 1.7; text-align: left; }}
        .section-content li {{ margin: var(--space-sm) 0; }}
        .section-content strong {{ color: var(--text); font-weight: 600; }}
        .section-content em {{ color: var(--text-muted); }}
        .section-content a {{ color: var(--accent); text-decoration: none; }}
        .section-content a:hover {{ text-decoration: underline; }}
        .section-content code {{
            background: var(--surface-2);
            padding: 0.1rem 0.35rem;
            border-radius: var(--radius-sm);
            font-family: var(--font-mono);
            font-size: 0.8em;
            color: var(--text);
            border: 1px solid var(--border);
        }}

        .section-content blockquote {{
            border-left: 3px solid var(--accent);
            padding: var(--space-md);
            margin: var(--space-lg) 0;
            background: var(--surface-2);
            color: var(--text);
            border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
            text-align: left;
        }}

        .section-content hr {{
            border: none;
            border-top: 1px solid var(--border-soft);
            margin: var(--space-xl) 0;
        }}

        /* ─── TABLES ─── */
        .table-wrapper {{
            width: 100%;
            overflow-x: auto;
            margin: var(--space-md) 0;
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            background: var(--surface);
            box-shadow: var(--shadow-sm);
        }}
        .section-content table {{
            width: 100%;
            border-collapse: collapse;
            margin: 0;
            font-size: clamp(0.7rem, 0.86vw, 0.78rem);
            background: var(--surface);
        }}
        .section-content thead {{
            position: sticky;
            top: 0;
            z-index: 2;
        }}
        .section-content thead tr {{
            background: var(--surface-2);
            border-bottom: 1px solid var(--border);
        }}
        .section-content th {{
            padding: 7px 10px;
            color: var(--text-dim);
            font-weight: 700;
            text-transform: uppercase;
            font-size: 0.62rem;
            letter-spacing: 0.9px;
            border-bottom: 1px solid var(--border);
            text-align: center;
            background: var(--surface-2);
            white-space: nowrap;
        }}
        .section-content td {{
            padding: 7px 10px;
            border-bottom: 1px solid var(--border-soft);
            text-align: center;
            color: var(--text);
            font-weight: 500;
            white-space: nowrap;
            font-variant-numeric: tabular-nums;
        }}
        .section-content td:first-child {{
            text-align: left;
            font-weight: 600;
            color: var(--text);
        }}
        .section-content tbody tr {{
            border-bottom: 1px solid var(--border-soft);
        }}
        .section-content tbody tr:nth-child(even) {{
            background: rgba(var(--accent-rgb), 0.03);
        }}
        .section-content tbody tr:hover {{
            background: rgba(var(--accent-rgb), 0.07);
            transition: background 0.15s ease;
        }}
        .section-content tr:last-child td {{
            border-bottom: none;
        }}

        /* ─── CHART WRAPPER ─── */
        .chart-wrapper {{
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            padding: var(--space-sm) var(--space-md);
            margin-bottom: var(--space-md);
        }}
        .chart-label {{
            font-size: 0.6rem;
            font-weight: 700;
            letter-spacing: 1.2px;
            text-transform: uppercase;
            color: var(--text-dim);
            margin-bottom: var(--space-sm);
        }}

        /* ─── FOOTER ─── */
        .site-footer {{
            text-align: center;
            padding: var(--space-md) var(--space-xl);
            color: var(--text-dim);
            font-size: clamp(0.68rem, 0.82vw, 0.76rem);
            border-top: 1px solid var(--border);
            margin-top: var(--space-2xl);
        }}

        /* ─── PAGE LAYOUT (sin sidebar) ─── */
        .page-wrapper {{
            min-height: 100vh;
        }}

        .main-content-wrapper {{
            min-width: 0;
        }}

        /* Scroll progress indicator in header */
        .scroll-progress {{
            position: absolute;
            bottom: 0;
            left: 0;
            height: 2px;
            background: var(--accent);
            border-radius: 0 0 var(--radius-sm) var(--radius-sm);
            transform-origin: left;
            transform: scaleX(0);
            transition: transform 0.1s linear;
        }}

        /* ─── RESPONSIVE ─── */
        @media (max-width: 768px) {{
            .main-container {{ padding: var(--space-md) var(--space-md); }}
            .asset-grid {{ grid-template-columns: repeat(2, 1fr); }}
            .section-card {{ padding: var(--space-sm); }}
            .site-header {{ padding: var(--space-sm) var(--space-md); }}
            .header-title {{ font-size: clamp(0.95rem, 4vw, 1.1rem); }}
        }}

        @media (max-width: 480px) {{
            .asset-grid {{ grid-template-columns: 1fr; }}
            .section-header {{ flex-direction: column; align-items: flex-start; }}
            .header-date {{ font-size: 0.68rem; }}
            .header-clocks {{ font-size: 0.58rem; }}
        }}

        @media print {{
            :root {{
                --accent: #1e5aa8;
                --accent-rgb: 30, 90, 168;
                --bg: #fff;
                --surface: #fff;
                --surface-2: #f5f5f7;
                --surface-3: #eee;
                --text: #1a1a1e;
                --text-muted: #6e6e73;
                --text-dim: #8e8e93;
                --border: #d2d2d7;
                --border-soft: #e5e5ea;
                --bull: #0a8f3f;
                --bear: #c71e1e;
                --neutral: #6b7280;
                --warning: #b45309;
            }}
            .page-wrapper {{ display: block; }}
            .site-footer, .dashboard-section, .chart-wrapper,
            .scroll-progress {{ display: none !important; }}
            .main-content-wrapper {{ max-width: none; }}
            .main-container {{ max-width: none; padding: 0; }}
            .site-header {{
                background: #fff; border-color: #d2d2d7; box-shadow: none;
                position: static; padding: var(--space-lg) var(--space-lg);
                border-bottom: 2px solid #1a1a1e;
                margin-bottom: var(--space-lg);
            }}
            .header-title {{ color: #1a1a1e; font-size: 1.3rem; }}
            .header-badge {{ background: #1a1a1e; border-color: #1a1a1e; color: #fff; }}
            .header-date {{ color: #6e6e73; }}
            .section-card {{
                background: #fff; border: 1px solid #d2d2d7; border-left: 3px solid var(--accent);
                box-shadow: none; border-radius: 0; margin-bottom: var(--space-lg);
                page-break-inside: avoid;
            }}
            .section-card:hover {{ border-color: #d2d2d7; box-shadow: none; }}
            .section-header {{ border-bottom-color: #d2d2d7; }}
            .section-title {{ color: #1a1a1e; }}
            .section-badge {{ background: #1a1a1e; border-color: #1a1a1e; color: #fff; }}
            .section-content h2, .section-content h3, .section-content h4 {{ color: #1a1a1e; border-color: #d2d2d7; }}
            .section-content h2 {{ border-bottom: 2px solid var(--accent); }}
            .section-content th {{ background: #f5f5f7; color: #6e6e73; border-color: #d2d2d7; }}
            .section-content td {{ border-color: #e5e5ea; color: #1a1a1e; }}
            .section-content tbody tr:nth-child(even) {{ background: #f9f9fb; }}
            .section-content blockquote {{ background: #f5f5f7; border-left-color: var(--accent); color: #1a1a1e; }}
            .section-content code {{ background: #f5f5f7; color: #1a1a1e; border-color: #d2d2d7; }}
            .asset-card {{ background: #fff; border-color: #d2d2d7; }}
            .asset-setup {{ background: #f5f5f7; }}
            .asset-levels {{ border-top-color: #d2d2d7; }}
            .level-row {{ border-bottom-color: #e5e5ea; }}
            .level-bull {{ color: #0a8f3f !important; }}
            .level-bear {{ color: #c71e1e !important; }}
            .level-muted {{ color: #8e8e93 !important; }}
            .setup-long {{ background: #e8f8f0 !important; color: #0a8f3f !important; }}
            .setup-short {{ background: #fdeaea !important; color: #c71e1e !important; }}
            .setup-wait {{ background: #f3f4f6 !important; color: #4b5563 !important; }}
            .fallback-banner {{ background: #fff7ed; border-color: #f59e0b; color: #b45309; }}
            .fallback-banner strong {{ color: #92400e; }}
            @page {{
                margin: 2cm 1.5cm;
                @top-center {{
                    content: "MarketBrief — Pre-Market Intelligence";
                    font-size: 0.75rem; color: #999;
                }}
                @bottom-center {{
                    content: counter(page) " / " counter(pages);
                    font-size: 0.75rem; color: #999;
                }}
                @bottom-right {{
                    content: "Generado: " attr(data-date);
                    font-size: 0.7rem; color: #999;
                }}
            }}
            .section-card {{ break-inside: avoid; }}
            h2, h3, h4 {{ break-after: avoid; }}
            table {{ break-inside: avoid; }}
        }}
    </style>
</head>
<body>
    <div class="page-wrapper" data-date="{date}">
        <!-- Main Content -->
        <main class="main-content-wrapper">
            <header class="site-header">
                <div class="header-badge">Pre-Market Brief</div>
                <h1 class="header-title">{report_title}</h1>
                <div class="header-date">{header_subtitle}</div>
                <div class="scroll-progress" id="scrollProgress"></div>
            </header>
{fallback_banner}
            <div class="main-container">
                <div class="dashboard-section" id="dashboard"></div>
                <div class="content" id="main-content">{content}</div>
            </div>

            <footer class="site-footer">
                Analizado con {ai_label} · MarketBrief Engine · No constituye asesoría financiera
            </footer>
        </main>
    </div>

    <script>
    var BRIEF_DATA = {brief_json};
    var PERF_DATA = {perf_json};

    /* Tokens de color: única fuente de verdad en :root */
    function cssVar(name, fallback) {{
        try {{
            var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
            return v || fallback;
        }} catch (e) {{ return fallback; }}
    }}
    var COLOR_BULL = cssVar('--bull', '#34c777');
    var COLOR_BEAR = cssVar('--bear', '#e5484d');
    var COLOR_NEUTRAL = cssVar('--neutral', '#8b9bb4');
    var COLOR_ACCENT = cssVar('--accent', '#5b9bff');
    var COLOR_WARNING = cssVar('--warning', '#f59e0b');
    var COLOR_TEXT_DIM = cssVar('--text-dim', '#7a8aa0');
    var COLOR_BORDER = cssVar('--border', '#2a3644');
    var COLOR_GRID = cssVar('--grid', 'rgba(42, 54, 68, 0.55)');

    function fmtPrice(v) {{
        if (!v || v === 0) return '—';
        return Number(v).toLocaleString('en-US', {{minimumFractionDigits: 0, maximumFractionDigits: 2}});
    }}
    function fmtSigned(v) {{ return (v > 0 ? '+' : '') + v; }}
    function alphaOf(c, a) {{ return (c.charAt(0) === '#') ? c + a : c; }}
    function esc(v) {{
        if (v === null || v === undefined) return '';
        return String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }}

    /* Acepta bias numérico (esquema rico) o string legacy */
    function biasInfo(v) {{
        if (typeof v === 'number' && isFinite(v)) {{
            var s = Math.round(Math.max(-100, Math.min(100, v)));
            var label, color;
            if (s >= 60) {{ label = 'MUY ALCISTA'; color = COLOR_BULL; }}
            else if (s >= 25) {{ label = 'ALCISTA'; color = COLOR_BULL; }}
            else if (s > -25) {{ label = 'NEUTRAL'; color = COLOR_NEUTRAL; }}
            else if (s > -60) {{ label = 'BAJISTA'; color = COLOR_BEAR; }}
            else {{ label = 'MUY BAJISTA'; color = COLOR_BEAR; }}
            return {{ score: s, label: label, color: color }};
        }}
        var t = (v === null || v === undefined) ? '' : String(v).toLowerCase();
        if (t.indexOf('alcista') !== -1 || t.indexOf('bullish') !== -1) return {{ score: 75, label: 'ALCISTA', color: COLOR_BULL }};
        if (t.indexOf('bajista') !== -1 || t.indexOf('bearish') !== -1) return {{ score: -75, label: 'BAJISTA', color: COLOR_BEAR }};
        return {{ score: 0, label: 'NEUTRAL', color: COLOR_NEUTRAL }};
    }}
    function biasOfAsset(d) {{
        var raw = (d.bias !== undefined && d.bias !== null) ? d.bias : d.sesgo;
        return {{ raw: raw, has: raw !== undefined && raw !== null, info: biasInfo(raw) }};
    }}
    function kpi(label, value, sub) {{
        return '<div class="perf-kpi"><span class="kpi-label">' + label + '</span>' +
               '<span class="kpi-value">' + value + '</span>' +
               '<span class="kpi-sub">' + sub + '</span></div>';
    }}

    document.addEventListener('DOMContentLoaded', function() {{
        // Dividir secciones en cards SIEMPRE (aunque BRIEF_DATA falle) — garantiza separación 1-2-3
        try {{ wrapSectionsInCards(); }} catch(e) {{ console.error('wrapSectionsInCards', e); }}
        try {{ initScrollProgress(); }} catch(e) {{}}

        // Colorize sesgo keywords in table cells (solo donde aporta)
        var cells = document.querySelectorAll('td');
        for (var i = 0; i < cells.length; i++) {{
            var t = cells[i].textContent.trim().toLowerCase();
            if (t === 'alcista' || t === 'bullish') {{
                cells[i].style.color = COLOR_BULL; cells[i].style.fontWeight = '600';
            }} else if (t === 'bajista' || t === 'bearish') {{
                cells[i].style.color = COLOR_BEAR; cells[i].style.fontWeight = '600';
            }} else if (t === 'neutral') {{
                cells[i].style.color = COLOR_NEUTRAL; cells[i].style.fontWeight = '600';
            }}
        }}

        if (!BRIEF_DATA) return;
        // Esquema rico (Prompt Maestro): assets con tier/entry/stop/tp/rr/ev.
        // Backward compat: principios (v1.4) o activos (v1.3).
        var assetsObj = BRIEF_DATA.assets || BRIEF_DATA.principales || BRIEF_DATA.activos;
        if (!assetsObj) return;

        // Ordenar por tier: P (principales) → M (macro) → W (watchlist)
        var tierOrder = {{P: 0, M: 1, W: 2}};
        var entries = Object.entries(assetsObj).sort(function(a, b) {{
            var ta = tierOrder[a[1].tier] !== undefined ? tierOrder[a[1].tier] : 2;
            var tb = tierOrder[b[1].tier] !== undefined ? tierOrder[b[1].tier] : 2;
            return ta - tb;
        }});
        var dashboard = document.getElementById('dashboard');

        // Build asset cards - interactive with expandible levels
        var cardsHTML = '';
        for (var j = 0; j < entries.length; j++) {{
            var name = entries[j][0];
            var d = entries[j][1];
            var b = biasOfAsset(d);
            var setup = (d.decision || d.setup || 'WAIT').toUpperCase();
            var setupClass = setup === 'LONG' ? 'setup-long' : (setup === 'SHORT' ? 'setup-short' : 'setup-wait');
            var price = d.price || d.precio_referencia;
            var entry = d.entry || d.soporte;
            var stop = d.stop || d.invalidacion;
            var inval = (d.invalidacion && stop && d.invalidacion !== stop) ? d.invalidacion : null;
            var score = (d.setup_score !== null && d.setup_score !== undefined)
                ? Number(d.setup_score) : null;
            var unavailable = (d.data_available === false);
            var zoneLow = (d.entry_low !== null && d.entry_low !== undefined) ? d.entry_low : null;
            var zoneHigh = (d.entry_high !== null && d.entry_high !== undefined) ? d.entry_high : null;

            // Build levels HTML
            var levelsHTML = '';
            if (price) levelsHTML += '<div class="level-row"><span>Precio</span><span class="level-val">' + fmtPrice(price) + '</span></div>';
            if (entry && entry !== price) levelsHTML += '<div class="level-row"><span>Entrada</span><span class="level-val level-bull">' + fmtPrice(entry) + '</span></div>';
            if (d.soporte && entry !== d.soporte) levelsHTML += '<div class="level-row"><span>Soporte</span><span class="level-val level-bull">' + fmtPrice(d.soporte) + '</span></div>';
            if (d.resistencia) levelsHTML += '<div class="level-row"><span>Resistencia</span><span class="level-val level-bear">' + fmtPrice(d.resistencia) + '</span></div>';
            if (stop && stop !== price) levelsHTML += '<div class="level-row"><span>' + (d.stop ? 'SL' : 'Invalidación') + '</span><span class="level-val level-bear">' + fmtPrice(stop) + '</span></div>';
            if (inval && inval !== price) levelsHTML += '<div class="level-row"><span>Invalidación</span><span class="level-val level-muted">' + fmtPrice(inval) + '</span></div>';
            if (d.tp1) levelsHTML += '<div class="level-row"><span>TP1</span><span class="level-val level-bull">' + fmtPrice(d.tp1) + '</span></div>';
            if (d.tp2) levelsHTML += '<div class="level-row"><span>TP2</span><span class="level-val level-bull">' + fmtPrice(d.tp2) + '</span></div>';
            if (d.confidence) levelsHTML += '<div class="level-row"><span>Confianza</span><span class="level-val">' + d.confidence + '%</span></div>';
            if (score !== null && isFinite(score)) levelsHTML += '<div class="level-row"><span>Setup score</span><span class="level-val">' + score + '/100</span></div>';
            if (d.signal_quality) levelsHTML += '<div class="level-row"><span>Calidad</span><span class="level-val">' + esc(d.signal_quality) + '</span></div>';
            if (zoneLow && zoneHigh) levelsHTML += '<div class="level-row"><span>Zona entrada</span><span class="level-val">' + fmtPrice(zoneLow) + ' – ' + fmtPrice(zoneHigh) + '</span></div>';
            if (d.condition) levelsHTML += '<div class="level-row"><span>Condición</span><span class="level-val">' + esc(d.condition) + '</span></div>';
            if (d.rr) levelsHTML += '<div class="level-row"><span>R:R</span><span class="level-val">' + d.rr + '</span></div>';
            if (d.probability) levelsHTML += '<div class="level-row"><span>Prob.</span><span class="level-val">' + d.probability + '%</span></div>';
            if (d.ev_r) levelsHTML += '<div class="level-row"><span>EV (no calibrado)</span><span class="level-val">' + d.ev_r + 'R</span></div>';

            // Chips de métricas (R:R / EV / calidad)
            var chips = '';
            if (d.rr) chips += '<span class="asset-chip">R:R ' + d.rr + '</span>';
            if (d.ev_r !== null && d.ev_r !== undefined && d.ev_r !== '') {{
                var evNum = Number(d.ev_r);
                if (isFinite(evNum)) {{
                    chips += '<span class="asset-chip" style="color:' + (evNum >= 0 ? COLOR_BULL : COLOR_BEAR) + '">EV (no calibrado) ' + fmtSigned(evNum) + 'R</span>';
                }}
            }}
            if (score !== null && isFinite(score)) chips += '<span class="asset-chip">Score ' + score + '/100</span>';
            if (d.signal_quality) chips += '<span class="asset-chip">' + esc(d.signal_quality) + '</span>';
            if (unavailable) chips += '<span class="asset-chip">Dato no disponible</span>';

            // Micro-barra de confianza
            var meterHTML = '';
            var confVal = null;
            if (d.confidence !== null && d.confidence !== undefined && d.confidence !== '') {{
                var cnum = Number(d.confidence);
                if (isFinite(cnum)) confVal = Math.max(0, Math.min(100, Math.round(cnum)));
            }}
            if (confVal !== null) {{
                var confColor = confVal >= 60 ? COLOR_ACCENT : COLOR_NEUTRAL;
                meterHTML = '<div class="asset-meter"><span>Conf</span>' +
                    '<div class="meter-track"><div class="meter-fill" style="width:' + confVal + '%;background:' + confColor + '"></div></div>' +
                    '<span class="meter-val">' + confVal + '%</span></div>';
            }}

            var biasHTML = b.has
                ? '<div class="asset-bias"><span class="asset-bias-score" style="color:' + b.info.color + '">' + fmtSigned(b.info.score) + '</span>' +
                  '<span class="asset-sesgo" style="color:' + b.info.color + '">' + b.info.label + '</span></div>'
                : '<span class="asset-sesgo" style="color:' + COLOR_NEUTRAL + '">SIN DATOS</span>';

            var detailsHTML = '';
            if (levelsHTML) {{
                detailsHTML =
                    '<button type="button" class="asset-levels-toggle" aria-expanded="false" aria-controls="asset-levels-' + j + '" onclick="toggleAssetLevels(this)">' +
                    '<span>Ver niveles</span>' +
                    '<svg class="chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>' +
                    '</button>' +
                    '<div class="asset-levels" id="asset-levels-' + j + '">' + levelsHTML + '</div>';
            }} else {{
                detailsHTML = unavailable
                    ? '<div class="asset-empty">Dato no disponible en el contexto</div>'
                    : '<div class="asset-empty">Sin niveles ni datos operativos</div>';
            }}

            cardsHTML +=
                '<div class="asset-card" data-asset="' + name + '">' +
                '<div class="asset-header">' +
                '<div class="asset-name">' + name + '</div>' +
                biasHTML +
                '</div>' +
                '<div class="asset-setup ' + setupClass + '">' + setup + '</div>' +
                (chips ? '<div class="asset-badges">' + chips + '</div>' : '') +
                meterHTML +
                detailsHTML +
                '</div>';
        }}

        // ── La Oportunidad del Día (best_setup v2.0) ──
        var extraHTML = '';
        var best = BRIEF_DATA.best_setup;
        if (best && best.asset) {{
            var bScore = (best.setup_score !== null && best.setup_score !== undefined)
                ? best.setup_score
                : ((best.score !== null && best.score !== undefined) ? best.score : null);
            var bDir = String(best.direction || '').toUpperCase();
            var bClass = bDir === 'LONG' ? 'setup-long' : (bDir === 'SHORT' ? 'setup-short' : 'setup-wait');
            var bLevels = '';
            if (best.entry !== null && best.entry !== undefined) bLevels += '<div class="level-row"><span>Entrada</span><span class="level-val level-bull">' + fmtPrice(best.entry) + '</span></div>';
            if (best.entry_low && best.entry_high) bLevels += '<div class="level-row"><span>Zona</span><span class="level-val">' + fmtPrice(best.entry_low) + ' — ' + fmtPrice(best.entry_high) + '</span></div>';
            if (best.condition) bLevels += '<div class="level-row"><span>Activación</span><span class="level-val">' + esc(best.condition) + '</span></div>';
            var bStop = (best.sl !== null && best.sl !== undefined) ? best.sl : best.stop;
            if (bStop) bLevels += '<div class="level-row"><span>Stop Loss</span><span class="level-val level-bear">' + fmtPrice(bStop) + '</span></div>';
            if (best.tp1) bLevels += '<div class="level-row"><span>TP1</span><span class="level-val level-bull">' + fmtPrice(best.tp1) + '</span></div>';
            if (best.tp2) bLevels += '<div class="level-row"><span>TP2</span><span class="level-val level-bull">' + fmtPrice(best.tp2) + '</span></div>';
            if (best.rr) bLevels += '<div class="level-row"><span>R:R</span><span class="level-val">' + best.rr + '</span></div>';
            if (best.invalidation) bLevels += '<div class="level-row"><span>Invalidación</span><span class="level-val level-muted">' + esc(best.invalidation) + '</span></div>';
            extraHTML += '<div class="dashboard-title" style="margin-top: var(--space-lg);">La Oportunidad del Día</div>' +
                '<div class="asset-card expanded" data-asset="' + esc(best.asset) + '">' +
                '<div class="asset-header"><div class="asset-name">' + esc(best.asset) + '</div>' +
                '<div class="asset-setup ' + bClass + '">' + esc(bDir || '—') + '</div></div>' +
                (bScore !== null ? '<div class="asset-badges"><span class="asset-chip">Score ' + bScore + '/100</span>' + (best.quality ? '<span class="asset-chip">' + esc(best.quality) + '</span>' : '') + '</div>' : '') +
                (bLevels ? '<div class="asset-levels">' + bLevels + '</div>' : '') +
                '</div>';
        }} else if (BRIEF_DATA.aggregate && String(BRIEF_DATA.aggregate.decision || '').toUpperCase().indexOf('NO TRADE') !== -1) {{
            extraHTML += '<div class="dashboard-title" style="margin-top: var(--space-lg);">La Oportunidad del Día</div>' +
                '<div class="asset-card"><div class="asset-empty">NO HAY OPORTUNIDAD DEL DÍA. NO OPERAR TAMBIÉN ES UNA DECISIÓN.</div></div>';
        }}

        // ── Noticias clave (top_news v2.0) ──
        var news = BRIEF_DATA.top_news || [];
        if (news.length) {{
            var newsHTML = '<div class="dashboard-title" style="margin-top: var(--space-lg);">Noticias Clave</div>' +
                '<div class="asset-card"><div class="asset-levels" style="display:flex;">';
            for (var n = 0; n < news.length; n++) {{
                var it = news[n] || {{}};
                var t = esc(it.title || '');
                var src = esc(it.source || '');
                if (it.source_url && /^https?:/i.test(it.source_url)) {{
                    t = '<a href="' + esc(it.source_url) + '" target="_blank" rel="noopener">' + t + '</a>';
                }}
                newsHTML += '<div class="level-row" style="flex-direction:column;align-items:flex-start;gap:2px;">' +
                    '<span class="level-val" style="font-family:inherit;">' + (n + 1) + '. ' + t + '</span>' +
                    (src ? '<span style="font-size:0.65rem;color:var(--text-dim);">' + src + '</span>' : '') +
                    '</div>';
            }}
            newsHTML += '</div></div>';
            extraHTML += newsHTML;
        }}

        dashboard.innerHTML =
            '<div class="dashboard-title">Resumen de Activos Principales</div>' +
            '<div class="asset-grid">' + cardsHTML + '</div>' +
            '<div class="chart-wrapper">' +
            '<div class="chart-label">Sesgo por Activo</div>' +
            '<canvas id="biasChart" height="160"></canvas>' +
            '</div>' + extraHTML;

        if (!window.Chart) return;

        var infos = entries.map(function(e) {{ return biasOfAsset(e[1]).info; }});
        var labels = entries.map(function(e) {{ return e[0]; }});
        var values = infos.map(function(i) {{ return i.score; }});
        var colors = infos.map(function(i) {{ return i.color; }});
        // Alpha 15% en background (más sutil)
        var bgColors = colors.map(function(c) {{ return alphaOf(c, '26'); }});

        new Chart(document.getElementById('biasChart'), {{
            type: 'bar',
            data: {{
                labels: labels,
                datasets: [{{
                    data: values,
                    backgroundColor: bgColors,
                    borderColor: colors,
                    borderWidth: 1.5,
                    borderRadius: 3
                }}]
            }},
            options: {{
                indexAxis: 'y',
                responsive: true,
                plugins: {{
                    legend: {{ display: false }},
                    tooltip: {{
                        callbacks: {{
                            label: function(ctx) {{
                                var i = infos[ctx.dataIndex] || {{ score: 0, label: 'NEUTRAL' }};
                                return ' ' + i.label + ' (' + fmtSigned(i.score) + ')';
                            }}
                        }}
                    }}
                }},
                scales: {{
                    x: {{
                        min: -100, max: 100,
                        ticks: {{ color: COLOR_TEXT_DIM, font: {{ size: 10.5 }}, stepSize: 50 }},
                        grid: {{ color: COLOR_GRID }},
                        border: {{ color: COLOR_BORDER }}
                    }},
                    y: {{
                        ticks: {{ color: cssVar('--text', '#e8eef5'), font: {{ weight: '600', size: 11.5 }} }},
                        grid: {{ color: COLOR_GRID }},
                        border: {{ color: COLOR_BORDER }}
                    }}
                }}
            }}
        }});

        // ── Rendimiento histórico (C3) ──
        if (PERF_DATA && PERF_DATA.aggregated) {{ renderPerf(PERF_DATA.aggregated); }}
    }});

    function renderPerf(p) {{
        var host = document.getElementById('dashboard');
        if (!host) return;
        var ov = p.overall || {{}};
        var ex = p.execution || {{}};
        var dirF = p.direction_filled || null;
        var dirA = p.direction_all || null;
        var hasDir = !!(dirF && typeof dirF.n === 'number');
        function pct(v) {{ return (v === null || v === undefined) ? 'n/a' : Number(v).toFixed(1) + '%'; }}
        function fmtDirRow(st) {{
            if (!st || !st.n) return 'sin datos';
            var ci = st.win_ci95 ? (' · IC95 ' + Number(st.win_ci95[0]).toFixed(1) + '–' + Number(st.win_ci95[1]).toFixed(1) + '%') : '';
            var flag = st.sample_insufficient ? ' · ⚠ muestra insuficiente (n<30)' : '';
            var nTxt = (st.n_eff !== undefined && st.n_eff !== null) ? ('n_eff=' + st.n_eff + (st.n_calls !== undefined ? '/' + st.n_calls : '')) : ('n=' + st.n);
            return 'win ' + pct(st.win_rate) + ' · loss ' + pct(st.loss_rate) + ' · flat ' + pct(st.flat_rate) +
                ' · ' + nTxt + ci + ' (win no-flat ' + pct(st.win_rate_non_flat) + ')' + flag;
        }}
        function baselineTable(st, title) {{
            if (!st || !st.n) return '';
            var bl = st.baselines || {{}};
            var rows = [
                ['Sistema', st],
                ['Siempre LONG', bl.always_long],
                ['Dirección previa', bl.previous_direction],
                ['Azar (analítico)', bl.random]
            ];
            var h = '<div class="perf-summary sub"><strong>' + title + '</strong></div>' +
                '<div class="perf-table-scroll"><table class="perf-table"><thead><tr>' +
                '<th>Base</th><th>Win</th><th>Loss</th><th>Flat</th><th>n</th>' +
                '<th>Win rate</th><th>IC95</th></tr></thead><tbody>';
            for (var i = 0; i < rows.length; i++) {{
                var label = rows[i][0];
                var r = rows[i][1];
                if (!r) continue;
                var ci = r.win_ci95 ? (r.win_ci95[0] + '%–' + r.win_ci95[1] + '%') : '—';
                var insuff = r.sample_insufficient ? ' <span style="color:var(--warning-strong)">⚠ n&lt;30</span>' : '';
                h += '<tr><td>' + label + '</td><td>' + r.win + '</td><td>' + r.loss + '</td><td>' +
                     r.flat + '</td><td>' + r.n + insuff + '</td><td>' + pct(r.win_rate) +
                     '</td><td>' + ci + '</td></tr>';
            }}
            h += '</tbody></table></div>';
            return h;
        }}

        var rmean = (ex.r_mean != null) ? ex.r_mean + 'R' : 'n/a';
        var html = '';
        html += '<div class="dashboard-title">Rendimiento Histórico (evaluado)</div>';

        var kpis = '';
        if (hasDir) {{
            var ciTxt = dirF.win_ci95 ? (' · IC95 ' + dirF.win_ci95[0] + '%–' + dirF.win_ci95[1] + '%') : '';
            var flag = dirF.sample_insufficient ? ' · ⚠ muestra insuficiente' : '';
            kpis += kpi('Win rate (fills)', pct(dirF.win_rate),
                        'win ' + dirF.win + ' · loss ' + dirF.loss + ' · flat ' + dirF.flat + ' · n=' + dirF.n + ciTxt + flag);
        }} else {{
            var total = (ov.hit || 0) + (ov.miss || 0);
            var rate = total > 0 ? ((ov.hit || 0) / total * 100) : null;
            kpis += kpi('Hit rate decisión', rate === null ? 'n/a' : rate.toFixed(1) + '%',
                        (ov.hit || 0) + ' hit / ' + (ov.miss || 0) + ' miss / ' + (ov.skip || 0) + ' skip');
        }}
        var rSub = 'n=' + (ex.n_r || 0) + ' trades cerrados';
        var barExec = ex.by_bar_interval || {{}};
        var barParts = [];
        Object.keys(barExec).forEach(function(bk) {{
            var bs = barExec[bk] || {{}};
            if (bs.n_r) barParts.push(bk + ': ' + bs.r_mean + 'R (n=' + bs.n_r + ')');
        }});
        if (barParts.length) rSub += ' · por TF: ' + barParts.join(' · ');
        kpis += kpi('R medio', rmean, rSub);
        kpis += kpi('Ejecución', 'TP1 ' + (ex.tp1 || 0) + ' · Stop ' + (ex.stop || 0),
                    'no-fill ' + (ex.no_fill || 0) + ' · sin tocar ' + (ex.none || 0));
        if (ov.calibration) {{
            kpis += kpi('Calibración',
                        (ov.calibration.probability || 0) + '% vs ' + (ov.calibration.actual || 0) + '%',
                        'prob. declarada vs acierto real' + (ov.calibration.brier != null ? ' · Brier ' + ov.calibration.brier + ' (n=' + (ov.calibration.n || 0) + ')' : ''));
        }}
        html += '<div class="perf-kpis">' + kpis + '</div>';

        if (hasDir) {{
            html += '<div class="perf-summary"><strong>Dirección (fills):</strong> ' + fmtDirRow(dirF) + '</div>';
            if (dirF.non_overlap) {{
                html += '<div class="perf-summary sub"><strong>No solapado (fills, greedy por activo):</strong> ' + fmtDirRow(dirF.non_overlap) + '</div>';
            }}
            if (dirA && typeof dirA.n === 'number') {{
                html += '<div class="perf-summary sub"><strong>Dirección (todos, incl. no_fill):</strong> ' + fmtDirRow(dirA) + '</div>';
            }}
            if (dirA && dirA.non_overlap) {{
                html += '<div class="perf-summary sub"><strong>No solapado (todos):</strong> ' + fmtDirRow(dirA.non_overlap) + '</div>';
            }}
            html += baselineTable(dirF, 'Líneas base vs sistema (fills)');
            if (dirA) html += baselineTable(dirA, 'Líneas base vs sistema (todos, incl. no_fill)');
        }}

        if (ov.calibration) {{
            var decl = Math.max(0, Math.min(100, ov.calibration.probability || 0));
            var act = Math.max(0, Math.min(100, ov.calibration.actual || 0));
            html += '<div class="calib-block">' +
                '<div class="calib-track">' +
                '<div class="calib-declared" style="width:' + decl + '%"></div>' +
                '<div class="calib-actual" style="left:' + act + '%"></div>' +
                '</div>' +
                '<div class="calib-legend">' +
                '<span><span class="calib-dot" style="background:var(--accent);opacity:0.55"></span>Probabilidad declarada: ' + decl + '%</span>' +
                '<span><span class="calib-dot" style="background:var(--warning)"></span>Acierto real: ' + act + '%</span>' +
                '</div></div>';
        }}

        if (p.bias) {{
            var bt = (p.bias.hit || 0) + (p.bias.miss || 0);
            if (bt > 0) {{
                html += '<div class="perf-summary sub">Sesgo (informativo): ' +
                        ((p.bias.hit / bt) * 100).toFixed(1) + '% · ' +
                        (p.bias.hit || 0) + ' hit / ' + (p.bias.miss || 0) + ' miss</div>';
            }}
        }}

        // v2.0: rendimiento por tramo de setup score (85+, 75-84, ...)
        if (p.by_setup_score) {{
            var sq = [];
            Object.keys(p.by_setup_score).forEach(function(k) {{
                var st = p.by_setup_score[k] || {{}};
                var tt = (st.hit || 0) + (st.miss || 0);
                if (tt > 0 && k !== 'n/d') {{
                    sq.push(k + ': ' + ((st.hit / tt) * 100).toFixed(1) + '% (n=' + tt + ')');
                }}
            }});
            if (sq.length) {{
                html += '<div class="perf-summary sub">Setup score: ' + sq.join(' · ') + '</div>';
            }}
        }}

        // Stats por activo (ranking por win rate para chart + tabla)
        var assetStats = [];
        if (p.by_asset) {{
            Object.keys(p.by_asset).forEach(function(nm) {{
                var st = p.by_asset[nm] || {{}};
                var df = (hasDir && st.direction_filled && typeof st.direction_filled.n === 'number') ? st.direction_filled : null;
                var no = (df && df.non_overlap) ? df.non_overlap : null;
                var tt = (st.hit || 0) + (st.miss || 0);
                assetStats.push({{
                    name: nm,
                    win: df ? df.win : (st.hit || 0),
                    loss: df ? df.loss : (st.miss || 0),
                    flat: df ? df.flat : 0,
                    n: df ? df.n : tt,
                    nEff: no ? no.n_eff : null,
                    rate: df ? df.win_rate : (tt > 0 ? (st.hit || 0) / tt * 100 : null),
                    ci: (df && df.win_ci95) ? df.win_ci95 : null,
                    ciEff: (no && no.win_ci95) ? no.win_ci95 : null,
                    insuff: !!(df && df.sample_insufficient),
                    stops: (st.execution && st.execution.stop) ? st.execution.stop : (st.execution ? 0 : '—'),
                    rmean: (st.execution && st.execution.r_mean != null) ? (st.execution.r_mean + 'R') : '—'
                }});
            }});
            assetStats.sort(function(a, c) {{
                var ra = a.rate === null || a.rate === undefined ? -1 : a.rate;
                var rc = c.rate === null || c.rate === undefined ? -1 : c.rate;
                return rc - ra || a.name.localeCompare(c.name);
            }});
        }}

        var rated = assetStats.filter(function(a) {{ return a.rate !== null && a.rate !== undefined && a.n > 0; }});
        if (rated.length > 0) {{
            html += '<div class="chart-wrapper" style="margin: var(--space-md) 0;">' +
                    '<div class="chart-label">Win rate por activo (fills)</div>' +
                    '<canvas id="perfAssetChart" height="140"></canvas></div>';
        }}

        if (assetStats.length > 0) {{
            if (hasDir) {{
                html += '<div class="perf-table-scroll"><table class="perf-table"><thead><tr>' +
                        '<th>Activo</th><th>Win</th><th>Loss</th><th>Flat</th><th>n</th><th>n_eff</th><th>Win rate</th><th>IC95</th><th>IC95 no-sol</th><th>R</th></tr></thead><tbody>';
                for (var i = 0; i < assetStats.length; i++) {{
                    var a = assetStats[i];
                    var rateTxt = a.rate === null || a.rate === undefined ? '—' : Number(a.rate).toFixed(1) + '%';
                    var ciTxt = a.ci ? (a.ci[0] + '%–' + a.ci[1] + '%') : '—';
                    var ciEffTxt = a.ciEff ? (a.ciEff[0] + '%–' + a.ciEff[1] + '%') : '—';
                    var nEffTxt = (a.nEff === null || a.nEff === undefined) ? '—' : a.nEff;
                    var insuff = a.insuff ? ' <span style="color:var(--warning-strong)">⚠</span>' : '';
                    html += '<tr><td>' + esc(a.name) + '</td><td>' + a.win + '</td><td>' +
                            a.loss + '</td><td>' + a.flat + '</td><td>' + a.n + insuff +
                            '</td><td>' + nEffTxt + '</td><td>' + rateTxt + '</td><td>' + ciTxt +
                            '</td><td>' + ciEffTxt + '</td><td>' + a.rmean + '</td></tr>';
                }}
                html += '</tbody></table></div>';
            }} else {{
                html += '<div class="perf-table-scroll"><table class="perf-table"><thead><tr>' +
                        '<th>Activo</th><th>Hit</th><th>Miss</th><th>Rate</th><th>Stop</th><th>R</th></tr></thead><tbody>';
                for (var j = 0; j < assetStats.length; j++) {{
                    var b = assetStats[j];
                    var legacyRate = (b.rate === null || b.rate === undefined) ? '—' : Number(b.rate).toFixed(0) + '%';
                    html += '<tr><td>' + esc(b.name) + '</td><td>' + b.win + '</td><td>' +
                            b.loss + '</td><td>' + legacyRate + '</td><td>' + b.stops + '</td><td>' + b.rmean + '</td></tr>';
                }}
                html += '</tbody></table></div>';
            }}
        }}
        host.insertAdjacentHTML('beforeend', html);

        if (window.Chart && rated.length > 0) {{
            var cnt = document.getElementById('perfAssetChart');
            if (cnt) {{
                var dcolors = rated.map(function(a) {{ return a.rate >= 55 ? COLOR_BULL : (a.rate <= 45 ? COLOR_BEAR : COLOR_NEUTRAL); }});
                new Chart(cnt, {{
                    type: 'bar',
                    data: {{
                        labels: rated.map(function(a) {{ return a.name; }}),
                        datasets: [{{
                            data: rated.map(function(a) {{ return Number(Number(a.rate).toFixed(1)); }}),
                            backgroundColor: dcolors.map(function(c) {{ return alphaOf(c, '26'); }}),
                            borderColor: dcolors,
                            borderWidth: 1.5,
                            borderRadius: 3
                        }}]
                    }},
                    options: {{
                        indexAxis: 'y',
                        responsive: true,
                        plugins: {{
                            legend: {{ display: false }},
                            tooltip: {{
                                callbacks: {{
                                    label: function(ctx) {{
                                        var a = rated[ctx.dataIndex] || {{}};
                                        return ' ' + Number(a.rate || 0).toFixed(1) + '% (win ' + a.win + ' / loss ' + a.loss + ' / flat ' + a.flat + ', n=' + a.n + ')';
                                    }}
                                }}
                            }}
                        }},
                        scales: {{
                            x: {{
                                min: 0, max: 100,
                                ticks: {{ color: COLOR_TEXT_DIM, font: {{ size: 10.5 }}, stepSize: 25 }},
                                grid: {{ color: COLOR_GRID }},
                                border: {{ color: COLOR_BORDER }}
                            }},
                            y: {{
                                ticks: {{ color: cssVar('--text', '#e8eef5'), font: {{ weight: '600', size: 11.5 }} }},
                                grid: {{ color: COLOR_GRID }},
                                border: {{ color: COLOR_BORDER }}
                            }}
                        }}
                    }}
                }});
            }}
        }}
    }}

    // Section card wrapper - finds major H2s and wraps them + following content into section-cards
    function wrapSectionsInCards() {{
        var content = document.getElementById('main-content');
        if (!content) return;

        var allHeadings = Array.from(content.querySelectorAll('h2'));
        if (allHeadings.length === 0) return;

        // Demote sub-H2s to H3s so they stay inside their parent section card
        allHeadings.forEach(function(h2, idx) {{
            var text = h2.textContent.trim();
            var isMain = idx === 0 || /^\\d+[.)]/.test(text) || /^Sesgo/i.test(text) || /^Informe/i.test(text);
            if (!isMain) {{
                var h3 = document.createElement('h3');
                h3.className = 'sub-section-title';
                h3.innerHTML = h2.innerHTML;
                if (h2.id) h3.id = h2.id;
                h2.parentNode.replaceChild(h3, h2);
            }}
        }});

        // Now wrap remaining main H2s into section cards
        var mainHeadings = Array.from(content.querySelectorAll('h2'));
        mainHeadings.forEach(function(h2) {{
            var card = document.createElement('div');
            card.className = 'section-card';

            var header = document.createElement('div');
            header.className = 'section-header';

            var title = document.createElement('h2');
            title.className = 'section-title';

            var text = h2.textContent.trim();
            var badgeText = 'INFORME';
            var match = text.match(/^(\\d+)[.)]\\s*(.+)/);
            if (match) {{
                badgeText = 'SECCIÓN ' + match[1];
                title.textContent = match[2];
            }} else {{
                title.textContent = text;
            }}

            title.id = h2.id || text.toLowerCase().replace(/[^a-z0-9]+/g, '-');

            var badge = document.createElement('span');
            badge.className = 'section-badge';
            badge.textContent = badgeText;

            header.appendChild(title);
            header.appendChild(badge);
            card.appendChild(header);

            var sectionContent = document.createElement('div');
            sectionContent.className = 'section-content';

            var node = h2.nextSibling;
            while (node && !(node.nodeType === 1 && node.tagName === 'H2')) {{
                var next = node.nextSibling;
                sectionContent.appendChild(node);
                node = next;
            }}

            card.appendChild(sectionContent);
            h2.parentNode.insertBefore(card, h2);
            h2.remove();
        }});
    }}

    // Toggle asset levels expand/collapse
    function toggleAssetLevels(btn) {{
        var card = btn.closest('.asset-card');
        if (!card) return;
        var expanded = card.classList.toggle('expanded');
        btn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
        var label = btn.querySelector('span');
        if (label) label.textContent = expanded ? 'Ocultar niveles' : 'Ver niveles';
    }}

    // Scroll progress indicator
    function initScrollProgress() {{
        var progressBar = document.getElementById('scrollProgress');
        if (!progressBar) return;

        window.addEventListener('scroll', function() {{
            var scrollTop = window.scrollY;
            var docHeight = document.documentElement.scrollHeight - window.innerHeight;
            var progress = docHeight > 0 ? scrollTop / docHeight : 0;
            progressBar.style.transform = 'scaleX(' + Math.min(1, Math.max(0, progress)) + ')';
        }}, {{ passive: true }});
    }}

    // Keyboard shortcuts
    function initKeyboardShortcuts() {{
        var cards = Array.from(document.querySelectorAll('.section-card'));
        var currentIndex = -1;

        document.addEventListener('keydown', function(e) {{
            // Ignore if typing in input
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

            switch (e.key.toLowerCase()) {{
                case 'n': // Next section
                    e.preventDefault();
                    if (currentIndex < cards.length - 1) {{
                        currentIndex++;
                        cards[currentIndex].scrollIntoView({{ behavior: 'smooth', block: 'start' }});
                    }}
                    break;
                case 'p': // Previous section
                    e.preventDefault();
                    if (currentIndex > 0) {{
                        currentIndex--;
                        cards[currentIndex].scrollIntoView({{ behavior: 'smooth', block: 'start' }});
                    }}
                    break;
                case 't': // Top
                    e.preventDefault();
                    window.scrollTo({{ top: 0, behavior: 'smooth' }});
                    currentIndex = -1;
                    break;
                case 'c': // Collapse/expand all asset cards
                    e.preventDefault();
                    var assetCards = document.querySelectorAll('.asset-card');
                    var anyExpanded = Array.from(assetCards).some(function(c) {{ return c.classList.contains('expanded'); }});
                    assetCards.forEach(function(card) {{
                        card.classList.toggle('expanded', !anyExpanded);
                    }});
                    break;
            }}
        }});
    }}

    // Initialize all on DOMContentLoaded (sin sidebar)
    document.addEventListener('DOMContentLoaded', function() {{
        try {{ initScrollProgress(); }} catch(e) {{}}
        try {{ initKeyboardShortcuts(); }} catch(e) {{}}
    }});
</script>
</body>
</html>"""


def _extract_brief_json(brief_text: str) -> str:
    """Extrae el bloque ```json del brief. Retorna 'null' si no encuentra o no es parseable."""
    match = re.search(r"```json\s*(\{.*?\})\s*```", brief_text, re.DOTALL)
    if not match:
        return "null"
    try:
        parsed = json.loads(match.group(1))
        return json.dumps(parsed)
    except Exception:
        return "null"


def normalize_ai_label(ai_provider: str, ai_model: str) -> str:
    """Normaliza una etiqueta legible de proveedor/modelo."""
    provider_map = {
        "gemini": "Gemini",
    }
    provider_label = provider_map.get((ai_provider or "").lower(),
                                      ai_provider or "IA")
    if ai_model:
        return f"{provider_label} ({ai_model})"
    return provider_label


def infer_market_bias(brief_text: str) -> str:
    """Intenta extraer el sesgo dominante del brief."""
    fixed_field_match = re.search(
        r"(?im)^\s*\*\*Sesgo del mercado:\*\*\s*(alcista|bajista|neutral)\s*$",
        brief_text,
    )
    if fixed_field_match:
        value = fixed_field_match.group(1).strip().lower()
        return {
            "alcista": "Sesgo Alcista",
            "bajista": "Sesgo Bajista",
            "neutral": "Sesgo Neutral",
        }[value]

    patterns = [
        (r"(?im)\bbias:\s*(long|alcista)\b", "Sesgo Alcista"),
        (r"(?im)\bbias:\s*(short|bajista)\b", "Sesgo Bajista"),
        (r"(?im)\bbias:\s*(neutral)\b", "Sesgo Neutral"),
        (r"(?im)\bsesgo(?: agregado)?(?: del sistema)?\s*:\s*(alcista)\b", "Sesgo Alcista"),
        (r"(?im)\bsesgo(?: agregado)?(?: del sistema)?\s*:\s*(bajista)\b", "Sesgo Bajista"),
        (r"(?im)\bsesgo(?: agregado)?(?: del sistema)?\s*:\s*(neutral)\b", "Sesgo Neutral"),
        (r"(?im)\brisk-on\b", "Sesgo Alcista"),
        (r"(?im)\brisk-off\b", "Sesgo Bajista"),
    ]
    for pattern, label in patterns:
        if re.search(pattern, brief_text):
            return label

    lowered = brief_text.lower()
    bullish_terms = [" alcista", " bullish", " long", " risk-on", " compra", " continuacion alcista"]
    bearish_terms = [" bajista", " bearish", " short", " risk-off", " venta", " continuacion bajista"]
    bullish_score = sum(lowered.count(term) for term in bullish_terms)
    bearish_score = sum(lowered.count(term) for term in bearish_terms)

    if bullish_score >= bearish_score + 2:
        return "Sesgo Alcista"
    if bearish_score >= bullish_score + 2:
        return "Sesgo Bajista"
    return "Sesgo Neutral"


def extract_fixed_field(brief_text: str, field_name: str) -> str | None:
    """Extrae un campo fijo Markdown del tipo **Campo:** valor."""
    pattern = rf"(?im)^\s*\*\*{re.escape(field_name)}:\*\*\s*(.+?)\s*$"
    match = re.search(pattern, brief_text)
    return match.group(1).strip() if match else None


def infer_market_leader(brief_text: str) -> str:
    """Extrae el mercado líder desde campo fijo o heurística básica."""
    fixed_value = extract_fixed_field(brief_text, "Mercado lider")
    if fixed_value:
        return fixed_value

    patterns = [
        (r"(?im)\bmercado lider\s*:\s*(btc)\b", "BTC"),
        (r"(?im)\bmercado lider\s*:\s*(nasdaq)\b", "Nasdaq"),
        (r"(?im)\bmercado lider\s*:\s*(sp500|s&p 500)\b", "SP500"),
        (r"(?im)\bmercado lider\s*:\s*(gold|oro)\b", "Gold"),
        (r"(?im)\bmercado lider\s*:\s*(oil|crude oil|wti)\b", "Oil"),
        (r"(?im)\bmercado lider\s*:\s*(dxy)\b", "DXY"),
        (r"(?im)\bmercado lider\s*:\s*(vix)\b", "VIX"),
        (r"(?im)\bmercado lider\s*:\s*(mixto)\b", "Mixto"),
        (r"(?im)\b(indices tecnologicos|nasdaq).+lider", "Nasdaq"),
        (r"(?im)\bbtc.+lider", "BTC"),
    ]
    for pattern, label in patterns:
        if re.search(pattern, brief_text):
            return label

    return "Mixto"


def extract_original_title(brief_text: str) -> str:
    """Extrae el primer heading del brief si existe."""
    for line in brief_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return "Informe Institucional de Mercado"


def decorate_brief(brief_text: str, ai_label: str,
                   prompt_version: str = "",
                   is_fallback: bool = False,
                   primary_label: str = "") -> tuple[str, dict]:
    """Inyecta un encabezado corto con sesgo, IA y versión del prompt
    sin perder el título original.
    Si is_fallback=True, inserta también un callout de modo de contingencia."""
    bias_title = infer_market_bias(brief_text)
    bias_value = bias_title.replace("Sesgo ", "")
    market_leader = infer_market_leader(brief_text)
    original_title = extract_original_title(brief_text)
    report_title = f"{bias_title} | Analizado con {ai_label}"

    lines = brief_text.splitlines()

    fields_to_remove = {"Informe base", "Sesgo del mercado",
                        "Mercado lider", "IA de analisis",
                        "Versión prompt", "Version prompt"}
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        should_skip = False
        for field_name in fields_to_remove:
            if re.match(rf"(?im)^\s*\*\*{re.escape(field_name)}:\*\*\s*.+$", stripped):
                should_skip = True
                break
        if not should_skip:
            cleaned_lines.append(line)
    lines = cleaned_lines

    title_index = None
    for i, line in enumerate(lines):
        if line.strip().startswith("#"):
            title_index = i
            break

    if title_index is not None:
        original_heading = lines[title_index]
        heading_prefix = original_heading.split(" ")[0]
        lines[title_index] = f"{heading_prefix} {report_title}"
        insert_at = title_index + 1
        while insert_at < len(lines) and not lines[insert_at].strip():
            insert_at += 1
        header_lines = [
            f"**Informe base:** {original_title}",
            f"**Sesgo del mercado:** {bias_value}",
            f"**Mercado lider:** {market_leader}",
            f"**IA de analisis:** {ai_label}",
        ]
        if prompt_version:
            header_lines.append(f"**Versión prompt:** {prompt_version}")
        header_lines.append("")
        if is_fallback and primary_label:
            header_lines.append(
                f"> ⚠️ **Modo de contingencia** · Informe generado con "
                f"**{ai_label}** por indisponibilidad del primario **{primary_label}**."
            )
            header_lines.append("")
        lines[insert_at:insert_at] = header_lines
    else:
        base = [
            f"## {report_title}",
            f"**Informe base:** {original_title}",
            f"**Sesgo del mercado:** {bias_value}",
            f"**Mercado lider:** {market_leader}",
            f"**IA de analisis:** {ai_label}",
        ]
        if prompt_version:
            base.append(f"**Versión prompt:** {prompt_version}")
        base.append("")
        if is_fallback and primary_label:
            base.append(
                f"> ⚠️ **Modo de contingencia** · Informe generado con "
                f"**{ai_label}** por indisponibilidad del primario **{primary_label}**."
            )
            base.append("")
        lines = base + lines

    decorated_text = "\n".join(lines)
    metadata = {
        "bias_title": bias_title,
        "bias_value": bias_value,
        "market_leader": market_leader,
        "original_title": original_title,
        "report_title": report_title,
        "ai_label": ai_label,
        "prompt_version": prompt_version,
    }
    return decorated_text, metadata


def markdown_to_html(md_text: str) -> str:
    """Conversión básica de Markdown a HTML sin dependencias extra."""
    html = md_text

    # Escapar HTML crudo ANTES de las transformaciones: la IA (o contenido
    # externo inyectado vía prompt) nunca debe emitir markup ejecutable.
    html = html.replace("&", "&amp;")
    html = html.replace("<", "&lt;")
    html = html.replace(">", "&gt;")

    # Headers
    # Secciones numeradas "### 1. TITULO" (formato v1.5) se promueven a h2
    # para que wrapSectionsInCards las convierta en section-cards.
    html = re.sub(r"^#### (.+)$", r"<h4>\1</h4>", html, flags=re.MULTILINE)
    html = re.sub(r"^###\s+(\d{1,2})[.)]\s+(.+)$", r"<h2>\1. \2</h2>", html, flags=re.MULTILINE)
    html = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html, flags=re.MULTILINE)
    html = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html, flags=re.MULTILINE)
    html = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html, flags=re.MULTILINE)

    # Bold y italic
    html = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", html)
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html)

    # Inline code
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)

    # Horizontal rules
    html = re.sub(r"^-{3,}$", "<hr>", html, flags=re.MULTILINE)
    html = re.sub(r"^={3,}$", "<hr>", html, flags=re.MULTILINE)

    # Blockquotes ("> " ya fue escapado a "&gt; ")
    html = re.sub(r"^&gt; (.+)$", r"<blockquote>\1</blockquote>",
                  html, flags=re.MULTILINE)

    # Tables (básico)
    lines = html.split("\n")
    in_table = False
    table_lines = []
    new_lines = []

    for line in lines:
        stripped = line.strip()
        if "|" in stripped and stripped.startswith("|"):
            if re.match(r"^\|[\s\-:|]+\|$", stripped):
                continue  # separator row
            if not in_table:
                in_table = True
                table_lines = []
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            if not table_lines:
                row = "<tr>" + \
                    "".join(f"<th>{c}</th>" for c in cells) + "</tr>"
            else:
                row = "<tr>" + \
                    "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
            table_lines.append(row)
        else:
            if in_table:
                new_lines.append('<div class="table-wrapper"><table><thead>' + table_lines[0] + "</thead><tbody>" +
                                 "".join(table_lines[1:]) + "</tbody></table></div>")
                in_table = False
                table_lines = []
            # Bullet points
            bullet_match = re.match(r"^(\s*)[-•] (.+)$", stripped)
            if bullet_match:
                new_lines.append(f"<li>{bullet_match.group(2)}</li>")
            elif stripped:
                # No envolver headers, blockquotes, tables, hr en <p>
                if not (stripped.startswith("<h") or
                        stripped.startswith("<blockquote") or
                        stripped.startswith("<table") or
                        stripped.startswith("<hr") or
                        stripped.startswith("<ul") or
                        stripped.startswith("<ol")):
                    new_lines.append(f"<p>{stripped}</p>")
                else:
                    new_lines.append(stripped)
            else:
                new_lines.append("")

    if in_table:
        new_lines.append('<div class="table-wrapper"><table><thead>' + table_lines[0] + "</thead><tbody>" +
                         "".join(table_lines[1:]) + "</tbody></table></div>")

    html = "\n".join(new_lines)

    # Agrupar <li> consecutivos en <ul>
    html = re.sub(r"((?:<li>.+?</li>\n?)+)", r"<ul>\1</ul>", html)

    return html


def save_html(
    brief_text: str,
    output_dir: str,
    report_title: str,
    ai_label: str,
    open_browser: bool = True,
    is_fallback: bool = False,
    primary_label: str = "",
    structured: dict | None = None,
    perf: dict | None = None,
    now_utc: datetime | None = None,
) -> str:
    """
    Guarda el brief como HTML y opcionalmente lo abre en el navegador.

    Returns:
        Ruta del archivo generado
    """
    header_subtitle = build_header_subtitle(now_utc)
    # Fecha plana para el <title>, tomada de la sesión fijada al inicio.
    snap = session_snapshot(now_utc)
    ref_date = snap["date"]
    tab_date = (f"{ref_date.day:02d} de {SPANISH_MONTHS[ref_date.month]} "
                f"{ref_date.year}")

    filename = dated_name("brief", "html", now_utc=now_utc)
    filepath = os.path.join(output_dir, filename)

    # Banner de contingencia (vacío en ejecución normal)
    if is_fallback and primary_label:
        fallback_banner = (
            f'            <div class="fallback-banner">'
            f'⚠️ <span><strong>Modo de contingencia</strong> · '
            f'Generado con <strong>{ai_label}</strong> por '
            f'indisponibilidad del primario <strong>{primary_label}</strong>.</span>'
            f'</div>'
        )
    else:
        fallback_banner = ""

    # BRIEF_DATA: priorizar el structured normalizado (esquema rico) para que el
    # dashboard de sesgo se renderice siempre.
    if structured:
        try:
            brief_json = json.dumps(structured, ensure_ascii=False, default=str)
        except Exception:
            brief_json = _extract_brief_json(brief_text)
    else:
        brief_json = _extract_brief_json(brief_text)
    # Evitar breakout del <script>: "</..." dentro de strings JSON.
    brief_json = brief_json.replace("</", "<\\/")

    # Payload de rendimiento histórico (C3) — opcional, ligero.
    if perf:
        try:
            perf_json = json.dumps(perf, ensure_ascii=False, default=str)
        except Exception:
            perf_json = "null"
    else:
        perf_json = "null"
    perf_json = perf_json.replace("</", "<\\/")

    html_content = markdown_to_html(brief_text)
    full_html = HTML_TEMPLATE.format(
        date=tab_date,
        header_subtitle=header_subtitle,
        fallback_banner=fallback_banner,
        content=html_content,
        report_title=html_escape(report_title),
        ai_label=html_escape(ai_label),
        brief_json=brief_json,
        perf_json=perf_json,
    )

    os.makedirs(output_dir, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(full_html)

    logger.info(f"✓ HTML guardado: {filepath}")

    if open_browser:
        webbrowser.open(f"file:///{filepath.replace(os.sep, '/')}")
        logger.info("✓ Brief abierto en navegador")

    return filepath


def save_markdown(brief_text: str, output_dir: str,
                  now_utc: datetime | None = None) -> str:
    """Guarda el brief como archivo Markdown (fecha + sesión)."""
    filename = dated_name("brief", "md", now_utc=now_utc)
    filepath = os.path.join(output_dir, filename)

    os.makedirs(output_dir, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(brief_text)

    logger.info(f"✓ Markdown guardado: {filepath}")
    return filepath


# ═══════════════════════════════════════════════════════
# TELEGRAM
# ═══════════════════════════════════════════════════════

def send_telegram_html(html_path: str, caption: str, bot_token: str, chat_id: str) -> bool:
    """
    Envía el HTML por Telegram como documento con caption corto.
    """
    if not bot_token or not chat_id:
        logger.warning("⚠ Telegram no configurado (falta BOT_TOKEN o CHAT_ID)")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendDocument"
    safe_caption = caption[:1024]

    try:
        with open(html_path, "rb") as f:
            files = {"document": (os.path.basename(html_path), f, "text/html")}
            data = {
                "chat_id": chat_id,
                "caption": safe_caption,
                "disable_content_type_detection": False,
            }
            resp = requests.post(url, data=data, files=files, timeout=60)

        if resp.status_code == 200:
            logger.info("✓ HTML enviado por Telegram")
            return True

        logger.error(f"✗ Telegram error: {resp.status_code} — {resp.text}")
        return False
    except Exception as e:
        logger.error(f"✗ Error enviando HTML a Telegram: {e}")
        return False


# ═══════════════════════════════════════════════════════
# DISPATCHER
# ═══════════════════════════════════════════════════════

def deliver_brief(brief_text: str, method: str, config: dict) -> dict:
    """
    Entrega el brief según el método configurado.

    Args:
        brief_text: El briefing en Markdown
        method: "html", "telegram", o "both"
        config: Diccionario con las configuraciones necesarias

    Returns:
        Dict con resultados de cada delivery
    """
    results = {}
    is_fallback = config.get("is_fallback", False)
    primary_label = config.get("primary_label", "")
    ai_label = normalize_ai_label(
        config.get("ai_provider", ""),
        config.get("ai_model", ""),
    )
    final_brief, metadata = decorate_brief(
        brief_text, ai_label,
        prompt_version=config.get("prompt_version", ""),
        is_fallback=is_fallback,
        primary_label=primary_label,
    )
    results["report_title"] = metadata["report_title"]

    run_utc = config.get("run_utc")
    if isinstance(run_utc, str):
        try:
            run_utc = datetime.fromisoformat(run_utc.replace("Z", "+00:00"))
        except ValueError:
            run_utc = None
    # Siempre guardar el Markdown como respaldo
    if run_utc is not None:
        md_path = save_markdown(
            final_brief, config.get("output_dir", "output"), now_utc=run_utc)
    else:
        md_path = save_markdown(final_brief, config.get("output_dir", "output"))
    results["markdown"] = md_path

    should_generate_html = method in ("html", "telegram", "both")
    open_browser = (
        method in ("html", "both") and bool(config.get("open_browser", True))
    )

    html_path = None
    if should_generate_html:
        html_path = save_html(
            final_brief,
            config.get("output_dir", "output"),
            report_title=metadata["report_title"],
            ai_label=ai_label,
            open_browser=open_browser,
            is_fallback=is_fallback,
            primary_label=primary_label,
            structured=config.get("structured"),
            perf=config.get("perf"),
            now_utc=run_utc,
        )
        results["html"] = html_path

    if method in ("telegram", "both"):
        caption = metadata["report_title"]
        if is_fallback:
            caption = f"⚠️ [CONTINGENCIA] {caption}"
        tg_ok = send_telegram_html(
            html_path,
            caption,
            config.get("telegram_token", ""),
            config.get("telegram_chat_id", ""),
        )
        results["telegram"] = "enviado" if tg_ok else "error"

    return results

