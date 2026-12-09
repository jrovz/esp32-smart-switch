# PLC_ESP32 V2: especificación técnica

> **Estado:** rev. 6 (2026-12-09, placa de producto): 50 × 64,5 mm con esquinas redondeadas, bornera DB302 de 12 AWG, fusible SMD 0443.500DR, USB-C con segunda fuente, máscara negra + ENIG y serigrafía de producto (§7.3, D14). Rev. 5 (2026-12-07): rev. 4 más **R15** en la entrada S1 (§5.6). Rev. 4 (2026-11-30): red de **120 VAC / 60 Hz**; D7–D13 adoptadas (USB-C vertical, agujeros M3 para caja 2×4" y tapa con OLED + botón táctil por J3); esquemático y PCB implementados en `hardware/`, tapa imprimible en `hardware/tapa/`, firmware en `firmware/` (ver `docs/informe/informe_v2.pdf`)
> **Alcance:** módulo de domótica de 1 canal, alimentado de la red de **120 VAC / 60 Hz**, para instalar dentro de la caja de un interruptor de pared.
> **Herramientas:** KiCad 10 (esquemático y PCB), `kicad-cli` (ERC, DRC, render y exportación), ESP-IDF v6.1 (firmware propio; ESPHome solo como referencia histórica).

Los valores marcados con **⚠ verificar** son preliminares: se confirman con el datasheet o con simulación antes de cerrar el esquemático.

---

## 1. Objetivo

Rediseñar la tarjeta `PLC_ESP32.V1` como un dispositivo **pequeño, seguro y fácil de instalar**. Debe poder controlar una carga de iluminación de forma local con el interruptor físico y de forma remota por WiFi y Home Assistant, y seguir funcionando sin red.

## 2. Lecciones de la V1

| # | Problema en V1 | Corrección en V2 |
|---|---|---|
| 1 | Los relés están en GPIO12/13 en la PCB y en GPIO33/32 en el firmware | Tabla única de pines (§6), compartida por el esquemático y el YAML de ESPHome |
| 2 | GPIO12 es pin de arranque (fija la tensión de la flash) y GPIO14 emite PWM al arrancar | Los pines de arranque solo se usan para su función prevista (BOOT) |
| 3 | PC817 + TIP122 por canal: no aísla nada (GND común) y el Darlington pierde ~1 V | MOSFET N de nivel lógico + diodo de rueda libre |
| 4 | Sin fusible, sin protección contra sobretensión y sin separación entre alta y baja tensión | Fusible + varistor + fuente aislada + barrera de 6 mm o más con ranura |
| 5 | El riego solo se evaluaba cuando llegaba una petición HTTP | Lógica local en el dispositivo (ESPHome), independiente de la red |
| 6 | El RTC se ajustaba a la hora de compilación en cada arranque, y el DHT11 y el RTC no coincidían con la PCB | Sin RTC: hora por SNTP. Sensores opcionales por I²C |
| 7 | Credenciales WiFi en el código y en el historial de git | `secrets.yaml` fuera de git y aprovisionamiento por punto de acceso o Improv |
| 8 | Placa de 90 × 60 mm, toda THT, con la DevKit montada sobre pines | Módulo soldado, componentes SMD y objetivo de ~45 × 40 mm |

## 3. Requisitos

### 3.1 Funcionales
- **RF-1:** encender y apagar 1 carga AC mediante un relé.
- **RF-2:** leer el interruptor de pared existente (palanca o pulsador) en el borne S1 y alternar la carga, **incluso sin WiFi**.
- **RF-3:** control remoto desde la [estación central](https://github.com/jrovz/esp32-estacion-central) por MQTT (protocolo `plc/v1`; el interruptor abre la conexión), más una página web local en cada interruptor como respaldo. *(2026-12-01: sustituye a la API de ESPHome y Home Assistant.)*
- **RF-4:** actualización OTA del firmware.
- **RF-5:** LED de estado y botón BOOT/reset accesibles en el banco de pruebas.
- **RF-6:** recuperar el último estado del relé tras un corte de luz (configurable).
- **RF-7:** interfaz de tapa por el conector J3 (JST-SH de 6 vías, solo baja tensión): OLED I²C de 0,96", botón táctil TTP223 y LED de estado en la tapa. El bus I²C admite además un sensor (SHT40/AHT20). Requiere la tapa aislante de D13.
- **RF-8:** el botón de la tapa alterna la carga **en el propio dispositivo** (igual que S1, sin red); la pantalla muestra el estado, la hora y la señal WiFi y se apaga sola tras 30 s.

### 3.2 Eléctricos
| Parámetro | Valor objetivo |
|---|---|
| Tensión de entrada | **120 VAC ±10 % (108–132 VAC), 60 Hz**. Los componentes de potencia (fuente, relé, borneras) se eligen aptos para 250 VAC como margen, pero los valores de protección y de la entrada S1 se optimizan para 120 V (ver §5.1 y §5.6) |
| Carga máxima | 5 A resistiva a 120 VAC (600 W); para LED y cargas capacitivas se reduce (corriente de arranque, ⚠ verificar curva del relé) |
| Consumo en reposo | < 0,5 W con el relé apagado y WiFi conectado (⚠ medir) |
| Aislamiento entre red y baja tensión | Lo da la fuente encapsulada. En la PCB, distancia de aislamiento (creepage) de 6 mm o más |
| Temperatura de operación | 0–50 °C dentro de la caja de pared |

### 3.3 Mecánicos
- Placa de 2 capas, FR4 de 1,6 mm, cobre de 1 oz (2 oz si las pistas de potencia lo requieren).
- Caja de interruptor **rectangular 2×4"** (interior ≈ 53 × 95 mm): ancho de placa ≤ 50 mm, se crece a lo largo. Tamaño implementado **50 × 64,5 mm** (rev. 6; 71,5 mm hasta la rev. 5), con la antena del ESP32 sobresaliendo 5,2 mm por un borde corto. Objetivo inicial ≤ 45 × 40 mm (ver D10).
- **4 agujeros M3 (Ø3,2 mm, NPTH)** en las esquinas, a 3,5 mm de los bordes, para fijar el módulo en la caja.
- Bornera de tornillo de 5,08 mm de paso, apta para 300 V o más, centrada en el borde inferior con las entradas de cable hacia fuera: 1=`N`, 2=`L_OUT`, 3=`L`, 4=`S1` (orden fijado por el layout).

## 4. Arquitectura

```mermaid
flowchart LR
  subgraph HV["Zona de alta tensión (red)"]
    L[L] --> F[Fusible T500mA] --> MOV[Varistor 150VAC] --> PSU[AC-DC aislada 5V]
    L --> K1[Contacto del relé] --> LOUT[L_OUT]
    S1[S1 desde el interruptor] --> RS[3x 39k 1206] --> OPTO_IN[LED del optoacoplador LTV-814S + R15 4k7 en paralelo]
    N[N] --- PSU
    N --- OPTO_IN
  end
  subgraph LV["Zona de baja tensión (SELV)"]
    PSU -->|5V| LDO[LDO 3V3 AP7361C-33E]
    PSU -->|5V| COIL[Bobina del relé]
    LDO --> MCU[ESP32-C6-MINI-1]
    MCU -->|GPIO| Q1[AO3400A] --> COIL
    OPTO_OUT[Fototransistor LTV-814S] -->|SW_IN| MCU
    MCU --> LED[LED de estado]
    BTN[BOOT] --> MCU
    USB[Pads USB / UART] --- MCU
  end
  OPTO_IN -. aislamiento .- OPTO_OUT
  K1 -. aislamiento bobina/contacto .- COIL
```

La barrera de aislamiento solo se cruza en tres componentes, cada uno con aislamiento certificado: **la fuente AC-DC, el optoacoplador y el relé**. Ninguna pista ni plano de cobre cruza la barrera.

## 5. Diseño por bloques

### 5.1 Entrada y protección
| Ref | Componente | Función | Notas |
|---|---|---|---|
| F1 | Fusible lento T500mA / 250 VAC. Rev. 6: **SMD Littelfuse 0443.500DR** (NANO2 443, 10,1 × 3,1 mm, 50 A de corte a 250 VAC, UL E10480) | Protege la rama de la fuente | **El fusible no protege la carga**: la línea de la carga la protege el disyuntor de la instalación |
| RV1 | Varistor de **150 VAC**, 7 mm (07D241K / S07K150) | Supresión de transitorios L–N | Va después de F1, para que un varistor en corto abra el fusible. Para 120 V, un varistor de 150 VAC limita los picos mucho mejor que uno de 275 VAC. **No es apto para 230 V**: si alguna vez se usa en red de 230 V, hay que cambiarlo por uno de 275 VAC (07D431K) |
| — | Ranura y distancia L–N de 3 mm o más en la PCB | Aislamiento funcional | |

### 5.2 Fuente
- **Opción A (preferida): Hi-Link HLK-PM01**, 5 V / 0,6 A / 3 W, encapsulada y aislada. Hay huella en la librería de KiCad (`Converter_ACDC_Hi-Link_HLK-PMxx`). Mide unos 34 × 20 × 15 mm (⚠ verificar).
- **Opción B: HLK-2M05**, 5 V / 2 W, si el balance de potencia lo permite y sus dimensiones ahorran espacio (⚠ comparar).
- **Opción C: Mean Well IRM-02-5 SMD**, más cara pero con certificación de mejor reputación.

**Balance de potencia en 5 V (preliminar):**

| Consumidor | Corriente |
|---|---|
| ESP32-C6, pico de transmisión WiFi (en 3V3, pasa por el LDO) | ~350 mA pico (⚠ datasheet) |
| Bobina del relé Omron G5NB de 5 V | ~40 mA (⚠ datasheet) |
| LED y optoacoplador | < 5 mA |
| Tapa (rev. 4): OLED SSD1306 ~20 mA (todo encendido), TTP223 ~3 µA–2 mA, LED ~3 mA | ~25 mA |
| **Total pico** | **~425 mA**: cabe en el HLK-PM01 (600 mA) y en el AP7361C (1 A) |

El HLK-2M05 (2 W, ~400 mA) quedaría al límite, así que se prefiere la opción A salvo que el espacio obligue a otra cosa.

### 5.3 Regulación a 3V3
- **U2: AP7361C-33E** (SOT-223, 1 A, caída de ~0,36 V, bajo consumo propio; pin 1 VI, pin 2/pestaña GND, pin 3 VO). **D7:** sustituye al AP2112K (SOT-23-5), que superaría 125 °C de unión con WiFi transmitiendo de forma sostenida; la pestaña va al plano de GND (T<sub>J</sub> ≈ 98 °C en el peor caso, ⚠ verificar θ<sub>JA</sub>).
- Condensadores: 10 µF a la entrada, 10 µF + 100 nF a la salida, y **2 × 22 µF (1206, C3 y C8) + 100 nF junto al pin 3V3 del módulo** (D8: compensa la pérdida de capacidad por polarización DC) para los picos de RF.

### 5.4 Microcontrolador
- **U1: ESP32-C6-MINI-1**, con antena en PCB, WiFi 6, BLE 5 y 802.15.4 (Thread/Zigbee, compatible con Matter). Símbolo y huella están en la librería de KiCad. El C3-MINI-1 no está, y por eso se descartó.
- **Zona libre bajo la antena:** sin cobre en ninguna capa y con la antena sobresaliendo del borde o en una esquina, según la guía de diseño de Espressif. Debe quedar **lejos del relé y de la zona de alta tensión**.
- USB nativo (USB-Serial-JTAG) por GPIO12/13: no hace falta un chip USB-UART.
- Reset: RC en EN (10 kΩ + 1 µF).

### 5.5 Salida de relé
| Ref | Componente | Notas |
|---|---|---|
| K1 | **Omron G5NB-1A-E 5 VDC**, SPST-NO, 5 A / 250 VAC (⚠ verificar corriente de arranque) | Huella `Relay_SPST_Omron_G5NB` en la librería |
| Q1 | AO3400A (SOT-23), MOSFET N de nivel lógico | V<sub>GS(th)</sub> ≤ 1,45 V, conduce bien con 3,3 V |
| R<sub>G</sub> | 100 Ω en la compuerta | Limita la corriente de conmutación y la EMI |
| R<sub>PD</sub> | 100 kΩ de compuerta a GND | Mantiene el relé apagado durante el arranque |
| D1 | 1N4148W (SOD-123) o SS14, en antiparalelo con la bobina | Diodo de rueda libre |

Alternativa futura para cargas solo resistivas: TRIAC + MOC3021 (sin ruido de clic, pero con disipación y peor con LED).

### 5.6 Entrada del interruptor de pared (S1)
- El interruptor de pared conecta `L` a `S1`. Las resistencias van de S1 al optoacoplador y de ahí a `N`.
- **U3: LTV-814S**, versión SMD estándar de 0,3" (opción S: 10,16 mm de punta a punta; Lite-On no fabrica una versión SMD ancha). La huella `SMDIP-4_W9.53mm_Clearance8mm` deja 8 mm entre los pads de los dos lados. Va montada en la cara inferior sobre la ranura de la barrera (entrada AC, dos LED en antiparalelo). **Código de pedido: Lite-On `LTV-814S-TA1-A`** (LCSC C108051) (rango A: CTR 50–150 % a ±1 mA, frente al 20–300 % sin rango; hoja de datos rev. K).
- **R1–R3: 3 × 39 kΩ en serie (117 kΩ en total), 1206**, calculadas para 120 V:
  - A 120 V: I ≈ 1,03 mA<sub>rms</sub>, unos 41 mW por resistencia (16 % de 0,25 W).
  - A 108 V (−10 %): I ≈ 0,92 mA<sub>rms</sub>, que es el peor caso para la detección.
  - A 132 V (+10 %): unos 50 mW por resistencia.
  - Si por error se conectara a 240 V: I ≈ 2,05 mA y unos 164 mW por resistencia. Sigue dentro de la potencia nominal, así que no se queman.
  - Se ponen tres en serie para repartir tensión y picos: cada 1206 soporta unos 200 V.
  - Con 3 × 75 kΩ (el valor de la rev. 0, pensado para 230 V), a 120 V solo circularían 0,53 mA, poco margen frente al CTR mínimo del optoacoplador.
- Lado de baja tensión: pull-up de 47 kΩ a 3V3 y 1 µF a GND, para filtrar el rizado de **120 Hz** (red de 60 Hz rectificada por los LED en antiparalelo). El firmware aplica además un filtro de rebote de 50 ms.
- **R15: 4,7 kΩ 0603 en paralelo con los LED de U3** (pines 1 y 2; rev. 5).
  - Desvía la corriente de fuga capacitiva del cableado de S1 cuando el interruptor está abierto. Sin ella, con más de unos 5 m de hilo junto a L podía leerse "cerrado".
  - Disipa menos de 0,3 mW (solo ve la tensión de los LED, ~1 V).
  - El valor sale de la simulación: más pequeña tolera más cable, pero por debajo de ~3 kΩ rompe la detección.
- **Regla de instalación** (README, *Instalación eléctrica*):
  - módulo en la misma caja que el interruptor, o hilo de S1 de 20 m como máximo;
  - interruptor simple de un polo, sin piloto luminoso ni electrónica;
  - alimentado desde el mismo breaker que el módulo.
- **✅ Simulado con ngspice (2026-12-07, rev. 5)**, de 100 a 140 V y con el CTR del LTV-814 entre 20 % y 300 % ([`tools/spice/`](../tools/spice/), [resultados](../tools/spice/resultados/resultados.md)):
  - Con S1 cerrado, `SW_IN` ≤ 0,37 V en el peor caso (criterio: < 0,8 V).
  - A 140 V, 55 mW por resistencia (22 % de 0,25 W).
  - La señal, pasada por el antirrebote real del firmware, alterna una sola vez por maniobra.
  - Con S1 abierto y hasta 20 m de hilo (2 nF), siempre se lee "abierto", incluso con la cota más pesimista del CTR; el límite está entre 30 y 60 m.

### 5.7 Interfaz de programación y depuración
- **J2: USB-C vertical de 16 contactos con huella GCT USB4120-03-C** (USB 2.0, SMT, 6,5 mm de alto). Rev. 6: se compra el YUWENFA PTCFW-H12E-017 (LCSC C54829825); segundas fuentes SHOU HAN TYPE-C 16PLT-H6.5 (C3151748) y XUNPU TYPEC-303-ACP16 (C720628), con la misma huella para programar y depurar por el USB-Serial-JTAG nativo del ESP32-C6, sin botones (el USB-JTAG puede reiniciar en modo descarga). Símbolo, huella y 3D obtenidos de LCSC/EasyEDA y **huella corregida contra el plano de GCT** (filas de pads a ±0,865 mm, pegs NPTH Ø0,52 mm, courtyard que incluye el blindaje).
- **R11, R12: 5,1 kΩ** de CC1/CC2 a GND (dispositivo USB-C: un cargador o PC entrega VBUS).
- **U4: USBLC6-2SC6** (ESD en D+/D− y VBUS) junto al conector.
- **D2: MBR0530** (Schottky 0,5 A) de VBUS a +5V: con la red conectada, +5V de PS1 no retroalimenta al PC; sin red, el USB alimenta el riel de 5 V (~4,65 V tras el diodo: el LDO y la bobina del relé siguen dentro de rango).
- Pads de prueba en la cara inferior: +5V, GND, +3V3, TXD0, RXD0, EN, BOOT.
- La zona LV es MBTS aislada por PS1, pero **durante el prototipo se programa con la red desconectada** hasta validar el aislamiento.

## 6. Asignación de pines (ESP32-C6-MINI-1)

| GPIO | Señal | Dirección | Notas |
|---|---|---|---|
| GPIO2 | `RELAY_DRV` | Salida | Pin sin función de arranque. Pull-down externo de 100 kΩ |
| GPIO3 | `SW_IN` | Entrada | Pull-up externo de 47 kΩ + 1 µF. Activa en bajo |
| GPIO22 | `LED_STATUS` | Salida | LED + 1 kΩ |
| GPIO9 | `BOOT` | Entrada | Pin de arranque: en bajo durante el reset entra en modo descarga. Botón a GND |
| EN | `RESET` | — | RC de 10 kΩ / 1 µF y pad o botón |
| GPIO12 / GPIO13 | `USB_D−` / `USB_D+` | — | USB-Serial-JTAG, al USB-C J2 a través de U4 |
| GPIO16 / GPIO17 | `U0TXD` / `U0RXD` | — | Pads UART para logs de respaldo |
| GPIO6 / GPIO7 | `I2C_SDA` / `I2C_SCL` | E/S | J3.3 / J3.4: OLED de la tapa (0x3C). Pull-ups de 4,7 kΩ (R13, R14) |
| GPIO14 | `TAPA_BTN` | Entrada | J3.5: salida del TTP223 (activa en alto) o pulsador a GND con pull-up interno |
| GPIO18 | `TAPA_LED` | Salida | J3.6: LED de la tapa (resistencia en la tapa) |
| GPIO4, 5, 8, 15 | — | — | **No usar**: pines de arranque o JTAG del C6 |

⚠ La tabla se valida contra el datasheet del ESP32-C6-MINI-1 (pines de arranque y GPIO disponibles en el módulo) antes de cerrar el esquemático. Es la **única fuente de verdad**: el YAML de ESPHome debe usar exactamente estos pines.

## 7. Reglas de diseño de PCB

### 7.1 Aislamiento
| Entre | Distancia mínima en superficie (creepage) | Distancia mínima en aire (clearance) | Base |
|---|---|---|---|
| Red (L, N, L_OUT, S1) y baja tensión | **6,0 mm** + ranura de 1 mm o más | 4,0 mm | Con 120 V la norma exige menos: para aislamiento reforzado a ≤150 V y grado de contaminación 2 ronda los 3–4 mm (IEC 62368-1 / 60664-1, ⚠ verificar tabla). **Se mantienen 6 mm como margen** frente a humedad, polvo y picos de la red. Si el espacio obliga, el mínimo absoluto aceptado es 4 mm con ranura |
| Entre redes HV | 2,0 mm | 2,0 mm | Aislamiento funcional. El límite lo fija la bornera (2,48 mm entre pads a paso 5,08 mm, especificada para 300 V); IEC 60664-1 pide ≈ 1,6 mm a 150 V |
| Contacto del relé y su bobina | Según el datasheet del relé | — | No se puede mejorar en la PCB: se elige un relé con aislamiento reforzado |

Se implementan como **netclasses y reglas propias de DRC (`.kicad_dru`)**:
- Netclass `HV` (L, N, L_OUT, S1, nodos de la fuente del lado de red) y netclass `LV` (el resto).
- Regla de distancia entre `HV` y `LV` ≥ 6,0 mm; el DRC de `kicad-cli` la comprueba en cada iteración.
- Ningún plano de GND ni de otra red bajo la zona HV ni bajo la antena.

### 7.2 Pistas de potencia
- Corriente de diseño de 5 A en el recorrido L → relé → L_OUT. Con IPC-2221 y cobre de 1 oz externo con 10 °C de aumento, salen unos 2,5 mm. **Se usarán 3 mm o más**, con pistas paralelas en ambas caras unidas por vías, o con cobre de 2 oz (⚠ calcular).
- Recorridos cortos y directos desde la bornera al relé.

### 7.3 Ubicación (implementada en rev. 3)
1. **Barrera horizontal:** zona LV arriba (y ≤ 33 mm) y zona HV abajo (y ≥ 39 mm), 6 mm entre ambas, con dos ranuras de 1 mm bajo K1 y bajo U3.
2. Bornera en el borde inferior, a la derecha de PS1, con el cuerpo enrasado con el borde y los rótulos N · LOAD · L · S1 encima. Varistor a su izquierda, bajo las entradas AC de PS1; rev. 6: fusible SMD en la cara inferior, bajo PS1.
3. PS1 vertical a la izquierda (salidas DC arriba, entradas AC abajo) y K1 vertical a su derecha (bobina arriba, contactos abajo); U3 y la cadena R1–R3 en la cara inferior (rev. 6: R1–R3 junto al borde derecho).
6. Rev. 6: bloque de advertencia y características en la zona HV libre de la cara superior; bloque de identificación (modelo, revisión, n.º de serie y QR) y aviso bilingüe en la cara inferior.
4. ESP32-C6 centrado en el borde superior, con la antena sobresaliendo: las cuatro esquinas quedan libres para los agujeros M3 y el metal de los tornillos queda a ~12 mm de la antena.
5. USB-C, ESD, driver del relé y pull-ups de arranque a la derecha del módulo; LDO, condensadores de 5 V y pads de prueba en la cara inferior, bajo la mitad DC de PS1.

**Alternativa de miniaturización:** dos placas apiladas, una de potencia (borneras, fuente, relé) y otra de lógica (ESP32), unidas por un conector de pines, al estilo de los módulos comerciales. Se evalúa si la placa única no cabe en 45 × 40 mm.

## 8. Lista de materiales preliminar

Los números de pieza de LCSC/JLCPCB de cada componente están en [`hardware/fab/bom.csv`](../hardware/fab/bom.csv).

| Ref | Cant. | Componente | Encapsulado |
|---|---|---|---|
| U1 | 1 | ESP32-C6-MINI-1 (4 MB) | Módulo SMD |
| U2 | 1 | AP7361C-33E | SOT-223 |
| U3 | 1 | LTV-814S-TA1-A (SMD estándar, rango A) | SMDIP-4 W9,53 mm (8 mm entre pads) |
| PS1 | 1 | HLK-PM01 | THT |
| K1 | 1 | Omron G5NB-1A-E 5VDC | THT |
| Q1 | 1 | AO3400A | SOT-23 |
| D1 | 1 | 1N4148W | SOD-123 |
| F1 | 1 | Fusible T500mA / 250 VAC, Littelfuse 0443.500DR (LCSC C315874) | SMD 10,1 × 3,1 mm |
| RV1 | 1 | Varistor 07D241K (150 VAC) | THT de 7 mm |
| J1 | 1 | Bornera de tornillo M3, 4 vías, 5,0 mm de paso, DORABO DB302-5.0-4P (LCSC C5143708; cURus 300 V / 20 A, 12–20 AWG) (1=N 2=L_OUT 3=L 4=S1) | THT |
| J2 | 1 | USB-C vertical de 16 contactos, YUWENFA PTCFW-H12E-017 (LCSC C54829825), huella GCT USB4120-03-C | SMT + 4 THT de blindaje |
| U4 | 1 | USBLC6-2SC6 | SOT-23-6 |
| D2 | 1 | MBR0530 | SOD-123 |
| R11, R12 | 2 | 5,1 kΩ | 0603 |
| J3 | 1 | JST-SH 6 vías vertical BM06B-SRSS-TB (1=3V3 2=GND 3=SDA 4=SCL 5=BTN 6=LED) | SMD, paso 1 mm |
| U5 | 1 | ESDA6V1-5SC6 (TVS de 5 líneas para J3) | SOT-23-6 |
| R13, R14 | 2 | 4,7 kΩ (pull-up I²C) | 0603 |
| R15 | 1 | 4,7 kΩ, en paralelo con los LED de U3 (rev. 5, desvía la fuga capacitiva de S1) | 0603 |
| C9 | 1 | 100 nF (3V3 de J3) | 0603 |
| H1–H4 | 4 | Agujero de montaje M3 (no se monta) | NPTH Ø3,2 mm |
| R1–R3 | 3 | 39 kΩ 1 % | 1206 |
| R4 | 1 | 47 kΩ | 0603 |
| R5 | 1 | 100 kΩ | 0603 |
| R6 | 1 | 100 Ω | 0603 |
| R7, R9, R10 | 3 | 10 kΩ (reset RC y pull-ups de arranque de GPIO8/GPIO9) | 0603 |
| R8 | 1 | 1 kΩ | 0603 |
| C1–C8 | 8 | 10 µF, 22 µF (C3/C8 en 1206 junto al módulo; C6 en 0805 en el riel de 5 V), 1 µF, 100 nF | 0603 / 0805 / 1206 |
| LED1 | 1 | LED de estado verde-amarillo, V<sub>F</sub> ≈ 2 V (un verde puro de ~3 V no encendería bien a 3,3 V con R8) | 0603 |
| SW1 | 1 | Pulsador BOOT | SMD |
| TP1–TP3, TP6–TP9 | 7 | Pad de prueba: rieles, UART, EN y BOOT (no se compra) | Ø1,5 mm |

**Tapa (fuera de la PCB):** frente y retenedor impresos en PETG/ASA (`hardware/tapa/*.stl`), OLED 0,96" SSD1306 I²C de 4 pines (27,3 × 27,8 mm), módulo TTP223, LED de 3 mm + 1 kΩ, cable JST-SH de 6 hilos (~10 cm) con funda de 300 V, 2 tornillos 6-32 de cabeza plana.

Al cerrar el esquemático se añaden los códigos de LCSC o del proveedor elegido, si se encarga la placa ensamblada.

## 9. Firmware

**Desde 2026-12-01 el firmware es propio, en ESP-IDF v6.1** (`firmware/main/`). La red sigue la
[arquitectura](https://github.com/jrovz/esp32-estacion-central/blob/main/docs/arquitectura.md) y el
[protocolo](https://github.com/jrovz/esp32-estacion-central/blob/main/docs/protocolo.md) definidos en el repo de la central:

- **Particiones propias:** dos ranuras OTA de 1984 KB, sin factory. Con WiFi, MQTT y mDNS, la imagen 0.2.0 ocupa 1,36 MB y no cabía en las ranuras de 1 MB.
- **WiFi:** credenciales en NVS. Reconexión con espera creciente de 1 a 60 s, **sin reiniciar nunca**.
- **Red de configuración `PLC-xxxxxx`:** se abre al arrancar sin credenciales o con 5 s de pulsación en la tapa, y se cierra sola a los 10 min. Ofrece una página en `http://192.168.4.1/`.
- **MQTT:** busca la central por mDNS (`_mqtt._tcp`, `role=plc-central`) o usa un broker fijo. Publica `status` (con última voluntad), `info`, `state` y `health`, y atiende `set`, `toggle`, `identify`, `reboot` y `unadopt`, respondiendo con un `ack`.
- **Alta:** sin token se conecta como `adopt` y se anuncia. La central aprueba y el instalador confirma tocando la tapa (≤ 60 s). Sin esa confirmación no se acepta ningún token.
- **Concurrencia:** solo la tarea de control mueve el relé. Ni ella ni el muestreo de entradas esperan nunca a la red: las publicaciones pasan por la cola de la tarea `link_tx`.

La configuración ESPHome original, como referencia histórica (`firmware/legacy_esphome/`):

- Plataforma `esp32` con variante `esp32c6` y framework `esp-idf`.
- Componentes:
  - `switch` (gpio): el relé.
  - `binary_sensor` (gpio): S1, con filtros `delayed_on_off: 50ms`. Su automatización alterna el relé **en el propio dispositivo**, así que funciona sin red.
  - `status_led`.
  - Tapa: `i2c` + `display` `ssd1306_i2c` (estado, hora y WiFi; se apaga a los 30 s), `binary_sensor` del botón (toque corto alterna el relé, toque largo enciende la pantalla) y `output` del LED de la tapa.
  - `api` (cifrada), `ota` (con contraseña), `web_server`, `captive_portal` / `improv_serial`, `sntp`.
- `restore_mode` configurable: restaurar el último estado o arrancar apagado.
- Secretos en `secrets.yaml`, excluido de git.
- Matter u OpenThread quedan como fase posterior (ESP-IDF o esp-matter); no entran en el alcance de la V2.0.

## 10. Plan de verificación

| Etapa | Prueba | Criterio de aceptación |
|---|---|---|
| Diseño | ERC y DRC con `kicad-cli`, incluidas las reglas HV/LV | 0 violaciones |
| Diseño | ✅ Simulación ngspice de la entrada S1 a 100 V y 140 V, 60 Hz (`tools/spice/s1_sim.py`) | SW_IN < 0,8 V con el interruptor cerrado a 100 V; P<sub>R</sub> < 50 % de su potencia nominal a 140 V; con S1 abierto y 20 m de hilo, se lee "abierto". **Resultado (rev. 5): 0,37 V, 22 % y se cumple** |
| Diseño | Revisión del render 3D y de las distancias | Antena libre y ranura presente |
| Banco (sin red) | Alimentar con 5 V de laboratorio: arranque, programación por USB, relé y LED | Todo funciona; consumo dentro del presupuesto |
| Banco (con red) | **Transformador de aislamiento + lámpara en serie**: encendido, conmutación y entrada S1. Si hay un variac, también a 108 V y 132 V | Sin calentamiento anormal; S1 detecta bien en todo el rango de 108 a 132 V |
| Térmica | 1 h a 5 A dentro de la caja cerrada | Ningún componente supera su temperatura nominal (⚠ definir límites) |
| Robustez | 1000 ciclos de conmutación y cortes de energía repetidos | Sin bloqueos; el estado se restaura según la configuración |

## 11. Riesgos y limitaciones

- **Seguridad eléctrica:** el dispositivo no está certificado. Es **para uso personal y aprendizaje**, no para venta. Todo trabajo con red se hace sin tensión o con transformador de aislamiento.
- **Neutro obligatorio:** muchas cajas de interruptor antiguas no tienen neutro. Una versión sin neutro está fuera del alcance.
- **Entrada S1 e instalación:** no funciona con interruptores con piloto luminoso o electrónicos (su fuga se lee como "cerrado"). Con el interruptor en otra caja, el hilo de S1 debe medir 20 m como máximo (§5.6).
- **Cargas LED:** su corriente de arranque puede soldar los contactos del relé. Se puede mitigar con un relé de mayor capacidad de arranque o con conmutación en el cruce por cero (fase futura).
- **Espacio:** la fuente y el relé dominan el volumen. Si no cabe en 45 × 40 mm, se pasa a dos placas apiladas (§7.3).
- **Caja:** debe ser de material ignífugo (UL94 V-0). El PLA o PETG impresos en 3D no cumplen esa norma.

## 12. Estructura del repositorio

```
esp32-smart-switch/
├── hardware/                 ← proyecto KiCad 10 (.kicad_pro/.kicad_sch/.kicad_pcb/.kicad_dru)
│   ├── lib/, 3d/             ← símbolo/huella/modelo del USB-C y modelo del ESP32-C6
│   ├── scripts/              ← gen_schematic.py y build_pcb.py (generan el diseño)
│   ├── fab/                  ← Gerbers, taladros, BOM y posiciones
│   └── tapa/                 ← tapa imprimible (gen_tapa.py y STL)
├── firmware/                 ← firmware propio ESP-IDF v6.1 (legacy_esphome/ como referencia)
└── docs/                     ← este documento, informe LaTeX, auditoría y animación
```

La versión 1 (placa de 2 relés con ESP32 DevKit) queda en el repositorio original
[scholarESP32](https://github.com/jrovz/scholarESP32).

## 13. Hoja de ruta

1. ✅ Esta especificación y sus decisiones (§14).
2. ✅ Esquemático en KiCad 10 + ERC (0 violaciones).
3. Simulación de la entrada S1.
4. ✅ Ubicación, netclasses, reglas HV/LV y DRC.
5. ✅ Ruteo (HV y masa del USB-C a mano por script, LV con Freerouting), render 3D y revisión de aislamiento: PCB de 50 × 71,5 mm con USB-C y agujeros M3 (rev. 6: 50 × 64,5 mm).
6. ✅ Firmware ESPHome inicial (ahora en `firmware/legacy_esphome/`). **2026-12-01: se sustituye por firmware propio en ESP-IDF v6.1** (`firmware/main/`), pendiente de probar en una placa de desarrollo C6.
6c. ✅ Firmware 0.2.0: WiFi, red de configuración, MQTT y alta con confirmación física (compila; tests en el PC). Pendiente de probar en placa con `tools/sim_central.py`.
6b. ✅ Rev. 4: interfaz de tapa (J3 + ESD) y tapa imprimible con OLED y botón táctil (D13).
6e. ✅ Rev. 6 (2026-12-09): placa de producto. Se volvió a colocar y rutear entera; ERC, DRC y paridad a 0; aislamiento medido 7,2 mm ([auditoría](auditoria_pcb.md)).
6d. ✅ Rev. 5 (2026-12-07): R15 de 4,7 kΩ en paralelo con los LED de U3, elegida por simulación (§5.6), y regla de instalación del hilo S1. ERC con 0 violaciones; DRC sin errores nuevos (los 6 avisos documentados de la rev. 4) y sin conexiones pendientes.
7. Fabricación del prototipo y pruebas de banco (§10).
8. Revisión V2.1: medición de consumo (BL0942 con aislamiento), Matter.

## 14. Decisiones abiertas

| # | Decisión | Propuesta actual |
|---|---|---|
| D1 | Microcontrolador | ESP32-C6-MINI-1 |
| D2 | Fuente | HLK-PM01 (opción A) |
| D3 | Número de canales | 1 |
| D4 | Una placa o dos apiladas | Una; se pasa a dos si no cabe |
| D5 | Ensamblado | Manual, o PCBA en JLCPCB si se eligen piezas de LCSC |
| D6 | Tensión de red | ✅ **Decidido: 120 VAC / 60 Hz** (2026-11-30). Cambia el varistor a 150 VAC y las resistencias de S1 a 3 × 39 kΩ. Se mantienen los 6 mm de aislamiento como margen |
| D7 | Regulador de 3,3 V | ✅ AP7361C-33E en SOT-223, pestaña a GND |
| D8 | Desacople del módulo | ✅ 2 × 22 µF en 1206 (C3, C8) |
| D9 | Orden de la bornera | ✅ 1=N, 2=L_OUT, 3=L, 4=S1 (fijado por el layout de rev. 3) |
| D10 | Tamaño | ✅ 50 × 64,5 mm en una placa para caja 2×4" (rev. 6; 50 × 71,5 mm hasta la rev. 5); 45 × 40 mm requiere dos placas apiladas (V2.1) |
| D11 | Programación | ✅ USB-C vertical (huella GCT USB4120-03-C; rev. 6: YUWENFA PTCFW-H12E-017) + ESD USBLC6-2SC6 + diodo MBR0530 |
| D12 | Fijación | ✅ 4 agujeros M3 en las esquinas; ≥ 3 mm de cobre HV al borde del agujero (aislamiento básico, tornillos de nailon recomendados en el lado de red) |
| D13 | Tapa e interfaz de usuario | ✅ Tapa impresa de una pieza (105 × 59 mm, o placa de pared de 114,3 × 69,85 mm), atornillada a las orejas de la handy box (6-32, 83,3 mm), con frente Decora, OLED 0,96" tras una ventana y TTP223 tras 1,2 mm de plástico. **Tapa aislante obligatoria** (nada metálico accesible conectado a la MBTS); cable de J3 con funda de 300 V, alejado de J1 y K1. Se descartó el inserto Decora + placa comercial: los tornillos de la placa (96,8 mm) caen casi en el borde del largo interior de la caja (98,4 mm), así que el soporte impreso tendría que apoyarse sobre el borde; una sola pieza es más simple y queda totalmente aislante |
| D14 | Acabado de producto | ✅ Rev. 6: máscara negra, serigrafía blanca, ENIG y esquinas de radio 2,5 mm. Al pedir a JLCPCB: "Remove Mark". Sin logotipos UL/CE/FCC hasta certificar |
