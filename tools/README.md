# Simulaciones y herramientas de prueba

Formas de probar el interruptor **sin la placa**. Ninguna sustituye a la prueba en hardware
(issue [#2](https://github.com/jrovz/esp32-smart-switch/issues/2)), pero cada una cubre una parte:

| Simulación | Qué prueba | Qué no cubre | Dónde |
|---|---|---|---|
| **Tests en el PC** | La lógica pura: antirrebote, clics (incluida la pulsación de 5 s), órdenes MQTT, alta, mensajes, espera de reconexión. Con ASan y UBSan | Todo lo que toca hardware o ESP-IDF | `firmware/test/host` |
| **QEMU** | El **firmware real** arrancando en un ESP32-C6 emulado: bootloader, particiones, NVS, relé al arrancar, OLED ausente, tarea de control, entradas, watchdog | WiFi y MQTT (QEMU no emula la radio), OLED, pulsar S1 o el botón | [`qemu/`](qemu/) |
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

## 3. Simulador de la central (protocolo `plc/v1`)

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
