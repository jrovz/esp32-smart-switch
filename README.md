# ESP32 Smart Switch

Módulo domótico de **1 canal para 120 VAC / 60 Hz** que se instala dentro de una caja de interruptor de pared rectangular (*handy box* de 2×4"). Controla una luz de tres formas:

- con el interruptor de pared de siempre;
- con un botón táctil en la tapa;
- de forma remota desde Home Assistant.

Una pantalla OLED en la tapa muestra el estado de la luz. Es la versión 2 (PLC_ESP32 V2) del proyecto [scholarESP32](https://github.com/jrovz/scholarESP32), rediseñada desde cero para que sea más pequeña, más segura y más fácil de instalar.

![PCB y tapa montadas en la caja](docs/animacion/encaje_pcb_caja.png)

🎬 [Animación del montaje (9 s)](docs/animacion/encaje_pcb_caja.mp4): la PCB entra en la caja, se conecta el cable de la tapa, se atornilla la tapa y se enciende la pantalla.

> ⚠️ **Proyecto en fase de prototipo.** El diseño está completo y verificado en software (ERC, DRC y auditoría), pero todavía no se ha fabricado ni probado en banco. Trabaja con la red de 120 V: lee la sección de [seguridad](#seguridad) antes de construirlo.

---

## Funcionalidades

| Función | Descripción |
|---|---|
| **Control de carga** | Relé Omron G5NB de 5 A a 120 VAC (600 W resistivos) |
| **Interruptor de pared** | Lee el interruptor existente (de palanca o pulsador) en el borne S1 a través de un optoacoplador. Funciona **sin WiFi**: la lógica corre en el propio ESP32 |
| **Tapa con pantalla y botón** | OLED de 0,96" con el estado, la hora y la señal WiFi. Botón táctil (TTP223) detrás del plástico: un toque alterna la luz y un toque largo enciende la pantalla. LED de estado. La pantalla se apaga sola a los 30 s |
| **Home Assistant** | API nativa de ESPHome cifrada, actualización OTA y punto de acceso de respaldo |
| **Memoria de estado** | Recupera el último estado del relé tras un corte de luz (configurable) |
| **Programación y depuración** | USB-C vertical (USB-Serial-JTAG nativo del ESP32-C6), con protección ESD |
| **Conectividad** | ESP32-C6: WiFi 6 a 2,4 GHz, Bluetooth LE y 802.15.4 (Thread/Zigbee para una futura versión con Matter) |

## Especificaciones

| Parámetro | Valor |
|---|---|
| Alimentación | 120 VAC ±10 % (108–132 V), 60 Hz. **Necesita neutro** en la caja |
| Carga máxima | 5 A resistiva a 120 VAC. Menos con LED o cargas capacitivas, por la corriente de arranque |
| PCB | 2 capas, **50 × 71,5 mm**, 4 agujeros M3 en las esquinas |
| Aislamiento red ↔ baja tensión | ≥ 6 mm de fuga y ≥ 4 mm de aire, con ranuras en la barrera. **Medido: 7,5 mm** |
| Consumo (estimado) | ≈ 1,1 W con WiFi, relé y pantalla encendidos. Objetivo en reposo: < 0,5 W (⚠ medir) |
| Microcontrolador | ESP32-C6-MINI-1 (4 MB), antena PCB que sobresale del borde |
| Caja | Handy box de 2×4" (interior 98,4 × 50,8 × 46 mm) con tapa impresa en 3D |

## Cómo está hecho

### Arquitectura

```mermaid
flowchart LR
    L[L 120 VAC] --> F[Fusible T500mA] --> MOV[Varistor 150 VAC] --> PSU[HLK-PM01<br/>AC-DC aislada 5 V]
    N[N] --> PSU
    PSU -->|5 V| LDO[AP7361C<br/>3,3 V 1 A] --> MCU[ESP32-C6-MINI-1]
    USB[USB-C] -->|VBUS por diodo MBR0530| LDO
    USB <-->|D+/D− con ESD| MCU
    S1[Interruptor de pared S1] --> R[3 × 39 kΩ] --> OPTO[LTV-814S] -->|SW_IN| MCU
    MCU -->|GPIO2| Q[AO3400A] --> K[Relé G5NB] -->|L_OUT| LOAD[Luz]
    MCU <-->|J3: I²C + botón + LED| TAPA[Tapa: OLED + TTP223 + LED]
```

### Hardware: bloques y decisiones

- **Entrada de red:** el fusible lento de T500mA va antes del varistor de 150 VAC, que recorta los picos. La fuente aislada **HLK-PM01** (5 V, 600 mA) separa la red de la baja tensión. El pico de consumo es de ~413 mA, así que queda un 31 % de margen.
- **Salida de relé:** Omron G5NB-1A-E de 5 V, con su bobina conmutada por un MOSFET AO3400A de nivel lógico y un diodo de rueda libre. La resistencia de compuerta mantiene el relé apagado mientras el ESP32 arranca.
- **Entrada S1:** el interruptor de pared lleva la fase a S1. Tres resistencias de 39 kΩ en 1206 (reparten tensión y potencia) alimentan el optoacoplador **LTV-814S** de entrada AC. Es la versión SMD de terminales anchos, con 8 mm de fuga, y va montada sobre la ranura de la barrera.
- **3,3 V:** LDO **AP7361C-33E** en SOT-223, con la pestaña al plano de GND para disipar. Lleva 2 × 22 µF junto al módulo para absorber los picos de RF (~350 mA).
- **USB-C:** GCT USB4120-03-C vertical, con resistencias de 5,1 kΩ en CC, ESD USBLC6-2SC6 y un diodo MBR0530. El diodo permite programar sin red y evita que la fuente alimente al PC.
- **Interfaz de tapa (J3):** JST-SH de 6 vías (3V3, GND, SDA, SCL, BTN y LED) con supresor ESDA6V1-5SC6 en todas las líneas. El I²C va a **100 kHz**: la capacidad del supresor (hasta 100 pF) da un tiempo de subida de unos 490 ns, por encima de los 300 ns que admite el modo rápido.

### PCB

![Vista 3D de la PCB](docs/informe/figuras/pcb_v2_3d.png)

- **Distribución:** la red queda en la mitad inferior y la baja tensión en la superior, separadas por una **barrera horizontal de 6 mm con ranuras**. Las reglas de aislamiento están en [`plc_esp32_v2.kicad_dru`](hardware/plc_esp32_v2.kicad_dru), con clases de red HV_LOAD, HV_PWR, HV_SIG y PWR_LV.
- **Pistas de potencia:** la ruta de carga mide 3,0 mm de ancho; IPC-2221 pide 2,77 mm para 5 A con 10 °C de subida. Hay planos de GND con cosido en ambas caras.
- **Diseño reproducible por script** (KiCad 10 + API `pcbnew`):
  - [`gen_schematic.py`](hardware/scripts/gen_schematic.py) genera el esquemático a partir de la especificación;
  - [`build_pcb.py`](hardware/scripts/build_pcb.py) coloca los componentes, rutea a mano la red y las masas críticas, exporta la baja tensión a **Freerouting**, reimporta el ruteo, rellena los planos y coloca la serigrafía.
- **Verificación:** ERC con 0 violaciones; DRC con 0 errores y 0 conexiones pendientes. La [auditoría](docs/auditoria_pcb_rev4.md) midió el aislamiento sobre la geometría real del cobre y comprobó el pinout contra las hojas de datos oficiales.
- **Modelos 3D:** todas las piezas tienen modelo. El del ESP32-C6-MINI-1 se modeló aparte porque no está en la librería de KiCad.

### Tapa imprimible

![Tapa](docs/informe/figuras/tapa_v2.png)

Es una sola pieza de 105 × 59 mm que sustituye a la tapa metálica de la handy box. Se atornilla a las orejas de la caja (6-32, 83,3 mm entre centros) y tiene un relieve frontal con formato Decora.

- La OLED se ve por una ventana achaflanada.
- El TTP223 detecta el dedo a través de 1,2 mm de plástico, en la zona marcada con un anillo.
- Un retenedor a presión sujeta los módulos.

El script [`gen_tapa.py`](hardware/tapa/gen_tapa.py) (Blender) genera los STL. Con `-- --pared` saca una variante de 114,3 × 69,85 mm para caja empotrada.

### Firmware

Usa [ESPHome](https://esphome.io) con el framework ESP-IDF; la configuración está en [`firmware/plc_esp32_v2.yaml`](firmware/plc_esp32_v2.yaml). El interruptor de pared y el botón de la tapa alternan el relé con automatizaciones locales, así que funcionan sin red ni Home Assistant.

## Asignación de pines (ESP32-C6-MINI-1)

| GPIO | Señal | Uso |
|---|---|---|
| GPIO2 | RELAY_DRV | Relé (pull-down de 100 kΩ) |
| GPIO3 | SW_IN | Interruptor de pared, activo en bajo |
| GPIO22 | LED_STATUS | LED de la placa |
| GPIO6 / GPIO7 | I2C_SDA / I2C_SCL | OLED de la tapa (0x3C) |
| GPIO14 | TAPA_BTN | Botón táctil de la tapa |
| GPIO18 | TAPA_LED | LED de la tapa |
| GPIO12 / GPIO13 | USB D− / D+ | USB-C |
| GPIO9 | BOOT | Botón BOOT |

## Estructura del repositorio

```
esp32-smart-switch/
├── hardware/                    proyecto KiCad 10
│   ├── plc_esp32_v2.kicad_*     esquemático, PCB, reglas y proyecto
│   ├── lib/  3d/                USB-C (símbolo, huella, modelo) y modelo del ESP32-C6
│   ├── scripts/                 gen_schematic.py, build_pcb.py
│   ├── fab/                     Gerbers + taladros (zip), BOM y posiciones
│   └── tapa/                    gen_tapa.py y STL de la tapa
├── firmware/                    ESPHome (plc_esp32_v2.yaml, secrets.example.yaml)
└── docs/
    ├── especificacion_tecnica.md    requisitos, cálculos y registro de decisiones (D1–D13)
    ├── informe/informe_v2.pdf       informe técnico completo (LaTeX, 28 páginas)
    ├── auditoria_pcb_rev4.md        auditoría de la PCB
    └── animacion/                   script de Blender, video e imagen del montaje
```

## Cómo usarlo

**Fabricar la PCB:** sube [`hardware/fab/plc_esp32_v2_gerbers.zip`](hardware/fab/plc_esp32_v2_gerbers.zip) a tu fabricante: 2 capas, 1,6 mm, cobre de 1 oz. La lista de materiales está en [`bom.csv`](hardware/fab/bom.csv) y las posiciones para montaje en [`posiciones.csv`](hardware/fab/posiciones.csv). Las huellas son *HandSolder*, pensadas para soldar a mano.

> Compra el regulador como **AP7361C-33E-13**. La variante -33**ER** tiene los pines invertidos.

**Imprimir la tapa:** imprime `hardware/tapa/tapa_frente.stl` (frente hacia la cama) y `tapa_retenedor.stl` en PETG o ASA, con capa de 0,2 mm y 4 perímetros. Necesitas además:
- una OLED SSD1306 de 0,96" I²C;
- un módulo TTP223;
- un LED de 3 mm con su resistencia de 1 kΩ;
- un cable JST-SH de 6 hilos con funda de 300 V.

**Instalar el firmware:**

```bash
cp firmware/secrets.example.yaml firmware/secrets.yaml   # completa WiFi y claves
esphome run firmware/plc_esp32_v2.yaml                   # primera vez por USB-C; luego OTA
```

**Regenerar el diseño** (KiCad 10.0.8 AppImage, Freerouting 2.5.0 y Java 25):

```bash
python3 hardware/scripts/gen_schematic.py                       # esquemático
kicad-cli sch export netlist -o /tmp/v2.net hardware/plc_esp32_v2.kicad_sch
KICAD_PY="<kicad.AppImage> python3.11"   # Python con pcbnew; deja el AppImage montado (--appimage-mount) para las librerías
$KICAD_PY hardware/scripts/build_pcb.py place /tmp/v2.net
$KICAD_PY hardware/scripts/build_pcb.py hv
$KICAD_PY hardware/scripts/build_pcb.py dsn /tmp/plc.dsn        # -> Freerouting -> plc.ses
$KICAD_PY hardware/scripts/build_pcb.py ses /tmp/plc.ses
$KICAD_PY hardware/scripts/build_pcb.py hvfix
$KICAD_PY hardware/scripts/build_pcb.py finish
$KICAD_PY hardware/scripts/build_pcb.py silk
blender -b --python hardware/tapa/gen_tapa.py                   # STL de la tapa
```

## Seguridad

- **Red de 120 VAC:** un error puede causar descargas o incendio. Este diseño **no tiene certificación**: es para uso personal y académico. Las pruebas con red se hacen con transformador de aislamiento y lámpara en serie.
- **Programar siempre con la red desconectada** hasta validar el aislamiento del prototipo.
- **Tapa:** la tapa impresa es la barrera entre el usuario y la baja tensión, así que debe ser aislante. El PETG y el ASA no son UL94 V-0; para un uso definitivo, usa un material ignífugo.
- **Neutro:** el módulo necesita neutro en la caja. Muchas instalaciones antiguas solo llevan la fase al interruptor.
- **WiFi:** la handy box de acero atenúa la señal. Mide la intensidad de señal (RSSI) con la tapa puesta; si no alcanza, usa una caja plástica o el ESP32-C6-MINI-1U con antena externa.

## Estado y próximos pasos

- [x] Especificación, cálculos y registro de decisiones
- [x] Esquemático y PCB (rev. 4) con ERC y DRC limpios, y auditoría
- [x] Tapa imprimible y animación del montaje
- [x] Configuración de ESPHome
- [ ] Compilar y probar el firmware en una placa de desarrollo ESP32-C6
- [ ] Simular la entrada S1 en ngspice
- [ ] Fabricar el prototipo y ejecutar el plan de pruebas (térmica, 5 A, rango de 108 a 132 V)
- [ ] V2.1: medición de energía, conmutación en cruce por cero y Matter

## Documentación

- 📄 [Informe técnico (PDF)](docs/informe/informe_v2.pdf): cálculos de cada bloque, elección de componentes, diseño de la PCB, BOM justificada y plan de verificación.
- 📋 [Especificación técnica](docs/especificacion_tecnica.md)
- 🔍 [Auditoría de la PCB rev. 4](docs/auditoria_pcb_rev4.md)
- 🗺️ [Esquemático (PDF)](docs/informe/figuras/esquematico_v2.pdf)

## Licencia

- **Hardware** (esquemático, PCB, tapa y archivos de fabricación): [CERN-OHL-S-2.0](LICENSE-HARDWARE)
- **Software** (scripts, firmware y animación): [MIT](LICENSE-SOFTWARE)

Autor: Juan Felipe Rodríguez Valencia.
