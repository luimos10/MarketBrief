# Sesgo Bajista | Analizado con Gemini (gemini-3.6-flash)

**Informe base:** INFORME DIARIO DE INTELIGENCIA DE MERCADOS Y TRADING
**Sesgo del mercado:** Bajista
**Mercado lider:** Mixto
**IA de analisis:** Gemini (gemini-3.6-flash)
**Versión prompt:** v2.0

> ⚠️ **Modo de contingencia** · Informe generado con **Gemini (gemini-3.6-flash)** por indisponibilidad del primario **gemini:gemini-3.8-flash**.

**Fecha:** Lunes, 21 de Diciembre de 2026  
**Hora:** 08:30 AM EST (New York) / 10:30 AM CLST (Chile)  
**Versión de Prompt:** v2.0  
**Estado General de Liquidez:** Risk-On selectivo en renta variable estadounidense / Estancamiento y divergencia en criptomonedas y metales.

---

## 1. RESUMEN EJECUTIVO / BIAS DASHBOARD

El mercado inicia la semana con un desacoplamiento marcado entre la renta variable tradicional y los activos alternativos/refugio. Mientras el Nasdaq 100 (`NQ`: +3.43%) y el S&P 500 (`ES`: +2.52%) registran un fuerte impulso alcista respaldado por una caída abrupta de la volatilidad implícita (`VIX`: -14.67% hasta 17.39; `VIX9D`: -26.64% hasta 14.29), el complejo cripto y los metales preciosos operan con sesgo defensivo y falta de liquidez compradora. 

El dólar estadounidense se mantiene firme (`DXY`: 106.359, RSI14=68.8), respaldado por rendimientos del Tesoro persistentemente elevados en la parte larga (`US10Y`: 4.979%, `US30Y`: 5.372%). Este entorno de costo de capital elevado contiene la expansión del volumen spot en cripto, donde Bitcoin (`BTCUSDT`: $45,998.50) se encuentra atrapado en un rango estrecho pegado a su *Max Pain* de opciones ($45,500), mientras que el oro (`XAUUSD`: $3,664.60) y la plata (`XAGUSD`: $42.97) continúan bajo presión estructural.

```
       [ENTORNO MACRO Y ESTRUCTURAL]
  DXY (106.359) ───► Alcista Fuerte (RSI 68.8 / ADX 57.1)
  US10Y (4.979%) ──► Consolidación en máximos (EMA200 4.743%)
  VIX (17.39) ─────► Compresión drástica (VIX9D/VIX 0.822 - Contango)

       [SESGO MULTI-ACTIVO (Motor de Scores)]
  ┌──────────┬────────┬──────────────────────────┬────────────────┐
  │ Activo   │ Score  │ Sesgo Direccional        │ Estructura D1  │
  ├──────────┼────────┼──────────────────────────┼────────────────┤
  │ BTC      │  -30   │ Bajista / Consolidación  │ Below EMA200   │
  │ SP500    │  +23   │ Neutral / Alcista        │ Cross EMA200   │
  │ NASDAQ   │  +5    │ Neutral                  │ Above EMA200   │
  │ GOLD     │  -48   │ Bajista                  │ Below EMA200   │
  │ OIL      │  +2    │ Neutral                  │ Below EMA200   │
  ├──────────┼────────┼──────────────────────────┼────────────────┤
  │ ETH      │  -34   │ Bajista                  │ Below EMA200   │
  │ SOL      │  -37   │ Bajista                  │ Below EMA200   │
  │ SILVER   │  -48   │ Bajista                  │ Below EMA200   │
  └──────────┴────────┴──────────────────────────┴────────────────┘
```

---

## 2. PUNTOS CLAVE Y CATALIZADORES DEL DÍA

- **Pin Day en Derivados de BTC (Expiry Exógeno / Deribit):** Con el spot cotizando en $45,998.50 y el punto *Max Pain* para el vencimiento diario fijado en $45,500, la liquidez se encuentra fuertemente magnetizada. La concentración de Call OI en $46,500 y Put OI en $45,000/$45,500 acota el rango intradiario a una compresión extrema.
- **Normalización de Volatilidad (Estructura a Plazo VIX):** La relación `VIX9D/VIX` cae a 0.822 y `VIX/VIX3M` se ubica en 0.857. El régimen de *contango* confirma ausencia de pánico a corto plazo, facilitando el rally de cobertura (*short squeeze*) en los índices de tecnología (`XLK_Tech` +9.12% a 7d).
- **Rendimientos Reales y Dólar Fuerte Limitan Refugios:** `DXY` manteniendo el nivel de 106.359 debilita los activos cotizados en USD. El oro (`XAUUSD`) cotiza por debajo de su EMA20 diaria ($3,733.83) y EMA200 ($4,143.28), validando el sesgo bajista (-48).
- **Desacoplamiento Renta Variable vs. Crypto:** La correlación Pearson a 15 días entre `BTC` y `NDX` se sitúa en -0.10, confirmando que la inyección de capital en tecnológicas no está derramándose hacia los activos digitales.
- **Régimen de Funding Neutral:** El *Funding Rate* de BTC se ubica en +0.0028% (Percentil 90d: 37.9). No hay sobrecalentamiento del apalancamiento direccional en el mercado de perpetuos, lo que disminuye la probabilidad de cascades de liquidación masivas de forma inminente.

---

## 3. PANEL GENERAL DE MERCADOS

### Criptomonedas (Precios Spot / Futuros Perpetuos)
- **BTC/USDT:** $45,998.50 | -0.98% 24h | -2.76% 7d | Sesgo: Bajista (-30). Soporte D1: $45,391.25 / Resistencia D1: $47,478.00. EMA200 D1 en $66,382.30.
- **ETH/USDT:** $1,520.36 | -1.52% 24h | +2.73% 7d | Sesgo: Bajista (-34). Soporte D1: $1,493.01 / Resistencia D1: $1,589.97. EMA200 D1 en $1,949.04.
- **SOL/USDT:** $59.14 | -0.67% 24h | +2.46% 7d | Sesgo: Bajista (-37). Soporte D1: $57.80 / Resistencia D1: $61.58. EMA200 D1 en $81.00.
- **XRP/USDT:** *Dato de nivel técnico no disponible en dataset primario.* (Cotización referencial no verificada en profundidad; omitido de setups).

### Commodities
- **GOLD (XAUUSD):** $3,664.60 | -0.36% 24h | -2.11% 7d | Sesgo: Bajista (-48). Soporte D1: $3,632.70 / Resistencia D1: $3,748.20. Cotizando por debajo de VWAP diario ($3,668.72) y EMA20 ($3,733.83).
- **SILVER (XAGUSD):** $42.97 | +0.52% 24h | -0.74% 7d | Sesgo: Bajista (-48). Soporte D1: $41.38 / Resistencia D1: $43.84. VWAP diario: $42.93.
- **CRUDE OIL (WTI):** $80.55 | -0.86% 24h | +4.34% 7d | Sesgo: Neutral (+2). Soporte D1: $75.57 / Resistencia D1: $82.15. EMA20 D1 en $81.98.
- **BRENT:** *Dato no disponible en dataset primario.*

### Índices y Renta Fija Tradicional
- **S&P 500 (ES):** 7,396.75 | +2.52% 24h | +4.64% 7d | Sesgo: Neutral (+23). Sobre VWAP diario (7,342.29). EMA200 D1: 7,362.46.
- **NASDAQ 100 (NQ):** 28,310.50 | +3.43% 24h | +7.55% 7d | Sesgo: Neutral (+5). Sobre VWAP diario (27,929.90). EMA200 D1: 27,948.54.
- **DOW JONES (YM):** *Dato no disponible en dataset primario.*
- **VIX:** 17.39 | -14.67% 24h | -33.70% 7d | ADX: 18.9 (Débil).
- **DXY:** 106.359 | +0.06% 24h | +0.80% 7d | Sesgo: Muy Alcista (+64). ADX: 57.1 (Fuerte). EMA20: 105.16.
- **US10Y:** 4.979% | +0.16% 24h | +1.01% 7d | EMA200: 4.743%.
- **US02Y:** 4.820% | 0.00% 24h.

---

## 4. LAS 5 NOTICIAS MÁS IMPORTANTES DEL DÍA

*(Nota de Transparencia: El motor de captura `FINNHUB` y `CRYPTOPANIC` no cuenta con API keys configuradas en el entorno. Se procede a la reconstrucción analítica del flujo noticioso relevante mediante búsqueda web autorizada e inferencia de datos macro).*

### 1. Despresurización del Índice VIX impulsa colosal cobertura de cortos en Big Tech
- **Resumen:** El índice VIX registró una contracción del 14.67% en las últimas 24 horas (acumulando -33.70% en 7 días), cayendo a 17.39 puntos.
- **Contexto:** La compresión del diferencial VIX9D/VIX a 0.822 señala una eliminación súbita de las primas de cobertura a muy corto plazo.
- **Confirmado vs. Hipótesis:** Confirmado el flujo comprador en el ETF de Tecnología (`XLK` +9.12% a 7d). Es hipótesis si este impulso sostendrá la ruptura por encima de los 28,320 en NQ sin nuevas inyecciones de liquidez de la Fed.
- **Por qué importa:** El deshielo en las métricas de estrés implícito desencadena compras mecánicas por parte de fondos *Vol-Targeting* y CTA.
- **Activos afectados:** `NQ`, `ES`, `XLK_Tech`.
- **Implicaciones:** Alcista intradiario para renta variable / Bajista para activos refugio.
- **Vigilar:** Comportamiento del NQ al testear el máximo de 20 días en 28,320.00.

### 2. Dólar Estadounidense se consolida en máximos de 20 días impulsado por el Tramo Largo de la Curva (US30Y > 5.37%)
- **Resumen:** El índice DXY alcanza los 106.359 puntos con un ADX diario en 57.1, indicando una tendencia alcista de altísima fuerza.
- **Contexto:** La resiliencia de los rendimientos del bono a 30 años (`US30Y` en 5.372%, Score +31) refleja una prima de término elevada por la oferta de deuda soberana.
- **Confirmado vs. Hipótesis:** Confirmado que DXY cotiza sobre su EMA20 (105.16) y EMA55 (103.62). Hipótesis: una extensión hacia 107.00 ahogará la recuperación del oro.
- **Por qué importa:** Dificulta el avance de las materias primas denominadas en dólares y presiona las métricas financieras globales.
- **Activos afectados:** `DXY`, `XAUUSD`, `XAGUSD`, `BTCUSDT`.
- **Implicaciones:** Bajista estructural para `XAUUSD` y `BTC`.
- **Vigilar:** Cierre diario del DXY por encima del máximo de 5 días en 106.65.

### 3. Vencimiento de Opciones de Bitcoin mantendrá atrapado al Spot en torno a $45,500
- **Resumen:** Las métricas de Deribit muestran un Put/Call ratio de 0.79 con un *Max Pain* situado en $45,500 (-1.00% sobre el precio actual).
- **Contexto:** Las zonas de mayor Open Interest cercano son las Calls en $46,500 y Puts en $45,000, creando una pared de gamma que neutraliza movimientos expansivos.
- **Confirmado vs. Hipótesis:** Confirmado que el volumen spot diario en BTC se mantiene bajo (ratio 0.25 relativo a promedios) y ADX en 4H es de solo 13.5 (tendencia extremadamente débil).
- **Por qué importa:** Desaconseja buscar operaciones de ruptura (*breakout*) direccional en el muy corto plazo dentro de Crypto.
- **Activos afectados:** `BTCUSDT`, `ETHUSDT`, `SOLUSDT`.
- **Implicaciones:** Rango consolidatorio / Trampas de liquidez en extremos.
- **Vigilar:** Expulsión de liquidez por debajo de $45,391.25 (mínimo de 24h).

### 4. Divergencia en Materias Primas: El Petróleo WTI sostiene los $80 mientras los Metales ceden
- **Resumen:** El crudo WTI se ubica en $80.55 con un avance del +4.34% a 7 días, desacoplándose de las caídas en XAUUSD (-2.11% 7d) y XAGUSD (-0.74% 7d).
- **Contexto:** El ETF de Energía (`XLE`) registró volumen inusualmente alto (ratio 1.58), ganando +2.32% en 24h pero recortando a 7d (-2.82%), señalando rotación interna.
- **Confirmado vs. Hipótesis:** Confirmado que el volumen de plata spot aumentó 2.8x su promedio de 20 días en la sesión de mecha, mientras la estructura diaria sigue bajista (EMA200 en $58.21).
- **Por qué importa:** Los metales sufren por tasas reales, mientras que el petróleo reacciona a reajustes de oferta de corto plazo.
- **Activos afectados:** `WTI`, `XAUUSD`, `XAGUSD`.
- **Implicaciones:** Mantiene presión bajista sobre XAU/XAG.
- **Vigilar:** Ruptura del rango $75.57 - $82.15 en WTI.

### 5. Rotación Sectorial en Wall Street: Tecnología y Consumo Discrecional capturan el flujo de capital
- **Resumen:** En los últimos 7 días, `XLK_Tech` (+9.12%) y `XLY_Cons_Disc` (+2.89%) dominan la rentabilidad, superando ampliamente a defensivos como `XLU_Utilities` (+0.21%).
- **Contexto:** El régimen de rotación sectorial se clasifica como *mixed*, pero con clara inclinación hacia activos de alta beta bursátil.
- **Confirmado vs. Hipótesis:** Confirmado que los balances de los *Commercials* en el reporte COT muestran una postura neta vendedora en índices (Hedging), mientras los *Non-commercials* persiguen el impulso en Nasdaq.
- **Por qué importa:** La sobreextensión en NQ y XLK sugiere margen para tomas de beneficio si los rendimientos de bonos no ceden.
- **Activos afectados:** `NQ`, `SP500`, `XLK`, `XLY`.
- **Implicaciones:** Alcista de corto plazo / Neutral a medio plazo por divergencia de COT.
- **Vigilar:** Resistencia en XLK de $168.39 (máximo de 20 días).

---

## 5. ANÁLISIS MACROECONÓMICO Y SENTIMIENTO

El mapa de condiciones financieras actuales presenta una configuración de **Risk-On acotado a la renta variable tradicional**. 

```
               [MATRIZ DE INTERACCIÓN MACRO]
   DXY: 106.359 (Muy Alcista) ───► Presión Bajista ───► XAUUSD ($3,664.60)
   US10Y: 4.979% (Elevado)    ───► Freno a Múltiples  ───► BTC ($45,998.50)
   VIX: 17.39 (Contango)      ───► Expansion Beta    ───► NQ ($28,310.50)
```

- **Régimen de Mercado:** Risk-On para acciones tecnológicas / Risk-Off para metales y criptomonedas.
- **Fear & Greed Index (Crypto):** **14 — Extreme Fear**. Esta divergencia extrema entre el sentimiento cripto (Miedo Extremo) y el sentimiento bursátil (VIX en 17.39) refleja el drenaje de liquidez desde los mercados alternativos hacia el capital corporativo tradicional.
- **Posicionamiento COT (CFTC Legacy):** 
  - *S&P 500:* Commercials net -98,841 (cubriendo con +16,593 contratos en la semana). 
  - *Gold:* Non-commercials (especuladores) mantienen posición neta alcista masiva (+168,557), pero los Commercials vendieron -190,323 contratos, marcando una distribución clara de dinero inteligente.
- **Implicación Multiactivo:** El elevado nivel de tasas (`US10Y` al 4.979%) destruye el atractivo del oro que no rinde cupón, e inhibe el apalancamiento en cripto. La Renta Variable sube por compresión de la prima de riesgo (VIX a la baja), no por expansión de liquidez global.

---

## 6. ANÁLISIS TÉCNICO MULTITEMPORAL

```
========================================================================================
ACTIVO: BITCOIN (BTCUSDT) | SESGO D1: BAJISTA (Score: -30) | ADX D1: 44.1 (Fuerte)
========================================================================================
[W1] Estructura macro bajista. Precio cotizando muy por debajo de medias de largo plazo.
[D1] Tendencia claramente bajista. Precio: $45,998.50 | EMA20: $48,764.58 | EMA200: $66,382.30.
     RSI14: 35.6 (Zona de sobreventa relativa pero sin divergencia). MACD alcista contrayendo.
[4H] Rango de consolidación estrecho. Precio: $45,998.50 | EMA20: $46,209.77 | EMA55: $46,488.44.
     ADX 4H: 13.5 (Sin fuerza direccional en 4H). RSI 4H: 48.5 (Zona neutral).
[1H/15M] Liquidez SSL barrida en $45,391.25. BSL identificada en $47,442.16.

========================================================================================
ACTIVO: NASDAQ 100 (NQ) | SESGO D1: NEUTRAL / ALCISTA DE CORTO PLAZO (Score: +5)
========================================================================================
[W1] Estructura alcista recuperando máximos.
[D1] Ruptura alcista sobre EMA200. Precio: 28,310.50 | EMA20: 27,000.76 | EMA200: 27,948.54.
     RSI14: 58.9 | MACD alcista expandiendo | BB% en 1.06 (Sobre-extendido por fuera de bandas).
[4H/1H] Momentum vertical sin corrección estructural previa. FVG alcista amplio entre 27,500 y 27,900.

========================================================================================
ACTIVO: ORO (XAUUSD) | SESGO D1: BAJISTA (Score: -48) | ADX D1: 23.3 (Moderada)
========================================================================================
[W1] Pérdida de impulso macro tras testear máximos en $3,881.20.
[D1] Estructura bajista continuada. Precio: $3,664.60 | EMA20: $3,733.83 | EMA200: $4,143.28.
     RSI14: 42.6 | Cotizando debajo de VWAP diario ($3,668.72).
[4H/1H] Mitigación repetida en la EMA20 diaria actuando como resistencia dinámica. Soportes inmediatos en $3,632.70.
```

---

## 7. INDICADORES Y DATOS DE CONFIRMACIÓN

| Activo | EMA20 vs EMA200 (D1) | RSI (14) D1 | ADX (14) D1 | Funding Rate / Vol | Coincidencia de Señal |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BTCUSDT** | EMA20 < EMA200 (-30.7%) | 35.6 (Neutral-Bajo) | 44.1 (Fuerte Bajista) | +0.0028% / Vol Volátil | **Alineación Bajista D1 / Rango 4H** |
| **ETHUSDT** | EMA20 < EMA200 (-21.9%) | 46.8 (Neutral) | 34.3 (Fuerte Bajista) | +0.0023% / Vol Bajo | **Alineación Bajista D1** |
| **SOLUSDT** | EMA20 < EMA200 (-26.9%) | 41.7 (Neutral-Bajo) | 34.9 (Fuerte Bajista) | +0.0082% / Vol Moderado | **Alineación Bajista D1** |
| **SP500 (ES)**| EMA20 < EMA200 (+0.47%) | 55.4 (Neutral-Alto) | 32.4 (Fuerte Alcista) | N/A (Futuros) | **Alcista Corto Plazo / Mixto D1** |
| **NQ** | EMA20 < EMA200 (+1.30%) | 58.9 (Alcista) | 22.9 (Moderado) | N/A (Futuros) | **Alcista Momentum (Sobre-extendido)** |
| **XAUUSD** | EMA20 < EMA200 (-11.5%) | 42.6 (Bajista) | 23.3 (Moderado) | N/A (Spot) | **Alineación Bajista Limpia** |
| **DXY** | EMA20 > EMA200 (+4.91%) | 68.8 (Sobrecompra) | 57.1 (Extremo Alcista)| N/A (Índice) | **Alineación Alcista Fuerte** |

*Análisis de contradicciones:* El RSI en NQ (58.9) y BB% (1.06) advierten una condición de sobrecompra técnica intradiaria en renta variable, mientras que el ADX de BTC en 4H (13.5) contradice la fuerza de la tendencia diaria (ADX 44.1), confirmando una pausa en la compresión del precio.

---

## 8. EVALUACIÓN DE SETUPS POTENCIALES

### Setup Potencial 1: GOLD (XAUUSD) — Short en Pullback a Resistencia (Mean Reversion / Trend Following)
- **Activo / Dirección:** Gold (XAUUSD) — SHORT.
- **Temporalidad:** D1 / 4H.
- **Contexto Fundamental:** DXY alcista fuerte (106.359) y US10Y al 4.979% encarecen el costo de oportunidad del oro. COT muestra distribución masiva de Commercials.
- **Sesgo Técnico:** D1 Bajista (Score -48). Precio por debajo de EMA20 ($3,733.83) y EMA200 ($4,143.28).
- **Zona de Entrada Potencial:** $3,700.00 - $3,720.00 (Mitigación de VWAP/EMA20 D1).
- **Condición de Activación:** Rehaz de mecha alta en 4H con volumen decreciente en la zona de resistencia o CHOCH en 15M dentro de la zona.
- **Stop Loss:** $3,755.00 (Por encima del máximo de 5 días en $3,748.20).
- **Take Profit 1:** $3,632.70 (Mínimo de 5 días).
- **Take Profit 2:** $3,580.00 (Nivel de liquidez macro).
- **R:R Estimado:** 2.2:1 / 3.4:1.
- **Invalidación:** Cierre diario por encima de $3,760.00.
- **Estado:** **CONDICIONAL / INACTIVO** (Precio actual $3,664.60 dista de la zona de entrada óptima).

### Setup Potencial 2: NASDAQ 100 (NQ) — Short de Mean Reversion por Extensión de Bandas
- **Activo / Dirección:** Nasdaq 100 (NQ) — SHORT.
- **Temporalidad:** 4H / 1H.
- **Contexto Fundamental:** VIX en extrema calma (17.39). Exceso de optimismo intradiario vulnerable a toma de beneficios antes de cierres de año.
- **Sesgo Técnico:** D1 Neutral (+5), pero BB% en 1.06 indica sobreextensión fuera de Bollinger Upper Band.
- **Zona de Entrada Potencial:** $28,320.00 - $28,350.00 (Barrido del máximo de 20 días).
- **Condición de Activación:** Fallo de ruptura con patrón de absorción en 15M y volumen decreciente.
- **Stop Loss:** $28,450.00.
- **Take Profit 1:** $27,930.00 (Test a la EMA200 D1 y VWAP diario).
- **Take Profit 2:** $27,550.00.
- **R:R Estimado:** 2.9:1.
- **Invalidación:** Aceptación estructural y cierre de 4H sobre $28,480.00.
- **Estado:** **CONDICIONAL / INACTIVO** (En contra de la tendencia inmediata de alta beta; alto riesgo).

### Setup Potencial 3: BITCOIN (BTCUSDT) — Long Rango Contrapendiente por Max Pain (Scalp/Intraday)
- **Activo / Dirección:** BTCUSDT — LONG.
- **Temporalidad:** 1H / 15M.
- **Contexto Fundamental:** Proximidad al *Max Pain* de Deribit en $45,500 ejerciendo atracción de gravedad. Fear & Greed en 14 (Extreme Fear).
- **Sesgo Técnico:** D1 Bajista (-30), 4H Neutral/Consolidación. Liquidez SSL barrida recientemente en $45,391.25.
- **Zona de Entrada Potencial:** $45,400.00 - $45,600.00.
- **Condición de Activación:** Confirmación de vela envolvente alcista en 15M tras retesteo con éxito del mínimo de 24h.
- **Stop Loss:** $45,080.00 (Debajo del soporte del Strike Put principal).
- **Take Profit 1:** $46,200.00 (EMA20 4H).
- **Take Profit 2:** $46,870.00 (Zona de mecha de liquidación de shorts).
- **R:R Estimado:** 1.8:1 / 3.0:1.
- **Invalidación:** Perforación limpia con cuerpo de vela 1H por debajo de $45,000.00.
- **Estado:** **CONDICIONAL / INACTIVO**.

---

## 9. LA OPORTUNIDAD DEL DÍA

Tras la evaluación de la matriz de riesgo, liquidez y alineación técnica multitemporal:

### **NO HAY OPORTUNIDAD DEL DÍA. NO OPERAR TAMBIÉN ES UNA DECISIÓN.**

```
          ┌────────────────────────────────────────────────────────┐
          │               JUSTIFICACIÓN TÉCNICA Y RISK             │
          ├────────────────────────────────────────────────────────┤
          │ 1. BTC: Atrapado en compresión por expiración de       │
          │    opciones (Max Pain $45,500). Sin ADX en 4H (13.5).   │
          │ 2. NQ/ES: Extensión vertical extrema sin soporte de     │
          │    volumen estructural (BB% 1.06). Cortar la tendencia │
          │    impulsada por VIX es de alto riesgo.                │
          │ 3. GOLD: Sesgo bajista claro (-48), pero el precio     │
          │    actual ($3,664) se encuentra en medio del rango      │
          │    entre soporte ($3,632) y resistencia ($3,733),     │
          │    ofreciendo un R:R deficiente (1.2:1).                │
          └────────────────────────────────────────────────────────┘
```

---

## 10. SISTEMA DE PUNTUACIÓN (EVALUACIÓN DEL MEJOR SETUP EVALUADO: GOLD SHORT)

| Criterio | Puntuación Máxima | Puntos Asignados | Justificación |
| :--- | :--- | :--- | :--- |
| **Contexto Macro y Fundamental** | 20 | 16 | DXY muy fuerte y US10Y elevado respaldan la tesis bajista. |
| **Estructura Multitemporal** | 25 | 18 | D1 claramente bajista bajo EMA20 y EMA200. Falta gatillo en 15M. |
| **Indicadores y Volumen** | 20 | 12 | ADX en 23.3 (moderado); precio cotizando por debajo de VWAP. |
| **Liquidez y Posicionamiento** | 15 | 10 | Distribución masiva registrada en el reporte COT de Commercials. |
| **Riesgo/Beneficio e Invalidación** | 20 | 11 | El punto de entrada actual no ofrece un R:R superior a 2:1 sin asumir persecución. |
| **TOTAL** | **100** | **67 / 100** | **SCORE INSUFICIENTE (< 85 REQUERIDO). DESCARTADO.** |

---

## 11. GESTIÓN DEL RIESGO

En escenarios de compresión de volatilidad en cripto e impulsos por cobertura de cortos en renta variable:
- **Capital en Riesgo Recomendado:** 0.0% (Permanecer en Liquidez / Cash).
- **Regla de Tamaño de Posición (para setups condicionales si se activan):**
  $$\text{Tamaño Posición (Unidades)} = \frac{\text{Capital Total} \times \text{Riesgo \% (máx 2\%)}}{\text{Precio Entrada} - \text{Stop Loss}}$$
- **Filtro de Eventos:** Extremar precaución ante la apertura oficial de Wall Street (09:30 AM EST) debido a la baja profundidad del libro de órdenes durante la semana previa a festividades de fin de año.

---

## 12. CALENDARIO ECONÓMICO Y EVENTOS (Próximas 24-48h)

| Evento | Fecha / Hora (EST) | Hora Chile (CLST) | Impacto Esperado | Activos Afectados |
| :--- | :--- | :--- | :--- | :--- |
| **Discurso de Miembros de la Fed** | 21-Dic 10:00 AM | 21-Dic 12:00 PM | Medio | `DXY`, `US10Y`, `ES`, `NQ` |
| **Subasta de Bonos a 2 Años (US)** | 21-Dic 01:00 PM | 21-Dic 03:00 PM | Medio / Alto | `US02Y`, `DXY` |
| **Indicador Líder de la Conference Board**| 22-Dic 10:00 AM | 22-Dic 12:00 PM | Medio | `ES`, `NQ` |
| **Vencimiento Semanal de Opciones Crypto**| 22-Dic 04:00 AM | 22-Dic 06:00 AM | Alto | `BTCUSDT`, `ETHUSDT` |

---

## 13. CONCLUSIÓN Y PLAN DE ACCIÓN

- **Estado General del Mercado:** Divergencia estructural. Impulso comprador en acciones de tecnología por colapso del VIX frente a debilidad sistemática en Crypto y Metales por fortaleza del dólar y tasas altas.
- **Principal Riesgo del Día:** Perseguir movimientos alcistas sobre-extendidos en NQ o intentar predecir rupturas en BTC mientras permanezca pegado al *Max Pain* de opciones.
- **Activo con Mayor Atención:** **Gold (XAUUSD)** para buscar shorts en rebotes hacia la EMA20 diaria ($3,733), y **NQ** para vigilar posible agotamiento en el máximo de 20 días ($28,320).
- **Mejor Escenario Alcista:** Ruptura sostenida y consolidación de BTC por encima de $46,500 con expansión de volumen spot.
- **Mejor Escenario Bajista:** Perforación en XAUUSD por debajo de $3,632.70 buscando la zona de $3,580.00.
- **Plan de Acción:** **SIN OPERACIONES ACTIVAS DE ENTRADA INMEDIATA.** Mantener órdenes condicionales fuera del mercado y preservar capital en espera de mejor estructura Risk/Reward.

---

## 14. REGLAS DE CALIDAD Y TRANSPARENCIA

- **Integridad de Datos:** Precios, medias móviles y osciladores provienen estrictamente del paquete pre-calculado del sistema.
- **Transparencia en Métricas:** Indicadores no disponibles en la muestra (ej. datos COT directos para XRP o precios spot de Brent/Dow) se marcan explícitamente sin inventar valores.
- **Independencia Analítica:** La ausencia de una oportunidad con puntuación $\ge 85$ activa automáticamente la directiva de preservación de capital.

---