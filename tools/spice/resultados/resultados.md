# Simulación de la entrada S1 (resultados)

Generado por `tools/spice/s1_sim.py` con ngspice. Modelo y supuestos en [`tools/README.md`](../../README.md#3-ngspice-la-entrada-s1).
Umbrales del GPIO del ESP32-C6 a 3,3 V: VIL = 0.825 V, VIH = 2.475 V. Antirrebote del firmware: 50 ms, muestreo cada 5 ms.
Interruptor cerrado de 200 ms a 700 ms.

## 1. Detección: interruptor cerrado y abierto

| Red | CTR | C5 | SW_IN cerrado (máx.) | Margen a VIL | Baja a VIL | Sube a VIH | Firmware: alterna tras cerrar / abrir | Alternancias |
|---|---|---|---|---|---|---|---|---|
| 100 V | mín. 20 % | 1.0 µF | 0.103 V | +0.722 V | 20 ms | 64 ms | 75 ms / 115 ms | 2 ✅ |
| 100 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.167 V | +0.658 V | 22 ms | 64 ms | 75 ms / 115 ms | 2 ✅ |
| 100 V | máx. 300 % | 1.0 µF | 0.022 V | +0.803 V | 2 ms | 65 ms | 55 ms / 120 ms | 2 ✅ |
| 108 V | mín. 20 % | 1.0 µF | 0.098 V | +0.727 V | 19 ms | 64 ms | 70 ms / 115 ms | 2 ✅ |
| 108 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.156 V | +0.669 V | 21 ms | 64 ms | 75 ms / 115 ms | 2 ✅ |
| 108 V | máx. 300 % | 1.0 µF | 0.021 V | +0.804 V | 2 ms | 65 ms | 55 ms / 120 ms | 2 ✅ |
| 120 V | mín. 20 % | 1.0 µF | 0.091 V | +0.734 V | 15 ms | 64 ms | 65 ms / 115 ms | 2 ✅ |
| 120 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.143 V | +0.682 V | 19 ms | 64 ms | 70 ms / 115 ms | 2 ✅ |
| 120 V | máx. 300 % | 1.0 µF | 0.020 V | +0.805 V | 2 ms | 65 ms | 55 ms / 120 ms | 2 ✅ |
| 132 V | mín. 20 % | 1.0 µF | 0.085 V | +0.740 V | 13 ms | 64 ms | 65 ms / 115 ms | 2 ✅ |
| 132 V | mín. 20 %, cae bajo 1 mA | 1.0 µF | 0.132 V | +0.693 V | 14 ms | 64 ms | 65 ms / 115 ms | 2 ✅ |
| 132 V | máx. 300 % | 1.0 µF | 0.019 V | +0.806 V | 2 ms | 65 ms | 55 ms / 120 ms | 2 ✅ |
| 100 V | mín. 20 %, cae bajo 1 mA | 0.6 µF | 0.252 V | +0.573 V | 13 ms | 38 ms | 65 ms / 90 ms | 2 ✅ |
| 120 V | máx. 300 % | 1.2 µF | 0.018 V | +0.807 V | 2 ms | 78 ms | 55 ms / 130 ms | 2 ✅ |

*Alternancias*: veces que el firmware real (modo palanca) alternaría la luz. Lo correcto es **2**: una al cerrar y otra al abrir; el rizado de 120 Hz no debe provocar ninguna más.

## 2. Potencia y tensión en cada resistencia de 39 kΩ

| Red | Corriente (rms) | Potencia por resistencia | % de 0,25 W | Tensión de pico por resistencia |
|---|---|---|---|---|
| 100 V | 0.847 mA | 28.0 mW | 11 % | 47 V |
| 120 V | 1.017 mA | 40.4 mW | 16 % | 56 V |
| 132 V | 1.120 mA | 48.9 mW | 20 % | 62 V |
| 140 V | 1.188 mA | 55.1 mW | 22 % | 66 V |
| 240 V (error de conexión a 240 V) | 2.043 mA | 162.8 mW | 65 % | 113 V |

## 3. Interruptor abierto con cable largo (acoplamiento capacitivo)

Con S1 abierto, el hilo que va del interruptor al módulo puede correr junto a L. Su capacidad deja pasar una corriente de fuga por los LED del optoacoplador (no hay resistencia en paralelo con ellos). Peor caso: 132 V.

**En la instalación prevista** (módulo dentro de la misma caja que el interruptor de pared) ese hilo mide centímetros: muy por debajo de 0,5 nF, sin riesgo. Esta sección importa si el interruptor queda **lejos** del módulo (otra caja, conmutados, tiradas largas).

El modelo "CTR máx. 300 %" constante es una cota muy pesimista: supone 300 % incluso con decenas de µA en el LED. El real queda entre las filas "máx. 300 %, cae bajo 1 mA" y "mín. 20 %, cae bajo 1 mA", según la curva CTR–IF del LTV-814.

| Capacidad L–S1 | Cable aprox. (50–100 pF/m ⚠) | CTR | SW_IN mín. | SW_IN medio | Lectura del GPIO | Alternancias del firmware |
|---|---|---|---|---|---|---|
| 0.5 nF | 5–10 m | máx. 300 % | 0.14 V | 0.20 V | **cerrado (falso)** ❌ | 1 |
| 0.5 nF | 5–10 m | máx. 300 %, cae bajo 1 mA | 3.21 V | 3.21 V | abierto ✅ | 0 |
| 0.5 nF | 5–10 m | mín. 20 %, cae bajo 1 mA | 3.29 V | 3.29 V | abierto ✅ | 0 |
| 1 nF | 10–20 m | máx. 300 % | 0.02 V | 0.05 V | **cerrado (falso)** ❌ | 1 |
| 1 nF | 10–20 m | máx. 300 %, cae bajo 1 mA | 2.94 V | 2.95 V | abierto ✅ | 0 |
| 1 nF | 10–20 m | mín. 20 %, cae bajo 1 mA | 3.28 V | 3.28 V | abierto ✅ | 0 |
| 2 nF | 20–40 m | máx. 300 % | 0.01 V | 0.02 V | **cerrado (falso)** ❌ | 1 |
| 2 nF | 20–40 m | máx. 300 %, cae bajo 1 mA | 1.88 V | 1.92 V | ⚠ zona indefinida | 0 |
| 2 nF | 20–40 m | mín. 20 %, cae bajo 1 mA | 3.21 V | 3.21 V | abierto ✅ | 0 |
| 5 nF | 50–100 m | máx. 300 % | 0.00 V | 0.01 V | **cerrado (falso)** ❌ | 1 |
| 5 nF | 50–100 m | máx. 300 %, cae bajo 1 mA | 0.01 V | 0.06 V | **cerrado (falso)** ❌ | 1 |
| 5 nF | 50–100 m | mín. 20 %, cae bajo 1 mA | 2.73 V | 2.75 V | abierto ✅ | 0 |
| 10 nF | 100–200 m | máx. 300 % | 0.00 V | 0.00 V | **cerrado (falso)** ❌ | 1 |
| 10 nF | 100–200 m | máx. 300 %, cae bajo 1 mA | 0.00 V | 0.02 V | **cerrado (falso)** ❌ | 1 |
| 10 nF | 100–200 m | mín. 20 %, cae bajo 1 mA | 1.31 V | 1.36 V | ⚠ zona indefinida | 0 |
| 20 nF | 200–400 m | máx. 300 % | 0.00 V | 0.00 V | **cerrado (falso)** ❌ | 1 |
| 20 nF | 200–400 m | máx. 300 %, cae bajo 1 mA | 0.00 V | 0.01 V | **cerrado (falso)** ❌ | 1 |
| 20 nF | 200–400 m | mín. 20 %, cae bajo 1 mA | 0.02 V | 0.09 V | **cerrado (falso)** ❌ | 1 |

## 4. Propuesta: resistencia Rb en paralelo con los LED del optoacoplador

No está en la rev. 4. Rb desvía la corriente de fuga del cableado mientras la tensión de los LED no llega a su umbral (~0,9 V). Se comprueba que no estropea la detección (100 V, CTR mínimo que cae bajo 1 mA, C5 de 0,6 µF: el peor caso de rizado) y cuánto cable aguanta con el CTR máximo constante (la cota más pesimista).

| Rb | Detección a 100 V: SW_IN máx. | Alternancias | Cable (132 V) con CTR máx. constante: SW_IN mín. | | |
|---|---|---|---|---|---|
| | | | **2 nF** | **5 nF** | **10 nF** |
| sin Rb (rev. 4) | 0.252 V ✅ | 2 | 0.01 V ❌ | 0.00 V ❌ | 0.00 V ❌ |
| 22 kΩ | 0.276 V ✅ | 2 | 0.01 V ❌ | 0.00 V ❌ | 0.00 V ❌ |
| 10 kΩ | 0.304 V ✅ | 2 | 0.68 V ❌ | 0.00 V ❌ | 0.00 V ❌ |
| 4.7 kΩ | 0.365 V ✅ | 2 | 3.30 V ✅ | 0.01 V ❌ | 0.00 V ❌ |

Rb disipa menos de 0,3 mW (solo ve la tensión de los LED, ~1 V), así que vale una 0603. Va en el lado de red, entre los pines 1 y 2 de U3, que ya están a la misma distancia de aislamiento.

![SW_IN al cerrar y abrir](s1_deteccion.svg)

![SW_IN con cable largo](s1_cable_largo.svg)

## Veredicto

✅ **Criterios de la especificación (§10): se cumplen.** S1 se detecta en todo el rango, con margen, y el firmware alterna exactamente una vez por maniobra; la potencia en las resistencias queda muy por debajo del límite.

⚠ **Riesgo fuera de la especificación: interruptor lejos del módulo.** Si el hilo de S1 corre decenas de metros junto a L, con el interruptor abierto puede leerse "cerrado". Cuánto cable se tolera depende de cómo cae el CTR del LTV-814 con corrientes de decenas de µA (curva CTR–IF de la hoja de datos, o medirlo). En la instalación prevista, con el interruptor en la misma caja, no aplica. Casos con 2 nF o menos que entran en riesgo:

- S1 abierto con 0.5 nF de cable y CTR máx. 300 %: SW_IN mínimo 0.14 V
- S1 abierto con 1 nF de cable y CTR máx. 300 %: SW_IN mínimo 0.02 V
- S1 abierto con 2 nF de cable y CTR máx. 300 %: SW_IN mínimo 0.01 V
- S1 abierto con 2 nF de cable y CTR máx. 300 %, cae bajo 1 mA: SW_IN mínimo 1.88 V

