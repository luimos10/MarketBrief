# Sesgo Alcista | Analizado con Gemini (gemini-3.8-flash)
**Informe base:** INFORME DIARIO DE INTELIGENCIA DE MERCADOS Y TRADING INSTITUCIONAL
**Sesgo del mercado:** Alcista
**Mercado lider:** Mixto
**IA de analisis:** Gemini (gemini-3.8-flash)
**Versión prompt:** v2.0

**Fecha:** Lunes, 28 de Diciembre de 2026 | **Hora de emisión:** 08:30 AM EST (Nueva York) / 10:30 AM CLT (Santiago)  
**Versión de protocolo:** v2.0 | **Licencia de datos:** feeds pre-calculados institucionales

---

## 1. RESUMEN EJECUTIVO Y MAPA DE CALOR MACRO

El régimen predominante del mercado se define como **inflation-driven con contango ultra-comprimido en volatilidad y presión sostenida en rendimientos soberanos**. Los rendimientos del Tesoro a 10 años (US10Y: 5.028%) y 30 años (US30Y: 5.432%) consolidan rupturas estructurales alcistas, manteniendo al índice dólar (DXY: 106.346) fuertemente anclado sobre su EMA200 (101.567) con un ADX diario superior a 59.0.

Este entorno drena liquidez de los activos de riesgo sin flujo directo de caja. El sector cripto experimenta una compresión severa con el **Fear & Greed Index marcando 13 (Extreme Fear)**, caídas generalizadas de ~3% en 24 horas (BTCUSDT: $48,018.59, ETHUSDT: $1,536.06, SOLUSDT: $58.36) y divergencias estructurales bajistas frente a sus medias móviles de ciclo (BTC cotiza a -26.71% de su EMA200 diaria). Los metales preciosos (Gold: $3,613.40, Silver: $41.895) permanecen bajo presión técnica y fundamental directa por el coste de oportunidad derivado de los tipos reales y la fortaleza del USD.

En renta variable, los índices estadounidenses muestran fatiga técnica en máximos locales (ES: 7,451.0, -0.58%; NQ: 27,934.0, -1.20%), ambos operando por debajo de sus respectivos VWAP intradía (ES VWAP: 7,462.81; NQ VWAP: 28,184.81), si bien la estructura de volatilidad (VIX: 14.82, ratio VIX9D/VIX en 0.79) denota complacencia extrema y ausencia de coberturas cortoplacistas.

```
MERCADOS GLOBALES — SESGO Y CORRELACIONES
──────────────────────────────────────────────────────────────────
[DXY]     106.346  | +0.27% 24h | Bias: +39  | Alcista estructural
[US10Y]   5.028%   |  0.00% 24h | Bias: +61  | Ruptura de rendimiento
[ES]      7,451.00 | -0.58% 24h | Bias: +15  | Consolidación / Bajo VWAP
[NQ]      27,934.0 | -1.20% 24h | Bias: -15  | Rechazo técnico EMA200
[BTC]     48,018.6 | -3.00% 24h | Bias: -24  | Tendencia bajista macro
[GOLD]    3,613.40 | -0.91% 24h | Bias: -51  | Castigo por tipos reales
──────────────────────────────────────────────────────────────────
```

---

## 2. HORARIO Y ACTUALIDAD

- **Corte de datos:** 28 de Diciembre de 2026, 07:31:12 UTC.
- **Sesión activa:** Pre-market Nueva York / Sesión Europea media.
- **Estado de mercados:**
  - Futuros US (ES, NQ, WTI, Metales): Abiertos, velas diarias en desarrollo (`vela_diaria_parcial: True`).
  - Bonos US (US02Y, US10Y, US30Y): Abiertos en negociación electrónica; US02Y marcando 4.82%, US10Y en 5.028%.
  - Crypto Spot/Derivados: Mercado 24/7 continuo.

---

## 3. PANEL GENERAL DE MERCADOS

### 3.1. Criptomonedas
- **BTCUSDT (Binance Spot / OKX Perp):** $48,018.59 (-3.00% 24h). Dirección: Bajista intradía / Consolidación débil. Resistencia clave: $48,711 (EMA20 D1) y $49,066 (EMA20 H4). Soporte estructural: $47,745 (mínimo 24h) y $46,889 (mínimo D1 reciente). Factor dominante: Drenaje de liquidez por tipos soberanos y desapalancamiento de posiciones largas apalancadas.
- **ETHUSDT (Binance Spot / OKX Perp):** $1,536.06 (-3.12% 24h). Dirección: Bajista. Resistencia: $1,571.56 (EMA20 H4). Soporte: $1,521.53 (mínimo swing D1). Factor dominante: Pérdida relativa frente a BTC (dominancia BTC en 55.27%), compresión en actividad DeFi.
- **SOLUSDT (Binance Spot / OKX Perp):** $58.36 (-3.12% 24h). Dirección: Bajista pronunciada (Bias score: -35). Resistencia: $60.04 (EMA20 H4). Soporte: $58.09 (mínimo 24h) y $56.33. Factor dominante: Liquidación de colateral minorista reflejada en Long/Short ratio desproporcionado (3.09).
- **XRPUSDT:** Dato de cotización en tiempo real no provisto en feed directo. Dirección estimada neutral-bajista por correlación sectorial.

### 3.2. Commodities
- **Gold (XAUUSD):** $3,613.40 (-0.91% 24h, -3.25% 7d). Dirección: Bajista (Bias score: -51). Cotiza a -12.35% de su EMA200 D1 ($4,122.48). Resistencia: $3,695.11 (EMA20 D1). Soporte: $3,581.60 (low 20d). Factor dominante: Tipos nominales US10Y sobre 5.00% y DXY en 106.34 incrementan severamente el coste de arrastre (*carry cost*).
- **Silver (XAGUSD):** $41.895 (-1.25% 24h, -3.29% 7d). Dirección: Bajista estructural (a -27.20% de su EMA200 D1). Soporte: $40.76 (low 20d). Resistencia: $43.26 (EMA20 D1).
- **Crude Oil (WTI):** $80.98 (+0.06% 24h). Dirección: Neutral / En consolidación. Cotiza ligeramente sobre su VWAP diario ($80.95) pero bajo su EMA20 D1 ($82.00). Soporte: $79.89. Resistencia: $85.08. Factor dominante: Soporte estacional y rotación hacia el sector energía (XLE +9.27% en 7d).
- **Brent:** Dato específico no provisto en feed primario.

### 3.3. Índices y Renta Fija Tradicional
- **S&P 500 (ES Futures):** 7,451.00 (-0.58% 24h, +3.54% 7d). Dirección: Neutral / Corrección técnica desde máximos ($7,499.75). Bajo VWAP ($7,462.81). Resistencia: 7,500.00. Soporte: 7,403.35 (EMA55 D1) y 7,344.25 (low 5d).
- **Nasdaq 100 (NQ Futures):** 27,934.00 (-1.20% 24h). Dirección: Neutral-bajista en test de la EMA200 D1 ($27,948.65). Resistencia: 28,184.81 (VWAP diario) y 28,389.50 (high 20d). Soporte: 27,577.75.
- **Dow Jones (YM):** Dato específico no provisto en feed primario.
- **VIX:** 14.82 (-5.48% 24h, -37.65% 7d). Estructura: Contango profundo. VIX9D en 11.71; VIX3M en 18.71. Ratio VIX9D/VIX en 0.79. Muestra complacencia institucional total.
- **DXY:** 106.346 (+0.27% 24h). Dirección: Alcista fuerte (ADX: 59.0). Soporte: 105.50 (EMA20 D1). Resistencia: 106.65 (high 20d).
- **US02Y / US10Y / US30Y:** US02Y en 4.82%; US10Y en 5.028% (+5.75% vs EMA200 D1); US30Y en 5.432%. Curva desinvertida y empinándose (*bear steepening*), reflejando prima por riesgo de inflación y volumen elevado de emisión soberana.

---

## 4. LAS 5 NOTICIAS MÁS IMPORTANTES DEL DÍA

### Noticia 1: Rendimientos del Tesoro a 10 años superan el umbral del 5.00% y presionan activos de riesgo
- **Resumen:** El rendimiento del bono del Tesoro estadounidense a 10 años (US10Y) cerró y se mantiene cotizando sobre el nivel psicológico del 5.028%, extendiendo una subida del 2.72% a 7 días.
- **Contexto:** El mercado descuenta una postura monetaria de la Reserva Federal más restrictiva por más tiempo (*higher for longer*), catalizada por el encarecimiento de la energía y presiones fiscales persistentes de final de año.
- **Confirmado vs. Hipótesis:** Confirmado: Rendimiento efectivo en 5.028% y DXY superando 106.34. Hipótesis: Que la Fed mantenga tasas terminales sin recortes durante todo el primer semestre de 2027.
- **Por qué importa:** Un rendimiento libre de riesgo superior al 5% extrae capital de activos sin dividendo (oro, plata, criptomonedas) y encarece la valoración por múltiplos del sector tecnológico (Nasdaq 100).
- **Activos afectados:** US10Y, DXY, NQ, GOLD, BTC.
- **Implicaciones:** Alcista para USD; bajista para metales preciosos y activos de riesgo no rentables.
- **Vigilar:** Subastas de deuda del Tesoro y lectura de inflación subyacente.
- **Fuente:** Bloomberg Markets / US Treasury Data.

### Noticia 2: Rotación institucional hacia energía y materias primas (XLE +9.27% semanal)
- **Resumen:** El sector energético estadounidense (XLE: $62.08) registra una expansión semanal de +9.27%, liderando el S&P 500 frente a la consolidación tecnológica (XLK: +7.20%, pero perdiendo tracción relativa con NQ bajo VWAP).
- **Contexto:** Régimen de rotación sectorial *inflation-driven*. El capital institucional busca cobertura en activos reales tangibles ante la resistencia del crudo WTI en los $80-$85 por barril.
- **Confirmado vs. Hipótesis:** Confirmado: Rendimiento de sectores según datos SPDR. Hipótesis: Rotación defensiva preludio de una contracción económica en el segundo trimestre.
- **Por qué importa:** Marca el flujo monetario de las carteras institucionales al cierre del ejercicio anual.
- **Activos afectados:** XLE, WTI, ES, XLK.
- **Implicaciones:** Alcista para renta variable tradicional de valor; bajista para múltiplos de crecimiento puro.
- **Vigilar:** Inventarios de crudo de la EIA y declaraciones de la OPEP+.
- **Fuente:** FactSet / Reuters.

### Noticia 3: Mercados de criptomonedas en "Extreme Fear" (13/100) ante desapalancamiento en derivados
- **Resumen:** El índice Fear & Greed de cripto cae al nivel 13. Las posiciones largas acumulan presión tras la pérdida de los $50,000 en BTCUSDT, situando el Long/Short ratio en OKX en niveles desequilibrados (ETH: 2.43, SOL: 3.09).
- **Contexto:** BTC ha corregido un -28.22% en drawdown a 30 días, oscilando en torno a $48,000. Los derivados de Deribit ubican el *Max Pain* de opciones para el vencimiento inmediato en $50,000 (+4.23% sobre el spot).
- **Confirmado vs. Hipótesis:** Confirmado: Datos de sentimiento y liquidaciones por mechas horarias (liquidaciones largas dominantes en $47,709). Hipótesis: Potencial *long squeeze* adicional hacia la zona de $45,000-$46,000.
- **Por qué importa:** Un ratio de largos tan elevado en minoristas frente a una tendencia bajista de corto plazo suele resolverse con cazas de liquidez bajista.
- **Activos afectados:** BTC, ETH, SOL.
- **Implicaciones:** Sesgo de presión vendedora por cascada de liquidaciones; rebotes técnicos limitados por *overhang* de oferta.
- **Vigilar:** Open Interest agregado y comportamiento del funding rate (actualmente neutral en 0.0023%).
- **Fuente:** CoinMarketCap / Binance-OKX Data.

### Noticia 4: Estructura de volatilidad del VIX en contango profundo y VVIX colapsando a 79.12
- **Resumen:** El índice de volatilidad VIX se situó en 14.82 (-37.65% a 7 días), mientras que el VIX9D cerró en 11.71 y el VVIX cayó a 79.12 (-20.79% a 7 días).
- **Contexto:** La curva de volatilidad denota "calma extrema" institucional con una relación VIX9D/VIX de 0.79. La volatilidad implícita a corto plazo está totalmente aplastada por la estacionalidad de baja liquidez de fin de año.
- **Confirmado vs. Hipótesis:** Confirmado: Cotizaciones oficiales Cboe. Hipótesis: La compresión artificial del VIX genera fragilidad de mercado ante cualquier shock exógeno en la apertura de enero.
- **Por qué importa:** Impide la entrada de capital de cobertura pero eleva el riesgo de movimientos asimétricos violentos por *gamma exposure* negativa de los creadores de mercado si el ES perfora los 7,400.
- **Activos afectados:** VIX, ES, NQ, VVIX.
- **Implicaciones:** Rango lateral a corto plazo, pero vulnerabilidad crítica a shocks.
- **Vigilar:** Volumen de contratos de opciones put en el SPX.
- **Fuente:** Cboe Global Markets.

### Noticia 5: Oro y Plata consolidan rotura bajista de medias móviles intermedias
- **Resumen:** El Oro (XAUUSD: $3,613.40) y la Plata (XAGUSD: $41.895) acumulan descensos semanales superiores al -3.2%, cotizando holgadamente bajo sus medias móviles de 20 y 55 periodos en gráfico diario.
- **Contexto:** A pesar de las compras estructurales de bancos centrales a nivel plurianual, la fuerza del dólar y los rendimientos reales en bonos TIPS han forzado liquidaciones tácticas en fondos ETF respaldados por oro físico.
- **Confirmado vs. Hipótesis:** Confirmado: Acción del precio y datos COT (Commercials netos en Oro prácticamente neutros en -52 contratos tras ajuste de +192k contratos). Hipótesis: Búsqueda del soporte mayor en los $3,580 en el Oro.
- **Por qué importa:** Invalida el sesgo de refugio inmediato frente a la fortaleza del efectivo (cash en USD rindiendo >4.8%).
- **Activos afectados:** GOLD, SILVER, DXY.
- **Implicaciones:** Presión vendedora continua en pullbacks hacia resistencias técnicas.
- **Vigilar:** Niveles de soporte diario en $3,581.60.
- **Fuente:** London Bullion Market Association (LBMA) / CFTC.

---

## 5. ANÁLISIS MACROECONÓMICO Y SENTIMIENTO

### 5.1. Entorno de Tipos, Dólar y Rendimientos
El mercado se encuentra dominado por la reevaluación del coste de capital. Con el **US10Y superando el 5.028%** y el **US30Y en 5.432%**, la prima por plazo (*term premium*) se ha restablecido. El DXY cotiza en 106.346 con alineación técnica alcista perfecta (EMA20 > EMA55 > EMA200), respaldado por un ADX de 59.0 que ratifica una tendencia direccional institucional e indiscutible.

### 5.2. Dinámica de Volatilidad y Rotación
La estructura temporal del VIX (VIX9D 11.71 < VIX 14.82 < VIX3M 18.71) describe una curva en **contango clásico**, típica de regímenes de complacencia o baja liquidez vacacional. Sin embargo, la divergencia entre el rendimiento del bono a 10 años en máximos y la renta variable cerca de máximos históricos apunta a un régimen de **rotación sectorial inflacionaria**: el flujo abandona la tecnología pura de alto múltiplo (NQ cotizando por debajo de su EMA200 diaria de 27,948) y se refugia en activos generadores de caja inmediata como Energía (XLE +9.27% 7d) y Consumo Discrecional (XLY +5.26% 7d).

### 5.3. Sentimiento y Clasificación de Régimen
- **Fear & Greed Cripto:** 13 (Extreme Fear). El sentimiento cripto está desconectado del apetito por riesgo marginal de Wall Street debido a la absorción de liquidez del sistema fiduciario.
- **Diagnóstico del Entorno:** **Consolidación / Refugio en USD**. No existe un régimen de *risk-on* generalizado; más bien, es una selección de activos defensivos en dólares con castigo selectivo a activos de alta beta sin rendimiento intrínseco.

---

## 6. ANÁLISIS TÉCNICO MULTITEMPORAL — TOP 5 ASSETS

### #1. Bitcoin (BTCUSDT) — Bias: -24 (Neutral-Bajista)
- **W1 (Estructural):** Tendencia macro correctiva. El precio se ubica por debajo de la zona de soporte psicológico de los $50,000.
- **D1 (Direccional):** Bajista. Precio en $48,013.80 frente a EMA20 en $48,711.08, EMA55 en $55,944.97 y EMA200 en $65,509.29 (desviación de -26.71% vs EMA200). ADX en 28.8 (fuerte), RSI14 en 44.2. MACD alcista contrayéndose, indicando agotamiento del último rebote técnico.
- **H4 (Operativa):** Mixto a bajista. Precio en $48,019.56, operando por debajo de EMA20 ($49,066.21) y EMA55 ($48,141.97). RSI en 42.6, MACD bajista expandiendo. Se observa un bloque de mitigación claro entre $48,900 y $49,300 (origen del último impulso bajista).
- **H1 / M15:** Datos específicos de velas no provistos en contexto. Liquidez de liquidación de posiciones largas identificada en $47,709.10 (37.7% wick).

```
BTCUSDT H4 — NIVELES CLAVE Y LIQUIDEZ
──────────────────────────────────────────────────────────────────
[Resistencia H4 / EMA200]  $50,056.88 ─── Max Pain Opciones ($50,000)
[Bloque Mitigación / EMA20] $49,066.22 ─── Zona de oferta intradía
[PRECIO ACTUAL]            $48,019.56
[Soporte Inmediato]        $47,745.00 ─── Low 24h / Pool Liquidaciones
[Soporte Estructural D1]   $46,889.68 ─── Mínimo swing D1
──────────────────────────────────────────────────────────────────
```

### #2. S&P 500 (ES Futures) — Bias: +15 (Neutral)
- **W1:** Tendencia estructural alcista de fondo.
- **D1:** Consolidación en zona alta. Precio en 7,451.00 por encima de EMA20 (7,301.08) y EMA200 (7,365.27). RSI14 en 56.5, MACD alcista contrayéndose. ADX en 25.3. El activo se encuentra en fase de desaceleración tras testear el máximo en 7,499.75.
- **H4 / Intradía:** Precio operando por debajo de su VWAP diario institucional (7,462.81) con un ratio de volumen parcial diario débil (0.05 vs avg), lo que refleja falta de compromiso institucional en compras matutinas.
- **H1 / M15:** Dato no disponible. Rango delimitado entre el soporte de 7,344.25 (low 5d) y la resistencia de 7,499.75.

### #3. Nasdaq 100 (NQ Futures) — Bias: -15 (Neutral-Bajista)
- **W1:** Estructura alcista madura con signos de fatiga por múltiplos.
- **D1:** Giro bajista de corto plazo. Precio en 27,934.00, cotizando por debajo de su EMA200 diaria (27,948.65) y EMA55 (27,826.81 en soporte inmediato). RSI14 en 54.9, ADX en 19.1 (sin tendencia fuerte aún).
- **H4 / Intradía:** Débil. Cotiza a -1.20% diario y sustancialmente por debajo del VWAP diario (28,184.81). Mínimo de 5 días en 27,577.75 actúa como soporte crítico de estructura.
- **H1 / M15:** Dato no disponible.

### #4. Gold (XAUUSD) — Bias: -51 (Bajista)
- **W1:** Corrección profunda desde máximos históricos del ciclo.
- **D1:** Tendencia bajista consolidada. Precio en $3,613.40 frente a EMA20 en $3,695.11, EMA55 en $3,849.69 y EMA200 en $4,122.48 (-12.35% de distancia). RSI14 en 40.7, MACD alcista contrayéndose, ADX en 24.1.
- **H4 / Intradía:** Precio bajo su VWAP diario ($3,633.60). El activo no logra sostener rebotes sobre los $3,650. Rango de 5 días delimitado entre $3,581.60 y $3,708.00.
- **H1 / M15:** Dato no disponible.

### #5. Crude Oil (WTI) — Bias: -8 (Neutral)
- **W1:** Rango lateral amplio.
- **D1:** Precio en $80.98. Cotiza entre su EMA20 ($81.99) y mínimos de 5 días ($79.89). EMA200 en $85.03. RSI14 en 45.3, ADX en 19.7 (régimen de compresión / rango lateral).
- **H4 / Intradía:** Cotiza ligeramente sobre su VWAP diario ($80.95), con volumen relativo aceptable (volumen_ratio: 1.03), mostrando mayor resiliencia relativa que los metales y la tecnología.
- **H1 / M15:** Dato no disponible.

---

## 7. INDICADORES Y DATOS DE CONFIRMACIÓN INSTITUCIONAL

### 7.1. Derivados y Métricas On-Chain Cripto
- **Funding Rates:** En BTCUSDT el funding actual se sitúa en **+0.0023%** (promedio 7d en +0.0034%, percentil 90d en 35.5), categorizado en régimen **Neutral**. En OKX futuros, ETH marca 0.0068% y SOL -0.0014%. No existe sobrecalentamiento alcista en tasas de financiación, pero el sesgo minorista sigue apostando a rebotes contracorriente.
- **Posicionamiento Long/Short (OKX):**
  - BTC: 1.78 (estable en 5 horas).
  - ETH: 2.43 (expansión desde 2.31 en 5 horas).
  - SOL: 3.09 (extremadamente cargado a compras).
  - *Lectura:* Esta acumulación agresiva de largos en SOL y ETH en pleno impulso bajista representa liquidez atractiva para los creadores de mercado mediante barridos hacia soportes inferiores.
- **Open Interest y Opciones BTC (Deribit):**
  - OI Total Opciones: PC Ratio global en 0.79 (Calls: 178,049 vs Puts: 140,660).
  - Vencimiento Hoy (2026-12-28): PC Ratio de 1.18 (Calls: 1,600.4 vs Puts: 1,886.8). Ligero sesgo protector de puts inmediatas.
  - **Max Pain:** $50,000. El precio spot ($48,018) cotiza un 4.23% por debajo del dolor máximo, lo que reduce la tracción del efecto imán hacia el strike 50k debido a la proximidad del vencimiento intradía.
  - Zonas de concentración de OI: Strike $49,500 (total OI 486.6, con 395.2 Puts) actúa como techo de resistencia donde los creadores de mercado defienden deltas cortas.

### 7.2. Posicionamiento COT (CFTC Legacy Futures — Corte 2026-12-21)
- **S&P 500:** Commercials netos en +1,838 contratos (+100,679 contratos semanalmente), mientras que los Non-commercials (especuladores) mantienen -112,151 contratos netos. Entrada agresiva de cobertura institucional compradora en la caída semanal previa.
- **Nasdaq 100:** Commercials netos en -47,562 contratos (aumento de cortos comerciales en -4,559). Sugiere distribución institucional en tecnología.
- **Gold:** Commercials prácticamente planos (-52 contratos) tras una variación neta de +192,145 contratos. Desapalancamiento masivo de posiciones estructurales.
- **DXY:** Especuladores netamente largos (+18,371) y comerciales cortos (-20,243). Respaldan la continuación alcista del dólar.

---

## 8. EVALUACIÓN DE SETUPS POTENCIALES

### Setup A: BTCUSDT — Estrategia: Trend Following / Pullback a Bloque H4 (SHORT)
- **Contexto fundamental:** Entorno de aversión al riesgo en activos sin flujo de caja, rendimientos del US10Y >5.02%, y Extreme Fear (13).
- **Sesgo técnico:** D1 bajista (precio a -26.7% de EMA200), H4 rechazando EMA20 y EMA55.
- **Zona de entrada potencial:** $48,800 - $49,200 (retesteo de la EMA20 H4 en $49,066 y FVG previo).
- **Condición de activación:** Retroceso correctivo en baja temporalidad hacia la zona de $48,900-$49,100 que imprima absorción compradora y rechazo con vela de giro bajista en H1/M15. **Condición NO cumplida al momento del informe** (precio actual en $48,019, alejado de la zona).
- **Stop Loss:** $49,650 (por encima del máximo de la vela H4 previa y filtro de volatilidad).
- **Take Profit 1:** $47,740 (mínimo de 24h / pool de liquidez inmediata).
- **Take Profit 2:** $46,890 (mínimo swing diario D1).
- **R:R estimado:** 2.5:1.
- **Estado:** Pendiente de desarrollo (WAIT).

### Setup B: Gold (XAUUSD) — Estrategia: Breakout Retest / Trend Following (SHORT)
- **Contexto fundamental:** Presión alcista intratable en el DXY (106.34) y tasas reales soberanas elevadas.
- **Sesgo técnico:** D1 bajista claro (Bias -51), cotizando bajo VWAP diario ($3,633.60) y bajo EMA20 D1 ($3,695.11).
- **Zona de entrada potencial:** $3,630 - $3,640 (mitigación de VWAP y rechazo de resistencia intradía).
- **Condición de activación:** Testeo y fallo de superación de los $3,635 durante la apertura de Wall Street. **Condición NO cumplida actualmente** (el precio cotiza en $3,613.40 en soporte local).
- **Stop Loss:** $3,660.00.
- **Take Profit 1:** $3,581.60 (low de 20 días).
- **Take Profit 2:** $3,520.00 (soporte de proyección macro).
- **R:R estimado:** 2.3:1.
- **Estado:** Pendiente de desarrollo (WAIT).

---

## 9. LA OPORTUNIDAD DEL DÍA

Evaluando los criterios institucionales de selección:
1. **BTCUSDT:** Presenta una estructura bajista clara, pero el precio se encuentra extendido a la baja en $48,019, justo encima del soporte de liquidez de $47,709. Vender en estos niveles ofrece un ratio riesgo/beneficio desfavorable y riesgo de rebote hacia el *Max Pain* de opciones ($50,000). El setup requiere un retroceso a $49,000 que no se ha producido.
2. **Gold (XAUUSD):** Se encuentra en la parte baja del rango de 5 días ($3,613 vs low en $3,581), sin consolidar un retroceso adecuado para posicionamiento vendedor.
3. **S&P 500 y Nasdaq:** Exhiben conflicto intermercado: índices bajo VWAP, pero VIX colapsado en 14.82 y rotación defensiva hacia energía, impidiendo cortos limpios y dejando las compras expuestas a los rendimientos del US10Y.

Bajo la disciplina operativa de preservación de capital y filtrado cuantitativo:

### **NO HAY OPORTUNIDAD DEL DÍA. NO OPERAR TAMBIÉN ES UNA DECISIÓN.**

- **Justificación analítica:** Ningún activo de la cesta principal presenta en este momento una convergencia completa de activación: o bien la entrada se encuentra a mitad de rango sin confirmación de mitigación (BTC, Gold), o bien existe una divergencia profunda entre precio y estructura de volatilidad (Renta variable con VIX en complacencia extrema y NQ perforando EMA200). Forzar una entrada en estos niveles violaría la regla institucional de riesgo/beneficio mínimo de 2:1 y confirmación multitemporal.

---

## 10. SISTEMA DE PUNTUACIÓN CUANTITATIVA (SETUPS EVALUADOS)

Evaluación del setup potencial condicional de mayor seguimiento (BTCUSDT Short en mitigación):

- **Contexto macro y fundamental (Máx. 20):** 16/20  
  *(DXY fuerte, US10Y >5%, Extreme Fear; drenaje de liquidez evidente).*
- **Estructura multitemporal (Máx. 25):** 18/25  
  *(D1 bajista alineado, pero H4 en compresión y falta retroceso a la zona de oferta).*
- **Indicadores y volumen (Máx. 20):** 15/20  
  *(RSI <50, MACD bajista en H4, pero volumen 24h decayendo respecto a la media).*
- **Liquidez y posicionamiento (Máx. 15):** 12/15  
  *(Long/Short ratio elevado indica vulnerabilidad de largos, pero zona de mecha en $47,709 ya absorbió parte).*
- **Riesgo/beneficio y claridad de invalidación (Máx. 20):** 14/20  
  *(La invalidación técnica sobre $49,650 es clara, pero la distancia actual al precio reduce la calidad de ejecución inmediata).*

**PUNTUACIÓN TOTAL:** **75 / 100**  
*Clasificación:* Setup interesante pero incompleto (requiere evaluación adicional y activación de precio). Al no superar el umbral estricto de 85 puntos para operaciones institucionales inmediatas, se mantiene en estado **NO TRADE / WAIT**.

---

## 11. GESTIÓN DEL RIESGO Y DIMENSIONAMIENTO

Para cualquier orden condicional que busque ejecutarse durante la sesión si se alcanzan los niveles proyectados:
- **Riesgo máximo por operación:** 1.0% a 2.0% del capital líquido de la cuenta.
- **Fórmula de cálculo de tamaño de posición:**
  $$\text{Tamaño de la Posición} = \frac{\text{Capital} \times \text{Riesgo (p.ej. 0.01)}}{|\text{Precio de Entrada} - \text{Stop Loss}|}$$
- **Ejemplo en BTCUSDT (en caso de activación futura en $48,950 con SL en $49,650):**
  - Distancia al SL = $\$700$ ($1.43\%$).
  - Cuenta base: $\$100,000$ | Riesgo $1\% = \$1,000$.
  - Tamaño máximo de posición = $\frac{\$1,000}{700} \approx 1.428\text{ BTC}$ ($\approx \$69,900$ de exposición nominal, apalancamiento real $<0.7\times$).
- **Regla de ejecución:** Queda terminantemente prohibido promediar a la baja en posiciones perdedoras (*martingala*) y entrar a mercado en zonas intermedias sin barrido previo de liquidez.

---

## 12. CALENDARIO ECONÓMICO Y CATALIZADORES (PRÓXIMAS 24-48 HORAS)

| Evento Macroeconómico / Catalizador | Fecha / Hora NY | Hora Chile | Importancia | Activos Afectados |
| :--- | :--- | :--- | :--- | :--- |
| **Vencimiento diario de opciones BTC Deribit** | 28-Dic 08:00 UTC | 28-Dic 05:00 | Media | BTC, ETH |
| **Subasta de notas del Tesoro a 2 y 5 años** | 28-Dic 13:00 EST | 28-Dic 15:00 | **Alta** | US02Y, US10Y, DXY, ES |
| **Inventarios Mayoristas en EE.UU. (Preliminar)** | 29-Dic 08:30 EST | 29-Dic 10:30 | Media | DXY, ES, NQ |
| **Índice de Actividad Manufacturera de la Fed de Dallas** | 29-Dic 10:30 EST | 29-Dic 12:30 | Baja-Media | DXY, WTI |
| **Informe semanal de inventarios de petróleo crudo (API)** | 29-Dic 16:30 EST | 29-Dic 18:30 | Media | WTI, Brent, XLE |

---

## 13. CONCLUSIÓN Y PLAN DE ACCIÓN

### 13.1. Estado General del Mercado
El mercado financiero global navega una fase de transición y drenaje de liquidez impulsada por el repunte de los rendimientos de la deuda estadounidense (US10Y en 5.028%) y la fuerza estructural del dólar (DXY en 106.346). Cripto y metales preciosos sufren el impacto directo de este régimen, mientras que la renta variable estadounidense se mantiene contenida mediante una rotación interna hacia energía y sectores defensivos, enmascarada por una volatilidad colapsada (VIX 14.82).

### 13.2. Directrices Estratégicas
- **Principal riesgo del día:** Caza de volatilidad abrupta (*whipsaw*) en la apertura americana debido a la baja profundidad de libro propia de la última semana del año.
- **Activo bajo mayor vigilancia:** **BTCUSDT**. Si pierde de forma definitiva el soporte de $47,700 con confirmación horaria, se activará un deslizamiento rápido hacia el siguiente bloque de liquidez en $46,800.
- **Mejor escenario alcista:** Rebote táctico de alivio hacia $49,500 en BTC y 7,480 en ES si las subastas del Tesoro relajan temporalmente los rendimientos por debajo del 5.00%.
- **Mejor escenario bajista:** Pérdida de soportes inmediatos ($47,745 en BTC, $3,581 en Oro, 27,820 en NQ) con aceleración vendedora impulsada por cierres forzados de largos minoristas.
- **Plan táctico:** **Paciencia institucional.** Permanecer en liquidez (100% Cash / Capital protegido) hasta que el mercado ofrezca una relación asimétrica favorable en zonas extremas.

---

## 14. REGLAS DE CALIDAD, TRANSPARENCIA Y CONTROL

- **Datos y métricas:** Precios spot y futuros extraídos del feed pre-calculado del 28 de Diciembre de 2026.
- **Transparencia en cobertura:** XRP, Brent y Dow Jones marcados como "Dato no disponible" en métricas técnicas al no figurar en el feed primario; no se extrapolan indicadores no provistos.
- **Separación de hechos y proyecciones:** Se distingue estrictamente entre los niveles de precio ejecutados y los supuestos condicionales de entrada.
- **Compromiso ético:** No se fabrican operaciones artificiales para cumplir cuotas de trading. La inacción informada es una ventaja estadística demostrable.

---