# Simulación de la entrada S1 (resultados)

Generado por `tools/spice/s1_sim.py` con ngspice. Modelo y supuestos en [`tools/README.md`](../../README.md#3-ngspice-la-entrada-s1).
Circuito: **rev. 5**, con R15 = 4.7 kΩ en paralelo con los LED del optoacoplador (salvo donde se indica).
Umbrales del GPIO del ESP32-C6 a 3,3 V: VIL = 0.825 V, VIH = 2.475 V. Antirrebote del firmware: 50 ms, muestreo cada 5 ms.
Interruptor cerrado de 200 ms a 700 ms.

## 1. Detección: interruptor cerrado y abierto

| Red | CTR | C5 | SW_IN cerrado (máx.) | Margen a VIL | Baja a VIL | Sube a VIH | Firmware: alterna tras cerrar / abrir | Alternancias |
|---|---|---|---|---|---|---|---|---|
| 100 V | mín. 20 % | 1.0 µF | 0.166 V | +0.659 V | 30 ms | 64 ms | 80 ms / 115 ms | 2 ✅ |
| 100 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.240 V | +0.585 V | 46 ms | 63 ms | 100 ms / 115 ms | 2 ✅ |
| 100 V | máx. 300 % | 1.0 µF | 0.078 V | +0.747 V | 3 ms | 64 ms | 55 ms / 115 ms | 2 ✅ |
| 108 V | mín. 20 % | 1.0 µF | 0.155 V | +0.670 V | 28 ms | 64 ms | 80 ms / 115 ms | 2 ✅ |
| 108 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.221 V | +0.604 V | 31 ms | 63 ms | 85 ms / 115 ms | 2 ✅ |
| 108 V | máx. 300 % | 1.0 µF | 0.073 V | +0.752 V | 2 ms | 65 ms | 55 ms / 115 ms | 2 ✅ |
| 120 V | mín. 20 % | 1.0 µF | 0.142 V | +0.683 V | 21 ms | 64 ms | 75 ms / 115 ms | 2 ✅ |
| 120 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.200 V | +0.625 V | 28 ms | 63 ms | 80 ms / 115 ms | 2 ✅ |
| 120 V | máx. 300 % | 1.0 µF | 0.066 V | +0.759 V | 2 ms | 65 ms | 55 ms / 115 ms | 2 ✅ |
| 132 V | mín. 20 % | 1.0 µF | 0.132 V | +0.693 V | 20 ms | 64 ms | 70 ms / 115 ms | 2 ✅ |
| 132 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.183 V | +0.642 V | 21 ms | 64 ms | 75 ms / 115 ms | 2 ✅ |
| 132 V | máx. 300 % | 1.0 µF | 0.061 V | +0.764 V | 2 ms | 65 ms | 55 ms / 115 ms | 2 ✅ |
| 100 V | mín. 20 %, cae bajo 1 mA | 0.6 µF | 0.365 V | +0.460 V | 29 ms | 37 ms | 80 ms / 90 ms | 2 ✅ |
| 120 V | máx. 300 % | 1.2 µF | 0.057 V | +0.768 V | 2 ms | 78 ms | 55 ms / 130 ms | 2 ✅ |

*Alternancias*: veces que el firmware real (modo palanca) alternaría la luz. Lo correcto es **2**: una al cerrar y otra al abrir; el rizado de 120 Hz no debe provocar ninguna más.

## 2. Potencia y tensión en cada resistencia de 39 kΩ

| Red | Corriente (rms) | Potencia por resistencia | % de 0,25 W | Tensión de pico por resistencia |
|---|---|---|---|---|
| 100 V | 0.847 mA | 28.0 mW | 11 % | 47 V |
| 120 V | 1.018 mA | 40.4 mW | 16 % | 56 V |
| 132 V | 1.120 mA | 48.9 mW | 20 % | 62 V |
| 140 V | 1.188 mA | 55.1 mW | 22 % | 66 V |
| 240 V (error de conexión a 240 V) | 2.043 mA | 162.8 mW | 65 % | 113 V |

## 3. Interruptor abierto con cable largo (acoplamiento capacitivo)

Con S1 abierto, el hilo que va del interruptor al módulo puede correr junto a L. Su capacidad deja pasar una corriente de fuga hacia los LED del optoacoplador; R15 la desvía mientras la tensión de los LED no llega a su umbral (~0,9 V). Peor caso: 132 V.

**Regla de instalación** (README, sección *Instalación eléctrica*): hilo S1 de **20 m como máximo**, es decir, hasta 2 nF con 100 pF/m. Se exige que hasta ahí **nunca** se lea "cerrado", ni siquiera con la cota más pesimista del CTR. En la instalación recomendada (módulo en la misma caja que el interruptor) el hilo mide centímetros.

El modelo "CTR máx. 300 %" constante es una cota muy pesimista: supone 300 % incluso con decenas de µA en el LED. El real queda entre las filas "máx. 300 %, cae bajo 1 mA" y "mín. 20 %, cae bajo 1 mA", según la curva CTR–IF del LTV-814.

| Capacidad L–S1 | Cable aprox. (50–100 pF/m ⚠) | CTR | SW_IN mín. | SW_IN medio | Lectura del GPIO | Alternancias del firmware |
|---|---|---|---|---|---|---|
| 1 nF | 10–20 m | máx. 300 % | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 1 nF | 10–20 m | máx. 300 %, cae bajo 1 mA | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 1 nF | 10–20 m | mín. 20 %, cae bajo 1 mA | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 2 nF | 20–40 m | máx. 300 % | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 2 nF | 20–40 m | máx. 300 %, cae bajo 1 mA | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 2 nF | 20–40 m | mín. 20 %, cae bajo 1 mA | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 3 nF | 30–60 m | máx. 300 % | 2.63 V | 2.67 V | abierto ✅ | 0 |
| 3 nF | 30–60 m | máx. 300 %, cae bajo 1 mA | 3.29 V | 3.29 V | abierto ✅ | 0 |
| 3 nF | 30–60 m | mín. 20 %, cae bajo 1 mA | 3.30 V | 3.30 V | abierto ✅ | 0 |
| 5 nF | 50–100 m | máx. 300 % | 0.01 V | 0.10 V | **cerrado (falso)** ❌ | 1 |
| 5 nF | 50–100 m | máx. 300 %, cae bajo 1 mA | 2.43 V | 2.46 V | ⚠ zona indefinida | 0 |
| 5 nF | 50–100 m | mín. 20 %, cae bajo 1 mA | 3.24 V | 3.24 V | abierto ✅ | 0 |
| 10 nF | 100–200 m | máx. 300 % | 0.00 V | 0.03 V | **cerrado (falso)** ❌ | 1 |
| 10 nF | 100–200 m | máx. 300 %, cae bajo 1 mA | 0.01 V | 0.08 V | **cerrado (falso)** ❌ | 1 |
| 10 nF | 100–200 m | mín. 20 %, cae bajo 1 mA | 2.58 V | 2.61 V | abierto ✅ | 0 |
| 20 nF | 200–400 m | máx. 300 % | 0.00 V | 0.01 V | **cerrado (falso)** ❌ | 1 |
| 20 nF | 200–400 m | máx. 300 %, cae bajo 1 mA | 0.00 V | 0.03 V | **cerrado (falso)** ❌ | 1 |
| 20 nF | 200–400 m | mín. 20 %, cae bajo 1 mA | 0.34 V | 0.44 V | **cerrado (falso)** ❌ | 1 |

## 4. Elección de R15 (Rb, en paralelo con los LED)

Más pequeña desvía más fuga (más cable tolerado), pero también roba corriente a la detección normal. Detección: 100 V, CTR mínimo que cae bajo 1 mA y C5 de 0,6 µF (el peor caso de rizado). Cable: 132 V y CTR máximo constante (la cota más pesimista).

| R15 | Detección a 100 V: SW_IN máx. | Margen a VIL | Alternancias | Cable máximo tolerado |
|---|---|---|---|---|
| sin R15 (rev. 4) | 0.252 V ✅ | +0.573 V | 2 | < 0,5 nF (< 5 m) |
| 5.6 kΩ | 0.346 V ✅ | +0.479 V | 2 | 2 nF (~20–40 m) |
| **4.7 kΩ (rev. 5)** | 0.365 V ✅ | +0.460 V | 2 | 3 nF (~30–60 m) |
| 3.9 kΩ | 0.391 V ✅ | +0.434 V | 2 | 3 nF (~30–60 m) |
| 3.3 kΩ | 0.443 V ✅ | +0.382 V | 2 | 4 nF (~40–80 m) |
| 2.7 kΩ | 0.913 V ❌ | -0.088 V | 2 | 5 nF (~50–100 m) |

Se elige **4,7 kΩ**: la tirada tolerada pasa de menos de 5 m a 30–60 m conservando 0,46 V de margen en la detección. Por debajo de ~3 kΩ la detección se rompe (2,7 kΩ ya no cumple), así que no conviene acercarse. R15 disipa menos de 0,3 mW (solo ve la tensión de los LED, ~1 V), así que vale una 0603. Va en el lado de red, entre los pines 1 y 2 de U3.

![SW_IN al cerrar y abrir](s1_deteccion.svg)

![SW_IN con cable largo](s1_cable_largo.svg)

## Veredicto

✅ **Criterios de la especificación (§10): se cumplen.** S1 se detecta en todo el rango, con margen, y el firmware alterna exactamente una vez por maniobra; la potencia en las resistencias queda muy por debajo del límite.

✅ **Regla de instalación: se cumple.** Con R15 = 4.7 kΩ y hasta 20 m de hilo S1, con el interruptor abierto siempre se lee "abierto", incluso con la cota más pesimista del CTR.

