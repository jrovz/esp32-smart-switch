# Auditoría de la PCB V2 rev. 4

**Fecha:** 2026-12-01
**Archivo:** `hardware/plc_esp32_v2.kicad_pcb`
**Herramientas:** KiCad 10.0.8 (`kicad-cli`, API `pcbnew`), medición geométrica independiente del cobre con numpy, y hojas de datos oficiales (ESP32-C6-MINI-1 v1.5 y Diodes AP7361C DS37274).

**Resultado:** la placa está apta para fabricar. La auditoría encontró 2 problemas, ya corregidos:
- la BOM no fijaba la variante del regulador;
- los taladros PTH y NPTH estaban en un solo archivo.

Quedan 3 observaciones menores y 1 riesgo de RF que se valida en el banco de pruebas.

## 1. Verificación eléctrica

| Comprobación | Resultado |
|---|---|
| ERC | 0 violaciones |
| DRC, con zonas rellenadas de nuevo (`--refill-zones`) | 0 errores, 0 conexiones pendientes |
| Avisos de DRC | 5 de serigrafía cortada por el borde (contornos de librería de U1, U3 y PS1) y 1 de huella distinta de la librería (courtyard de U1 recortado a propósito) |
| Paridad con el esquemático | 0 discrepancias reales. Hay 49 avisos del campo interno `ki_fp_filters` |
| Gerbers frente a la placa | Se regeneraron y se compararon: son idénticos |

## 2. Aislamiento entre red (HV) y baja tensión (LV)

Se midió sobre la geometría real del cobre (pads, pistas, vías y zonas rellenas), sin depender de las reglas de KiCad.

| Medida | Exigido | Medido |
|---|---|---|
| HV ↔ LV en la misma cara | ≥ 4 mm de aire y ≥ 6 mm de fuga | **7,5 mm** (U3 ↔ plano GND_B) |
| Barrera | — | El cobre LV termina en y = 32,95 mm y el HV empieza en y = 40,02 mm, en ambas caras |
| HV en una cara frente a LV en la otra | Sin solapes | Ninguno |
| Entre redes HV distintas | ≥ 2 mm (≥ 0,5 mm entre OPTO_A y N) | 0,76 mm (OPTO_A ↔ N, LED del opto a ~1,2 V); 1,8 mm en la cadena S1 (regla de 1 mm) |
| Cobre HV ↔ borde exterior | Aislamiento básico frente a la caja metálica | 3,9 mm (/L). Las ranuras internas son parte de la barrera |
| Agujero H3 (lado de red) ↔ cobre HV | ≥ 3 mm | 3,9 mm. H4: 7,3 mm |
| Cobre LV ↔ borde | ≥ 0,5 mm | 0,5 mm |

## 3. Corriente, pistas y fabricabilidad

| Comprobación | Resultado |
|---|---|
| Ruta de carga L → K1 → L_OUT | 3,0 mm. IPC-2221 pide 2,77 mm para 5 A con 10 °C de subida en 1 oz |
| /L de 1,0 mm | Solo es la rama hacia F1 y la fuente (~10 mA). Correcto |
| Pista más fina | 0,187 mm; ninguna baja de 0,127 mm |
| Vías | 105 de 0,6/0,3 mm (anillo de 0,15 mm); ninguna en redes HV |
| Anillo anular mínimo en PTH | 0,25 mm (pines de blindaje de J2) |
| Puente de máscara mínimo | 0,2 mm (paso de 0,5 mm del USB-C) |
| Planos GND | 2 islas por cara, todas conectadas. Térmico de 0,3/0,4 mm en los pads THT |
| Antena | La zona de exclusión de U1 prohíbe pistas, vías y relleno. La antena sobresale 5,2 mm del borde |

## 4. Pines y polaridad (contra las hojas de datos oficiales)

| Pieza | Verificación |
|---|---|
| U1 ESP32-C6-MINI-1 | Tabla 2 (datasheet v1.5): coinciden los 15 pines usados. GPIO14 sale por el pin 19. Arranque: GPIO8 y GPIO9 con pull-up; GPIO4, 5 y 15 flotando (estado por defecto) |
| U2 AP7361C-33E | SOT223 "E": 1 = IN (+5V), 2 = GND (pestaña), 3 = OUT (+3V3). Coincide |
| U3 LTV-814S | 1–2 LED (OPTO_A, N), 3 emisor a GND, 4 colector a SW_IN |
| D1, D2, LED1 | Cátodo de D1 a +5V (rueda libre), D2 de VBUS a +5V, LED1 con cátodo a GND |
| Q1 AO3400A | G = Q1_G, S = GND, D = RELAY_COIL |
| U4, U5 | GND en el pin 2. U5 protege SDA, SCL, BTN, LED y 3V3 de J3 |
| PS1, F1, RV1, J1 | Fusible antes del varistor; HLK-PM01 con -Vout = GND y +Vout = +5V |
| J3 | 1 = 3V3, 2 = GND, 3 = SDA, 4 = SCL, 5 = BTN, 6 = LED; pads de retención a GND |

## 5. Mecánica y 3D

- **Placa:** 50 × 71,5 mm. Agujeros M3 a 43 × 64,5 mm, iguales que en la escena de Blender.
- **Alturas medidas en el modelo 3D:** el componente más alto llega a 24,5 mm sobre el fondo de la caja y la clavija de J3 a 17,2 mm. El fondo de la tapa queda a 36,6 mm, así que hay **12,1 mm** de holgura.
- **Modelos 3D:** las 40 huellas con cuerpo tienen modelo. Las 11 restantes son pads de prueba y agujeros.

## 6. Hallazgos

| # | Severidad | Hallazgo | Estado |
|---|---|---|---|
| A1 | **Alta** | La BOM no fijaba la variante de U2. Comprar la AP7361C-33**ER** (SOT223R, pinout invertido) destruiría el regulador | ✅ Corregido: MPN `AP7361C-33E-13` con nota. También se añadieron MPN a PS1, Q1, U4, U5 y D2 |
| A2 | Media | Un solo `.drl` mezclaba agujeros metalizados y no metalizados. El fabricante podría metalizar H1–H4 y las guías de J2 | ✅ Corregido: `-PTH.drl` y `-NPTH.drl` por separado (el ZIP pasa de 12 a 14 archivos) |
| A3 | Baja | El plano GND queda a 0,25 mm de H1 y H2. La cabeza del tornillo apoya sobre la máscara encima de GND (MBTS), sin riesgo eléctrico | Se acepta. Opcional: anillo libre de cobre de Ø 6 mm |
| A4 | Baja | VBUS tiene tramos estrangulados a 0,187 mm por el autorruteador (~0,7 A de capacidad frente a < 0,5 A de uso) | Se acepta. Opcional: VBUS en la clase PWR_LV |
| A5 | Baja | Las referencias de C7, TP3 y TP6 pasaron a la capa Fab por falta de espacio en la serigrafía | Se acepta (están en el plano de montaje) |
| A6 | Riesgo | La caja de acero atenúa el WiFi: solo la tapa impresa deja salir la señal y la antena queda a ~11 mm de la pared | Medir el RSSI con la tapa puesta. Alternativas: caja plástica o ESP32-C6-MINI-1U con antena externa |

**Datos ⚠ pendientes de verificar en las hojas de datos de cada pieza:** alturas del relé y de la fuente, y capacidad típica del ESDA6V1-5SC6 (la de 100 pF ya está cubierta en el cálculo del I²C).
