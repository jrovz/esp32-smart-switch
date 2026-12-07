# Simulaciones y herramientas de prueba

Formas de probar el interruptor **sin la placa**. Ninguna sustituye a la prueba en hardware
(issue [#2](https://github.com/jrovz/esp32-smart-switch/issues/2)), pero cada una cubre una parte:

| Simulación | Qué prueba | Qué no cubre | Dónde |
|---|---|---|---|
| **Tests en el PC** | La lógica pura: antirrebote, clics (incluida la pulsación de 5 s), órdenes MQTT, alta, mensajes, espera de reconexión. Con ASan y UBSan | Todo lo que toca hardware o ESP-IDF | `firmware/test/host` |
| **QEMU** | El **firmware real** arrancando en un ESP32-C6 emulado: bootloader, particiones, NVS, relé al arrancar, OLED ausente, tarea de control, entradas, watchdog | WiFi y MQTT (QEMU no emula la radio), OLED, pulsar S1 o el botón | [`qemu/`](qemu/) |
| **ngspice** | La **entrada S1** analógica: red de 100 a 140 V, tolerancias del optoacoplador y de C5, potencia en las resistencias, cable largo; la señal resultante pasa por el antirrebote **real** del firmware | El resto del hardware | [`spice/`](spice/) |
| **Simulador de la central** | El protocolo `plc/v1` contra un interruptor real (o simulado): alta, órdenes, `ack`, errores | El firmware de la central | `sim_central.py` |

---

## 1. Tests en el PC

```bash
cd firmware
idf.py reconfigure            # solo la primera vez: descarga cJSON en managed_components/
make -C test/host
```

---

## 2. QEMU: el firmware real en un ESP32-C6 emulado

### Instalación (una vez)

```bash
tools/qemu/instalar_qemu.sh
```

- Descarga el QEMU de Espressif **`esp-develop-9.2.2-20261109`** (~17 MB) de sus releases oficiales y comprueba su SHA-256.
  Es la primera versión con ESP32-C6. **La que trae ESP-IDF 6.1.1 (20260417) no sirve.**
- Si al sistema le falta `libslirp0`, descarga el paquete de la distribución y lo usa desde la carpeta del proyecto, sin `sudo` ni instalar nada en el sistema.
- Todo queda en `tools/qemu/.cache/`, fuera de git.
- Solo Linux x86_64. Para otros sistemas, el binario está en la
  [página de la release](https://github.com/espressif/qemu/releases/tag/esp-develop-9.2.2-20261109).

### Uso

```bash
tools/qemu/simular.sh --sin-red --segundos 30        # el modo útil hoy: arranca y resume
tools/qemu/simular.sh --sin-red --repetir --segundos 10   # "corte de luz": misma flash, comprueba NVS
tools/qemu/simular.sh --sin-red                       # interactivo: sal con Ctrl-A y luego X
tools/qemu/simular.sh --segundos 15                   # con red: se detiene en la WiFi (ver límites)
```

| Opción | Efecto |
|---|---|
| `--sin-red` | Compila con `CONFIG_APP_SIM_SIN_RED=y`: no arranca WiFi ni MQTT |
| `--segundos N` | Corre N segundos, guarda el registro y lo resume: mensajes de la app, número de arranques y fallos. Sale con código 2 si hubo reinicios o fallos |
| `--repetir` | No recompila ni regenera la flash: arranca la misma imagen otra vez, como tras un corte de luz |

Las compilaciones van a `firmware/build_qemu/` y `firmware/build_qemu_sin_red/`, cada una con su propio `sdkconfig`.
**No tocan la configuración de la placa real** (`firmware/sdkconfig`).

### Cómo funciona

QEMU necesita dos cambios respecto a la placa. Se aplican como capas encima de `firmware/sdkconfig.defaults`:

| Capa | Por qué |
|---|---|
| [`qemu/sdkconfig.qemu`](qemu/sdkconfig.qemu) | La placa saca la consola por el **USB-Serial-JTAG** del C6, que QEMU no emula. Sin esta capa no se ve ningún mensaje y el equipo parece reiniciarse "sin motivo". En la simulación la consola va por la UART0 |
| [`qemu/sdkconfig.qemu_sin_red`](qemu/sdkconfig.qemu_sin_red) | Activa `CONFIG_APP_SIM_SIN_RED`, que salta `wifi_mgr_start()` y `mqtt_link_start()` en `app_main.c` |

`CONFIG_APP_SIM_SIN_RED` va **en negativo a propósito**. Si un `sdkconfig` desfasado no tuviera el símbolo, la red
quedaría activada, nunca desactivada sin querer. Es solo para simular: no se usa en un equipo real.

Los eFuses del emulador están vacíos, así que el chip sale como revisión v0.0 y la MAC es `00:00:00:00:00:00`
(el id del interruptor aparece como `000000000000`).

### Resultado de referencia (2026-12-07, firmware 0.2.0)

```
I (178) settings: id 000000000000, nombre "Interruptor 000000", WiFi sin configurar, alta no
I (178) app: arranque 1: relé apagado
W (238) ui: no hay OLED en 0x3C: se sigue sin pantalla
W (238) app: red desactivada (CONFIG_APP_SIM_SIN_RED): solo para simulación
I (388) inputs: S1 en modo palanca, estado inicial cerrado
Arranques: 1 (1 = sin reinicios)   Fallos: 0
```

- **Bootloader y particiones:** la tabla propia (dos ranuras OTA de 1984 KB) se lee y arranca `ota_0`.
- **Relé:** apagado al arrancar.
- **Sin OLED:** el sondeo I²C falla y el equipo sigue funcionando.
- **Estabilidad:** sin reinicios ni fallos; el watchdog de la tarea de control se mantiene satisfecho.
- **NVS:** con `--repetir`, el contador pasa a `arranque 2`, así que persiste entre arranques.
- **S1 "cerrado":** QEMU lee los GPIO a 0 y S1 es activo en bajo. En el emulador es lo esperado, no un fallo.

### Límites

- **WiFi:** QEMU no emula la radio. Con red, el firmware se detiene en `assert failed: esp_phy_enable` y se reinicia en bucle; el resumen lo indica. MQTT, la red de configuración y el alta solo se prueban en placa, con `sim_central.py`.
- **Sin entradas:** no hay forma de pulsar S1 ni el botón de la tapa.
- **Sin pantalla:** QEMU no emula la OLED SSD1306.
- **Soporte inicial:** el soporte del C6 en QEMU es "inicial" según Espressif. Un fallo que solo aparezca en QEMU no implica un fallo en la placa; contrástalo con el hardware.

---

## 3. ngspice: la entrada S1

Simula el circuito del interruptor de pared tal como está en el esquemático:
- **Lado de red:** `S1` → R1–R3 (3 × 39 kΩ) → LED del LTV-814S → `N`.
- **Lado de baja tensión:** colector → `SW_IN`, con R4 de 47 kΩ a 3,3 V y C5 de 1 µF a GND.

Comprueba los criterios de la especificación (§10) y pasa cada forma de onda por la lógica real del firmware.

```bash
tools/spice/instalar_ngspice.sh        # una vez (sin sudo; o: sudo apt install ngspice)
python3 tools/spice/s1_sim.py          # ~6 s; escribe tools/spice/resultados/
```

| Archivo | Qué es |
|---|---|
| [`spice/s1_entrada.cir`](spice/s1_entrada.cir) | Plantilla del circuito (ngspice). Los parámetros `{..}` los rellena el script |
| [`spice/s1_sim.py`](spice/s1_sim.py) | Barre los casos, mide y escribe el informe y las figuras. Sale con código 1 si falla un criterio de la especificación |
| [`spice/s1_firmware.c`](spice/s1_firmware.c) | Puente al firmware: muestrea `SW_IN` cada 5 ms con un modelo del GPIO y lo pasa por `debounce_update()` y `s1_should_toggle()` de `firmware/main/input_logic.c` |
| [`spice/resultados/resultados.md`](spice/resultados/resultados.md) | Último informe, con tablas, figuras y veredicto |

### Modelo y supuestos

- **Optoacoplador:** no hay modelo SPICE oficial, así que es conductual. ⚠ Confirmar los valores con la hoja de datos de la referencia exacta: la "A" tiene CTR de 50–150 %.
  - Dos LED IR en antiparalelo: VF ≈ 1,05 V a 1 mA y ≈ 1,2 V a 20 mA.
  - Fototransistor como fuente de corriente CTR × |IF| que se satura cerca de 0 V.
  - **CTR del LTV-814: 20 %–300 % a IF = ±1 mA.**
- **CTR a baja corriente:** por debajo de 1 mA el CTR real cae. Se simulan dos extremos:
  - CTR constante, la cota pesimista;
  - CTR proporcional a IF, la cota optimista.
  - Lo real queda entre ambos, según la curva CTR–IF de la hoja de datos.
- **GPIO del ESP32-C6:**
  - lee 0 por debajo de VIL = 0,25 × VDD (0,825 V) y 1 por encima de VIH = 0,75 × VDD (2,475 V);
  - entre ambos se mantiene la última lectura, el caso benigno: el informe avisa aparte de la "zona indefinida".
- **Firmware:** antirrebote de 50 ms y modo palanca, los valores por defecto de Kconfig.
- **C5:** 1 µF nominal. Se prueba con 0,6 µF (tolerancia más caída por tensión continua, el peor caso de rizado) y con 1,2 µF (la subida más lenta).
- **Cable:** se estima en 50–100 pF/m para dos hilos paralelos en el mismo tubo. ⚠ Es una estimación; depende del cable y de la canalización.

### Resultado (2026-12-07, esquemático rev. 4)

- ✅ **Detección:** de 100 a 132 V y en todo el rango de CTR, con S1 cerrado `SW_IN` no pasa de **0,25 V** (criterio: < 0,8 V; VIL = 0,825 V).
- ✅ **Firmware:** alterna **exactamente una vez** al cerrar y otra al abrir en todos los casos; el rizado de 120 Hz no provoca alternancias de más.
  - La luz responde de **55 a 75 ms** después de cerrar el interruptor y de **90 a 130 ms** después de abrirlo.
  - La apertura es más lenta por la subida RC (47 kΩ × 1 µF) hasta VIH más los 50 ms del antirrebote.
- ✅ **Potencia:** a 140 V, **55 mW** por resistencia (22 % de 0,25 W; criterio < 50 %), con 66 V de pico en cada una.
  - Con una conexión errónea a 240 V: 163 mW (65 %). Aguanta.
- ⚠ **Riesgo fuera de la especificación: interruptor lejos del módulo.**
  - Con S1 abierto, la capacidad entre el hilo de S1 y L deja pasar una fuga por los LED, porque no tienen resistencia en paralelo.
  - **En la instalación prevista no aplica:** el interruptor está en la misma caja y el hilo mide centímetros.
  - **Con decenas de metros de cable** se podría leer "cerrado".
  - La mitigación habitual, una resistencia **Rb en paralelo con los LED**, solo ayuda en parte: 4,7 kΩ protege hasta ~2 nF de cable en la cota pesimista. Ver la sección 4 del informe.
  - Si se quiere soportar ese montaje, hay que estudiarlo con la curva CTR–IF real o midiendo.

---

## 4. Simulador de la central (protocolo `plc/v1`)

Habla con el interruptor como lo haría la estación central, a través de un broker MQTT en tu PC.

```bash
sudo apt install mosquitto && pip install "paho-mqtt>=2"
mosquitto -c tools/mosquitto-dev.conf                                  # broker de desarrollo (sin contraseñas)
avahi-publish -s plc-central _mqtt._tcp 1883 role=plc-central          # para que el interruptor lo encuentre
python3 tools/sim_central.py monitor                                   # ver todos los mensajes
python3 tools/sim_central.py adopt <id> --name Sala --room sala        # dar de alta (hay que tocar la tapa)
python3 tools/sim_central.py cmd <id> set on                           # set on|off, toggle, identify N, reboot, unadopt
python3 tools/sim_central.py cmd <id> raw '{"cid":"x1","op":"explotar"}'   # mensajes a mano
```

- **Broker de desarrollo:** `mosquitto-dev.conf` acepta cualquier cliente sin contraseña, así que **no** comprueba los tokens como la central real. Úsalo solo en tu red local y mientras pruebas.
- **Sin placa:** el repo de la central trae el simulador opuesto, [`tools/sim_switch.py`](https://github.com/jrovz/esp32-estacion-central/blob/main/tools/sim_switch.py). Simula N interruptores, y con él se probó de punta a punta el protocolo: alta, órdenes, `invalid_op`, `identify` y `unadopt` entre ambos simuladores.
