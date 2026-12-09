# Auditoría de la PCB V2 rev. 6

**Fecha:** 2026-12-09 (rev. 6). La auditoría completa de la rev. 4 es del 2026-12-01 y la de la rev. 5 del 2026-12-08; esta versión repite sus comprobaciones sobre la placa rev. 6, que se volvió a colocar y rutear entera.
**Archivo:** `hardware/plc_esp32_v2.kicad_pcb`
**Herramientas:** KiCad 10.0.8 (`kicad-cli`, API `pcbnew`), medición geométrica independiente del cobre, ngspice 42 para la entrada S1 y hojas de datos oficiales (ESP32-C6-MINI-1 v1.5 y Diodes AP7361C DS37274).

**Qué cambia en la rev. 6 (placa de producto):**
- **Tamaño:** 50 × 64,5 mm (antes 50 × 71,5; −10 % de área), con esquinas redondeadas de 2,5 mm. Agujeros M3 a 43 × 57,5 mm.
- **J1:** bornera de tornillo M3 **DORABO DB302-5.0-4P** (LCSC C5143708), paso 5,0 mm, cable de hasta 12 AWG / 4 mm², cURus 300 V / 20 A. Sustituye a la DB128V de 5,08 mm.
- **F1:** fusible SMD **Littelfuse 0443.500DR** (NANO2 443, 250 VAC, T500mA, 50 A de corte, UL E10480; LCSC C315874) en la cara inferior, bajo PS1. Sustituye al TR5 de 10 × 10 mm.
- **J2:** misma huella; el MPN pasa a YUWENFA PTCFW-H12E-017 (LCSC C54829825), con dos segundas fuentes.
- **R1–R3** se mueven junto al borde derecho; **todas las pistas de red** se trazaron de nuevo y la baja tensión se volvió a autorrutear.
- **Acabado:** máscara negra, serigrafía blanca y ENIG (declarados en el stackup y en el `.gbrjob`). Serigrafía nueva: rótulos N / LOAD / L / S1, bloque de advertencia con símbolo de riesgo eléctrico y características, aviso bilingüe en la cara inferior, bloque de identificación con QR y autoría ("Diseño: Ing. Juan Rodríguez") en la zona de baja tensión de la cara inferior.

**Qué cambió en la rev. 5:** solo se añade **R15** (4,7 kΩ, 0603). Va en la cara inferior, en paralelo con los LED del optoacoplador U3 (pines 1 y 2, redes `OPTO_A` y `N`). Su función es desviar la fuga capacitiva del cable de S1 (hallazgo A7). Se incorporó con una edición puntual de la placa, sin repetir el autorruteo, así que el resto del cobre no cambia.

**Resultado:** la placa está apta para fabricar.
- **Problemas encontrados en la auditoría:** 3, todos corregidos (2 en la rev. 4 y 1 en la rev. 5). La rev. 6 no añade ninguno.
- **Pendientes:** 4 observaciones menores y 1 riesgo de RF que se valida en el banco de pruebas.

## 1. Verificación eléctrica

| Comprobación | Resultado |
|---|---|
| ERC | 0 violaciones |
| DRC, con zonas rellenadas de nuevo | 0 errores, 0 conexiones pendientes |
| Avisos de DRC | 8, ninguno de aislamiento: 7 de serigrafía cortada por el borde (contornos de U1, U3 y PS1, y el de J1, cuyo cuerpo queda enrasado con el borde inferior) y 1 de huella distinta de la librería (courtyard de U1 recortado a propósito) |
| Paridad con el esquemático | 0 discrepancias reales. Hay 50 avisos del campo interno `ki_fp_filters`, uno por huella |
| Gerbers frente a la placa | Se regeneraron todos (rev. 6 cambia cobre, máscara, pasta, serigrafía, contorno y taladros). El `.gbrjob` declara máscara negra, serigrafía blanca y ENIG |

## 2. Aislamiento entre red (HV) y baja tensión (LV)

Se midió sobre la geometría real del cobre (pads, pistas, vías y zonas rellenas), sin depender de las reglas de KiCad. En la rev. 6 se midió con un script nuevo: exporta los polígonos de cobre con la API `pcbnew` y calcula en Python la distancia mínima entre cada polígono de red y cada polígono de baja tensión, por cara.

| Medida | Exigido | Medido |
|---|---|---|
| HV ↔ LV, cara inferior | ≥ 4 mm de aire y ≥ 6 mm de fuga | **7,2 mm** (pad OPTO_A de U3 ↔ pista de +5V); 7,65 mm hasta el plano GND |
| HV ↔ LV, cara superior | ≥ 4 mm de aire y ≥ 6 mm de fuga | **> 8 mm** en todos los pares |
| Barrera | — | Igual que en la rev. 5: el cobre LV termina en y ≈ 33 mm y el HV empieza en y = 40,02 mm (pads de U3), en ambas caras. F1 (y = 44,8–48,2 mm) queda dentro de la zona HV |
| HV en una cara frente a LV en la otra | Sin solapes | Ninguno |
| Entre redes HV distintas | ≥ 2 mm (≥ 0,5 mm entre OPTO_A y N) | 0,76 mm entre OPTO_A y N en los pines de U3, LED a ~1,2 V. **0,85 mm entre los pads de R15**, misma pareja de redes. 1,8 mm en la cadena S1 (regla de 1 mm) |
| Cobre HV ↔ borde exterior | Aislamiento básico frente a la caja metálica | **2,6 mm** (pad de R2, red S1_A; antes 3,9 mm). A eso se suma el hueco hasta la pared de la caja (interior ≈ 53 mm frente a 50 mm de placa). Las ranuras internas son parte de la barrera |
| Agujeros de montaje ↔ cobre HV | ≥ 3 mm (regla de DRC) | H3: 4,9 mm (L_F). **H4: 3,6 mm** (pista de S1) |
| Cobre LV ↔ borde | ≥ 0,5 mm | 0,5 mm |

## 3. Corriente, pistas y fabricabilidad

| Comprobación | Resultado |
|---|---|
| Ruta de carga L → K1 → L_OUT | 3,0 mm. IPC-2221 pide 2,77 mm para 5 A con 10 °C de subida en 1 oz |
| /L de 1,0 mm | Solo es la rama hacia F1 y la fuente (~10 mA). Correcto |
| F1 SMD | Pads de 3,25 × 3,43 mm según la hoja de datos de Littelfuse (rev. 06/23/16). Corriente de trabajo ~71 mA frente a 500 mA nominales; no necesita el cobre de 10 mm que la hoja pide para disipar a plena carga |
| R15 | Dos tramos de 0,5 mm hasta las pistas existentes de U3.1 y U3.2. Disipa < 0,3 mW, porque solo ve la tensión de los LED (~1 V) |
| Pista más fina | 0,187 mm; ninguna baja de 0,127 mm |
| Vías | 104 de 0,6/0,3 mm (anillo de 0,15 mm); ninguna en redes HV |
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
| **R15** | Pin 1 = OPTO_A (U3.1) y pin 2 = N (U3.2): en paralelo con los LED de U3, como en el esquemático. Comprobado en la netlist y en la PCB |
| D1, D2, LED1 | Cátodo de D1 a +5V (rueda libre), D2 de VBUS a +5V, LED1 con cátodo a GND |
| Q1 AO3400A | G = Q1_G, S = GND, D = RELAY_COIL |
| U4, U5 | GND en el pin 2. U5 protege SDA, SCL, BTN, LED y 3V3 de J3 |
| PS1, F1, RV1, J1 | Fusible antes del varistor; HLK-PM01 con -Vout = GND y +Vout = +5V. J1 (DB302): 1 = N, 2 = L_OUT, 3 = L, 4 = S1, igual que en la serigrafía |
| J3 | 1 = 3V3, 2 = GND, 3 = SDA, 4 = SCL, 5 = BTN, 6 = LED; pads de retención a GND |

## 5. Entrada S1 (simulación)

Simulada con ngspice ([`tools/spice/`](../tools/spice/), [resultados](../tools/spice/resultados/resultados.md)), con la señal pasada por el antirrebote real del firmware:

| Comprobación | Criterio | Rev. 5 |
|---|---|---|
| `SW_IN` con S1 cerrado, peor caso (100 V, CTR mínimo, C5 = 0,6 µF) | < 0,8 V | 0,365 V |
| Potencia por resistencia a 140 V | < 50 % de 0,25 W | 22 % |
| Alternancias del firmware por maniobra | Exactamente una | Una en todos los casos |
| S1 abierto con 20 m de hilo (2 nF), 132 V, CTR pesimista | Se lee "abierto" | Sí |

## 6. Mecánica y 3D

- **Placa:** 50 × 64,5 mm, esquinas de radio 2,5 mm. Agujeros M3 a 43 × 57,5 mm. ⚠ La escena de Blender de la animación de montaje (`docs/animacion/`) sigue con la placa de 71,5 mm.
- **Alturas medidas en el modelo 3D:** el componente más alto llega a 24,5 mm sobre el fondo de la caja y la clavija de J3 a 17,2 mm. El fondo de la tapa queda a 36,6 mm, así que hay **12,1 mm** de holgura. Son las de la rev. 5: la rev. 6 no cambia ni el relé ni la fuente, y la bornera DB302 (13,5 mm) es más baja que ambos.
- **Modelos 3D:** las huellas con cuerpo tienen modelo. J1 usa el STEP de la Phoenix MKDS 1,5 escalado al fondo de 9 mm del DB302, que es solo aproximado; F1 no tiene modelo 3D.

## 7. Hallazgos

| # | Severidad | Hallazgo | Estado |
|---|---|---|---|
| A1 | **Alta** | La BOM no fijaba la variante de U2. Comprar la AP7361C-33**ER** (SOT223R, pinout invertido) destruiría el regulador | ✅ Corregido (rev. 4): MPN `AP7361C-33E-13` con nota. También se añadieron MPN a PS1, Q1, U4, U5 y D2 |
| A2 | Media | Un solo `.drl` mezclaba agujeros metalizados y no metalizados. El fabricante podría metalizar H1–H4 y las guías de J2 | ✅ Corregido (rev. 4): `-PTH.drl` y `-NPTH.drl` por separado (el ZIP pasa de 12 a 14 archivos) |
| A7 | Media | Con S1 abierto, la capacidad entre el hilo de S1 y L dejaba pasar una fuga por los LED de U3, que no tenían nada en paralelo. Con más de ~5 m de hilo junto a L, y un CTR alto, se leía "cerrado" (lo encontró la simulación en ngspice) | ✅ Corregido (rev. 5): R15 = 4,7 kΩ en paralelo con los LED, que lleva el límite a 30–60 m, y regla de instalación (≤ 20 m, interruptor sin piloto, mismo circuito). Falta confirmarlo en el banco: 2,2 nF entre L y S1 con S1 abierto, `SW_IN` debe quedarse alto |
| A3 | Baja | El plano GND queda a 0,25 mm de H1 y H2. La cabeza del tornillo apoya sobre la máscara encima de GND (MBTS), sin riesgo eléctrico | Se acepta. Opcional: anillo libre de cobre de Ø 6 mm |
| A4 | Baja | VBUS tiene tramos estrangulados a 0,187 mm por el autorruteador (~0,7 A de capacidad frente a < 0,5 A de uso) | Se acepta. Opcional: VBUS en la clase PWR_LV |
| A5 | Baja | Las referencias de C7, TP3 y TP6 pasaron a la capa Fab por falta de espacio en la serigrafía | Se acepta (están en el plano de montaje) |
| A8 | Baja | Las referencias se quedan en 0,8 mm con trazo de 0,12 mm, por debajo del trazo de 0,15 mm que recomienda JLCPCB. Con 0,15 mm, 13 referencias más no caben y pasarían a la capa Fab. Los textos nuevos de la rev. 6 sí tienen 1 mm de alto y trazo de 0,15 mm | Se acepta. Revisar la legibilidad en la primera tanda |
| A9 | Baja | No hay *teardrops*: la API de Python de KiCad 10 no tiene forma de generarlos | Opcional: abrir la placa en KiCad, Editar → Teardrops → Actualizar, repetir el DRC y volver a exportar los Gerbers |
| A6 | Riesgo | La caja de acero atenúa el WiFi: solo la tapa impresa deja salir la señal y la antena queda a ~11 mm de la pared | Medir el RSSI con la tapa puesta. Alternativas: caja plástica o ESP32-C6-MINI-1U con antena externa |

**Datos ⚠ pendientes de verificar en las hojas de datos de cada pieza:**
- alturas del relé y de la fuente;
- capacidad típica del ESDA6V1-5SC6 (la de 100 pF ya está cubierta en el cálculo del I²C);
- **curva CTR–IF del LTV-814**, que fija cuánto cable tolera de verdad la entrada S1.
