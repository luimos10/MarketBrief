# Sesgo Bajista | Analizado con Gemini (gemini-3.8-flash)

**Informe base:** INFORME DIARIO DE INTELIGENCIA DE MERCADOS Y TRADING
**Sesgo del mercado:** Bajista
**Mercado lider:** Mixto
**IA de analisis:** Gemini (gemini-3.8-flash)
**Versión prompt:** v2.0

**Fecha:** Lunes, 14 de Diciembre de 2026  
**Hora:** 08:30 AM EST (Nueva York) | 10:30 AM (Chile)  
**Versión del Sistema:** v2.0 Institutional Framework  
**Calibración Cuantitativa:** Activa (Hit-rate observado 20.0%, sesgo previo de sobreconfianza corregido, tope de probabilidad declarada: 30.0%)

---

## 1. RESUMEN EJECUTIVO Y REGISTRO DE CALIBRACIÓN

El entorno de mercado inicia la semana bajo un régimen de aversión al riesgo (**Risk-Off generalizado**), caracterizado por la fortaleza dominante del Índice Dólar (**DXY en 105.93, +0.40%**, ADX 50.3 con alineación EMA totalmente alcista) y una compresión extendida en activos de riesgo, metales y sector energético. 

En derivados de criptomonedas, el **Crypto Fear & Greed Index colapsa a 6 (Extreme Fear)**, mientras **BTC retrocede a 45,621 USD (-4.43%)** y el mercado registra un fuerte desbalance de liquidación larga en temporalidades intradiarias (wicks de absorción vendedora bajo 46,500 USD). 

El índice de volatilidad implícita **VIX cotiza en 24.61 (+5.85%)**, con la estructura temporal invertida en el tramo ultra-corto (**VIX9D en 25.27 vs VIX en 24.61**, ratio 1.027), denotando demanda preventiva de coberturas inmediatas. 

En renta variable, la rotación sectorial refleja debilidad cíclica y castigo en tecnología (**XLK -1.85%**) y energía (**XLE -0.92%**), con los futuros del **S&P 500 (ES: 7080.0)** y **Nasdaq 100 (NQ: 26392.5)** cotizando bajo sus respectivos VWAP intradía.

**Parámetros de Calibración:** Dado el hit-rate del 20.0% en las últimas 5 decisiones evaluadas y un Brier score de 0.258, el protocolo exige no sobrestimar probabilidades. La postura global para este ciclo es **WAIT / NO TRADE** en setups intradiarios que busquen giros prematuros contra la tendencia del dólar.

---

## 2. HORARIO Y ACTUALIDAD

- **Fecha de corte de datos:** Lunes, 14 de Diciembre de 2026.
- **Hora de captura:** 23:31:08 UTC / 18:31 EST (Sesión asiática entrante y futuros nocturnos abiertos).
- **Mercados al contado (TradFi):** Cerrados al momento del corte; datos reflejan última sesión liquidada en ETFs/Yields y cotizaciones en curso para futuros ES, NQ, Oro, Plata y Petróleo WTI.
- **Mercados Crypto:** 24/7 Binance Spot & OKX Futures en ejecución activa.

---

## 3. PANEL GENERAL DE MERCADOS

| Activo | Último Precio | Cambio 24h (%) | Cambio 7d (%) | Dirección / Régimen | Nivel Clave Superior | Nivel Clave Inferior | Driver Principal |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **BTCUSDT** | 45,621.10 | -4.43% | -5.13% | 🔴 Bajista D1 / Rango 4H | 47,289 (EMA20 4H) | 45,055 (Low 24h) | Presión vendedora spot, DXY fuerte, liquidación longs |
| **ETHUSDT** | 1,382.64 | -6.06% | -5.43% | 🔴 Bajista impulsivo | 1,457 (EMA20 4H) | 1,366 (Low 24h) | L/S ratio desalineado (3.62), capitulación técnica |
| **SOLUSDT** | 55.56 | -3.39% | -6.80% | 🔴 Bajista estructural | 57.59 (EMA20 4H) | 54.62 (Low 24h) | Debilidad beta alta, pérdida de soporte D1 |
| **S&P 500 (ES)** | 7,080.00 | +0.16% | -3.08% | 🟡 Consolidación bajista | 7,113 (VWAP) / 7,280 (EMA20) | 6,990 (Low 5d) | Subida de volatilidad, VIX > 24, presión en Tech |
| **Nasdaq (NQ)** | 26,392.50 | +0.27% | -2.02% | 🔴 Bajista D1 | 26,463 (VWAP) / 26,950 (EMA20) | 25,638 (Low 5d) | Contracción de múltiplos, yields sostenidos |
| **Oro (XAUUSD)** | 3,680.50 | -1.69% | -2.72% | 🔴 Corrección bajista D1 | 3,711 (VWAP) / 3,762 (EMA20) | 3,662 (Low 5d) | Dólar en máximos de 20 días, toma de beneficios |
| **Plata (XAGUSD)** | 41.95 | -3.10% | -8.17% | 🔴 Muy bajista | 42.70 (VWAP) / 45.05 (EMA20) | 40.05 (Low 20d) | Desplome industrial/monetario, RSI diario en 36.2 |
| **WTI Crude** | 77.24 | +0.05% | -7.11% | 🔴 Bajista / Rango bajo | 77.86 (VWAP) / 83.39 (EMA20) | 75.68 (Low 20d) | Destrucción de prima geopolítica, demanda débil |
| **DXY** | 105.929 | +0.40% | +0.98% | 🟢 Muy alcista | 105.963 (High 20d) | 104.47 (EMA20 1d) | Vuelo a la liquidez, expectativas hawkish |
| **VIX** | 24.61 | +5.85% | +13.57% | 🟢 Expansión de volatilidad| 27.95 (High 5d) | 19.89 (Low 5d) | Demanda de coberturas OTM en S&P 500 |
| **US02Y** | 4.82% | 0.00% | 0.00% | 🟡 Rango alto | 4.85% | 4.80% | Curva anclada a postura restrictiva terminal |
| **US10Y** | 4.859% | -0.49% | -3.25% | 🟡 Consolidación correctiva | 4.968 (EMA20 1d) | 4.801 (Low 20d) | Demanda de bonos soberanos como refugio |
| **US30Y** | 5.242% | -0.47% | -2.53% | 🟡 Consolidación | 5.336 (EMA20 1d) | 5.207 (Low 20d) | Prima de plazo estabilizándose |
| **XRP** | Dato no disponible| Dato no disponible| Dato no disponible| Dato no disponible | Dato no disponible | Dato no disponible | Sin datos precalculados en feed de entrada |
| **Brent** | Dato no disponible| Dato no disponible| Dato no disponible| Dato no disponible | Dato no disponible | Dato no disponible | Sin datos precalculados en feed de entrada |
| **Dow Jones** | Dato no disponible| Dato no disponible| Dato no disponible| Dato no disponible | Dato no disponible | Dato no disponible | Sin datos precalculados en feed de entrada |

---

## 4. LAS 5 NOTICIAS MÁS IMPORTANTES DEL DÍA

### 1. Fortalecimiento agresivo del DXY y presión sobre liquidez global
- **Titular:** El Índice Dólar prueba máximos mensuales en 105.96 impulsado por resiliencia macro estadounidense y aversión al riesgo.
- **Resumen:** El dólar estadounidense extiende su impulso alcista (+0.40% intradía), tocando 105.929 y amenazando la resistencia de 20 días (105.963).
- **Contexto:** La firmeza de los rendimientos de corto plazo (US02Y en 4.82%) y la debilidad en divisas europeas y asiáticas concentran la liquidez global en activos denominados en USD.
- **Confirmado vs. Hipótesis:** Confirmado el avance del DXY sobre todas sus medias móviles clave (EMA20 104.47). Hipótesis: Que una ruptura sobre 106.00 active una ola adicional de ventas forzadas en commodities y criptomonedas.
- **Impacto:** Altamente bajista para BTC, Oro, Plata y Renta Variable.
- **Activos afectados:** DXY, XAUUSD, BTCUSDT, EURUSD, ES.
- **Vigilar:** Nivel de 106.00 en DXY y subastas del Tesoro estadounidense.
- **Fuente:** Bloomberg / Reuters (Macro Flow Monitoring).

### 2. Capitulación de sentimiento cripto: Fear & Greed colapsa a 6 ("Extreme Fear")
- **Titular:** Sentimiento en el ecosistema cripto cae a niveles de pánico extremo mientras Bitcoin pierde los 46,000 USD.
- **Resumen:** El índice Fear & Greed marca 6/100, uno de los registros más bajos del ciclo, acompañado de un incremento en el volumen negociado del 48.95% (57.37B USD), señalando liquidación forzosa.
- **Contexto:** Tras rechazar zonas superiores a 48,000 USD en la última semana, el apalancamiento largo minorista fue purgado con caídas hacia el mínimo de 45,055 USD.
- **Confirmado vs. Hipótesis:** Confirmado el incremento del volumen bajista y el Funding negativo promedio de 7 días (-0.001%). Hipótesis: Posible trampa de osos en caso de absorción pasiva institucional en el soporte psicológico de 45,000 USD.
- **Impacto:** Volatilidad elevada; desincentiva posiciones largas de ruptura y propicia squeezes violentos si el open interest se contrae.
- **Activos afectados:** BTCUSDT, ETHUSDT, SOLUSDT.
- **Vigilar:** Comportamiento del Funding Rate en Binance/OKX y liquidaciones en cascada bajo 45,000.
- **Fuente:** Alternative.me / Derivados de Binance y OKX.

### 3. Inversión en la estructura temporal del VIX (Curva VIX9D > VIX)
- **Titular:** El VIX de corto plazo supera al índice mensual reflejando estrés de cobertura inmediata.
- **Resumen:** VIX9D sube un 8.50% a 25.27, superando al VIX de 30 días (24.61), situando la relación VIX9D/VIX en 1.027.
- **Contexto:** La inversión de la curva de volatilidad ocurre históricamente durante episodios de liquidación institucional o capitulación de carteras en renta variable.
- **Confirmado vs. Hipótesis:** Confirmada la estructura de backwardation en el tramo ultra-corto. Hipótesis: La corrección en el S&P 500 podría extenderse hacia el soporte de 20 días en 6,898 antes de encontrar un suelo táctico.
- **Impacto:** Bajista para equities; restrictivo para la toma de apalancamiento en general.
- **Activos afectados:** ES, NQ, VIX, VVIX.
- **Vigilar:** Normalización del ratio VIX9D/VIX por debajo de 0.95.
- **Fuente:** CBOE Volatility Index Reports.

### 4. Caída vertical de los metales preciosos: Oro y Plata perforan soportes clave
- **Titular:** Oro cede un 1.69% hasta 3,680 USD y Plata pierde un 3.10% acumulando -8.17% en la semana.
- **Resumen:** Pese a la aversión al riesgo, los metales preciosos actúan como fuente de liquidez ante la fortaleza del dólar y el mantenimiento del rendimiento real positivo.
- **Contexto:** El informe COT muestra que los comerciales redujeron coberturas cortas netas, pero la liquidación de posiciones largas en papel especulativo ha sido dominante.
- **Confirmado vs. Hipótesis:** Confirmada la ruptura del VWAP diario del Oro (3,711 USD) y cotización bajo EMA20 (3,762 USD). Hipótesis: Riesgo de barrido adicional hacia 3,600 USD si el US10Y rebota sobre 4.90%.
- **Impacto:** Bajista para metales en el corto plazo; presión sobre mineras.
- **Activos afectados:** XAUUSD, XAGUSD, DXY.
- **Vigilar:** Cierre diario del oro relativo a su mínimo de 5 días en 3,662 USD.
- **Fuente:** CME Group / LME Metals Desk.

### 5. Debilidad en crudo WTI (-7.11% en 7 días) pese a estabilidad en 77 USD
- **Titular:** WTI cotiza en 77.24 USD tras un retroceso semanal severo por temores de desaceleración económica.
- **Resumen:** El crudo WTI permanece estancado en 77.24 USD (+0.05% intradía), muy por debajo de su EMA20 (83.39 USD) y operando en el extremo inferior del rango mensual (75.68 - 89.49 USD).
- **Contexto:** La rotación hacia sectores defensivos y la caída en el sector energético (XLE -7.36% en 7 días) reflejan menores expectativas de demanda fabril.
- **Confirmado vs. Hipótesis:** Confirmado régimen bajista en WTI con ADX en 25.0 y MACD diario bajista expandiendo. Hipótesis: Posible testeo del soporte estructural de 75.00 USD si los inventarios muestran acumulación.
- **Impacto:** Desinflacionario para yields de bonos, pero contractivo para acciones de energía.
- **Activos afectados:** WTI, XLE, US10Y.
- **Vigilar:** Mínimo de 20 días en 75.68 USD.
- **Fuente:** Energy Information Administration (EIA) / Reuters Commodities.

---

## 5. ANÁLISIS MACROECONÓMICO Y SENTIMIENTO

### Régimen y Condiciones Financieras
El régimen global se califica como **Risk-Off / Búsqueda de Liquidez en Dólar**. Las expectativas de política monetaria siguen condicionadas por la resistencia del mercado laboral y una inflación que no converge con la velocidad deseada, manteniendo el rendimiento del bono a 2 años en **4.82%** y la tasa del US10Y en **4.859%**. Aunque la curva US02Y-US10Y muestra una inversión casi nula (+3.9 bps), la persistencia de tasas reales elevadas sofoca la expansión de múltiplos bursátiles.

### Matriz de Correlación Intermercados (Pearson 15d)
1. **S&P 500 y Nasdaq 100 (r = +0.97):** Alineación casi simétrica. La debilidad en XLK (-1.85%) arrastra directamente al índice general.
2. **Oro y Plata (r = +0.92):** Comportamiento altamente acoplado; la plata amplifica a la baja las pérdidas del oro debido a su componente industrial.
3. **Oro y Nasdaq (r = +0.73):** Históricamente inusual, pero consistente en fases de desapalancamiento donde ambos activos sufren simultáneamente el shock alcista del DXY.
4. **BTC y S&P 500 (r = -0.29):** Desacoplamiento temporal. BTC ha experimentado su propio ciclo de capitulación y desapalancamiento con beta aislada y dominancia de ventas forzadas en spot.

### Flujo de Opciones y Derivados (BTC - Deribit / Binance / OKX)
- **Max Pain:** 47,000 USD (+3.12% sobre el spot actual de 45,577 USD).
- **Put/Call Ratio Global:** 0.82; no obstante, en el expiry inmediato (15-Dic-2026) el ratio escala a **1.01**, reflejando paridad en la demanda de coberturas bajistas.
- **Concentración de Liquidez:** Strikes clave en 46,500 USD (Puts 132.6 BTC) y soporte de opciones en 43,000 USD (Puts 179.0 BTC).
- **Funding Rate & Positioning:** Funding rate neutral-positivo insignificante (+0.0017% diario en BTC, pero negativo en ETH y SOL en -0.004%). El Long/Short ratio minorista en OKX es de **2.41 en BTC** y **3.62 en ETH y SOL**, indicando que la masa minorista continúa absorbiendo cuchillos cayendo, condición típica previa a barridos finales de liquidez hacia el soporte de 45,000 USD.

---

## 6. ANÁLISIS TÉCNICO MULTITEMPORAL

### 1. BITCOIN (BTCUSDT)
- **W1:** Estructuralmente bajista. Pérdida de la base del canal previo, cotizando ampliamente por debajo de las medias estructurales.
- **D1:** Tendencia bajista consolidada. Precio en 45,627.83 USD, operando a -34.5% de la EMA200 (69,656 USD). ADX diario en 48.8 (tendencia fuerte), RSI14 en 29.3 (zona de sobreventa, pero sin divergencia alcista confirmada).
- **4H:** Estructura bajista. Velas consecutivas bajo EMA20 (47,289 USD) y EMA55 (48,447 USD). La última vela 4H imprimió un rango amplio de expansión vendedora (O=46808, L=45055, C=45627) con volumen creciente (5,491 BTC).
- **1H / 15M:** Formación de rango estrecho post-liquidación entre 45,200 y 45,800 USD. Zona de rechazo de liquidez (SSL) testeada en 45,055 USD. Resistencia inmediata (Order Block bajista) en 46,475 - 46,800 USD.

### 2. S&P 500 (ES Futures)
- **W1:** Lateral-bajista en rango amplio.
- **D1:** Precio en 7,080.0 USD, por debajo de su EMA20 (7,280 USD) y EMA200 (7,375 USD, -4.0%). RSI en 36.6 y MACD expandiendo momentum negativo.
- **4H:** Resistencia dinámica en el VWAP diario (7,113 USD). Soporte crítico a testear en los mínimos recientes de 6,990 USD. Estructura de máximos descendentes intacta.

### 3. NASDAQ 100 (NQ Futures)
- **D1:** Precio en 26,392.5 USD, cotizando a -5.75% de la EMA200 (28,002 USD). RSI en 43.1 con ADX de 26.9.
- **4H:** Incapacidad de superar el VWAP diario (26,463 USD). Vulnerable a retestear el mínimo de 5 días en 25,638 USD si XLK continúa mostrando liquidaciones en la apertura de Wall Street.

### 4. ORO (XAUUSD)
- **D1:** Ruptura bajista en curso. Precio en 3,680.5 USD vs EMA20 de 3,762 USD y EMA200 de 4,166 USD (-11.67%). RSI en 40.7.
- **4H:** Pérdida de la zona de consolidación de 3,720 USD. El mínimo de 5 días (3,662 USD) actúa como primer soporte intermedio; su pérdida abriría el camino hacia 3,600 USD.

### 5. CRUDE OIL (WTI)
- **D1:** Precio en 77.24 USD, rechazado sistemáticamente por la EMA20 (83.39 USD). RSI en 32.7, comprimiéndose contra la banda inferior de Bollinger (BB% -0.04).
- **4H:** Lateralización en mínimos relativos (75.68 - 78.50 USD) sin divergencias ni volumen comprador institucional detectable.

---

## 7. INDICADORES Y DATOS DE CONFIRMACIÓN

- **Alineación de Tendencias (EMAs):** En BTC, ETH, SOL, NQ y Oro, el alineamiento de EMA20 < EMA55 < EMA200 confirma regímenes bajistas establecidos. La única excepción técnica es el DXY, con EMA20 > EMA55 > EMA200 (alcista pleno).
- **RSI & Momentum:** Condiciones de sobreventa técnica en BTC (29.3) y SOL (29.5) en temporalidad D1. Sin embargo, en fases de ADX elevado (>35), el RSI puede permanecer sobrevendido durante extensiones bajistas prolongadas.
- **Open Interest y Long/Short Imbalance:** El Long/Short Ratio de 3.62 en ETH y SOL revela que el mercado retail continúa intentando anticipar giros (catching the falling knife), lo que habitualmente actúa como combustible para barridos de liquidez bajista adicionales.
- **Divergencias:** No se observan divergencias alcistas válidas ni en D1 ni en 4H para los activos principales.

---

## 8. EVALUACIÓN DE SETUPS

### Setup Potencial A: BTCUSDT — Short en Pullback a Order Block 4H
- **Contexto:** Tendencia D1 fuertemente bajista (ADX 48.8), DXY en zona de máximos y régimen Risk-Off.
- **Zona de Entrada:** 46,450 - 46,800 USD (retesteo de zona de quiebre y wick de liquidación de 1h en 46,475 USD).
- **Condición de Activación:** Pullback correctivo en 15M/1H con rechazo en mecha y absorción de volumen vendedor sin superar los 47,000 USD.
- **Stop Loss:** 47,350 USD (por encima de la EMA20 en 4H: 47,289 USD).
- **Take Profit 1:** 45,100 USD (Low 24h / liquidez previa).
- **Take Profit 2:** 43,800 USD (extensión y soporte de opciones).
- **R:R:** 2.3:1.
- **Estado:** **NO ACTIVO (CONDICIONAL).** El precio cotiza en 45,621 USD; entrar en la base actual sin retroceso ofrece un R:R degradado y alto riesgo de squeeze hacia el Max Pain (47,000 USD).

### Setup Potencial B: S&P 500 (ES) — Short en Retesteo de VWAP
- **Contexto:** VIX en backwardation de corto plazo, rendimiento del dólar presionando activos de riesgo.
- **Zona de Entrada:** 7,110 - 7,130 USD (confluencia con VWAP diario en 7,113 USD).
- **Condición de Activación:** Falsa ruptura de VWAP y cierre 1H por debajo de 7,100 USD.
- **Stop Loss:** 7,175 USD.
- **Take Profit 1:** 7,000 USD.
- **Take Profit 2:** 6,900 USD (Low 20d).
- **R:R:** 2.4:1.
- **Estado:** **NO ACTIVO.** Requiere confirmación tras la campana de apertura de la sesión regular de Nueva York.

---

## 9. LA OPORTUNIDAD DEL DÍA

### Evaluación de Calidad y Criterios Institucionales
Al evaluar los activos analizados conforme a los filtros cuantitativos y de calibración (donde el hit-rate histórico reciente del 20% exige disciplina extrema y rechazo de setups marginales):

1. **BTCUSDT:** Pese a la tendencia bajista limpia, cotiza en sobreventa D1 (RSI 29.3), con el Max Pain de opciones en 47,000 USD (+3.1% arriba) y a escasos 500 dólares del mínimo de 24h. Entrar corto aquí vulnera la relación riesgo/beneficio mínima (2:1). Buscar largos contra el DXY y con Fear & Greed en 6 carece de soporte estructural.
2. **ES / NQ:** La apertura de Wall Street no ha tenido lugar; operar futuros en la sesión nocturna con un VIX superior a 24 y ratios de volumen parciales bajos expone la posición a deslizamientos y ruido intradiario.
3. **Oro / Plata / Petróleo:** Los metales operan en zonas de soporte intermedio sin confirmación de giro ni catalizadores limpios para continuación inmediata que cumplan >85 puntos de scoring.

**NO HAY OPORTUNIDAD DEL DÍA. NO OPERAR TAMBIÉN ES UNA DECISIÓN.**

La preservación de capital y la abstención táctica constituyen la postura matemáticamente óptima cuando los mercados se encuentran en régimen de liquidación acelerada, los activos beta cotizan en zonas extendidas intradía y no existen confirmaciones de entrada activas al momento del informe.

---

## 10. SISTEMA DE PUNTUACIÓN (SETUP CANDIDATO: BTC SHORT RETESTEO)

A efectos de auditoría metodológica, se desglosa el setup condicional evaluado en Bitcoin:

- **Contexto macro y fundamental:** 15 / 20 (Presión vendedora y DXY fuerte respaldan cortos, pero sobreventa limita agresividad).
- **Estructura multitemporal:** 18 / 25 (D1 y 4H alineados bajistas; falta consolidación en 1H/15M).
- **Indicadores y volumen:** 13 / 20 (Volumen confirma caída, pero RSI en 29.3 advierte riesgo de rebote correctivo).
- **Liquidez y posicionamiento:** 10 / 15 (L/S ratio desequilibrado genera riesgo de short squeeze hacia 47,000 USD).
- **Riesgo/beneficio y claridad de invalidación:** 14 / 20 (Setup no ejecutable a precios de mercado actuales; R:R proyectado condicional a fill alto).
- **TOTAL:** **70 / 100** → **Clasificación: Configuración débil / DESCARTAR OPERACIÓN INMEDIATA.**

---

## 11. GESTIÓN DEL RIESGO

- **Exposición Máxima:** 0.0% de capital en riesgo en este momento (Postura líquida).
- **Directriz de Ejecución:** Para cualquier orden condicionada que active en sesiones posteriores, el riesgo máximo no deberá exceder el 1.0% del capital operativo, considerando la volatilidad realizada a 30 días de BTC (40.76%) y del VIX (155.64%).
- **Dimensionamiento de Posición:** Si se activase el setup condicional en BTC (Entrada: 46,600 USD, SL: 47,350 USD, Distancia: 750 USD / 1.61%):
  $$\text{Tamaño de Posición (USD)} = \frac{\text{Capital} \times 0.01}{0.0161} \approx 62\% \text{ del capital (apalancamiento máx 1x)}$$

---

## 12. CALENDARIO ECONÓMICO Y EVENTOS (Próximas 24-48h)

| Evento | Fecha / Hora NY | Hora Chile | Importancia | Activos Afectados |
| :--- | :--- | :--- | :--- | :--- |
| **Apertura Regular Wall Street (Cash Open)** | 14-Dic 09:30 AM | 14-Dic 11:30 AM | 🔴 Alta | ES, NQ, VIX, Metales |
| **Subasta de Bonos del Tesoro US (3Y / 10Y)** | 14-Dic 01:00 PM | 14-Dic 03:00 PM | 🟡 Media | US10Y, US02Y, DXY |
| **Expiración de Opciones BTC Deribit (Daily)** | 15-Dic 04:00 AM | 15-Dic 06:00 AM | 🟡 Media | BTCUSDT (Max Pain 47k) |
| **Publicación Producción Industrial / Encuestas Fed**| 15-Dic 08:30 AM | 15-Dic 10:30 AM | 🟡 Media | DXY, ES, NQ |

---

## 13. CONCLUSIÓN Y PLAN DE ACCIÓN

- **Estado general del mercado:** Régimen de aversión al riesgo (**Risk-Off**), dominio absoluto del USD y estrés de volatilidad en renta variable y criptoactivos.
- **Principal riesgo del día:** Squeeze intradiario de posiciones cortas sobreapalancadas en BTC/ETH previo a la apertura de Nueva York, o aceleración de ventas en Wall Street si el S&P 500 quiebra los 7,000 puntos.
- **Activo que merece mayor atención:** **DXY (105.93)**. Su capacidad para romper y consolidar sobre 106.00 dictará si la liquidación de materias primas y criptomonedas continúa.
- **Mejor escenario alcista:** Retorno del S&P 500 sobre 7,120 USD y relajación del VIX bajo 23.0, lo que permitiría un rebote de alivio en BTC hacia 47,000 USD.
- **Mejor escenario bajista:** Rechazo en la apertura de contado de EE.UU., quiebre de 7,000 en ES y perforación de los 45,000 USD en BTC con destino a 43,500 USD.
- **Decisión del día:** **NO TRADE.** No forzar entradas sin la confirmación de retrocesos estructurados y resolución del desbalance en opciones de corto plazo.

---

## 14. REGLAS DE CALIDAD Y TRANSPARENCIA

1. Las cotizaciones utilizadas provienen estrictamente de los feeds provistos en el prompt: ES (7080.0), NQ (26392.5), BTC (45621.1), ETH (1382.64), SOL (55.56), Oro (3680.5), WTI (77.24), DXY (105.929), VIX (24.61), US02Y (4.82%), US10Y (4.859%).
2. Los activos XRP, Brent y Dow Jones han sido clasificados como "Dato no disponible" y marcados con `data_available: false` en el contrato JSON para evitar la invención de niveles o métricas técnicas.
3. Las probabilidades han sido rigurosamente calibradas para erradicar el sesgo previo de sobreconfianza (Brier score 0.258), anclándose por debajo del límite de calibración permitido (+10pp sobre el 20% histórico).

---