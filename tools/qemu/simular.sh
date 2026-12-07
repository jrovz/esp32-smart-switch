#!/usr/bin/env bash
# Compila el firmware del interruptor para QEMU y lo arranca en un ESP32-C6 emulado.
#
# Uso:
#   tools/qemu/simular.sh [opciones]
#
# Opciones:
#   --sin-red          Compila con CONFIG_APP_SIM_SIN_RED=y (QEMU no emula la WiFi; sin esto el
#                      firmware se detiene al iniciarla). Es el modo útil hoy.
#   --segundos N       Corre N segundos, guarda el registro y lo resume. Sin esto, la simulación
#                      es interactiva: se sale con Ctrl-A y luego X.
#   --repetir          No recompila ni regenera la flash: arranca de nuevo la misma imagen,
#                      como un corte de luz. Sirve para comprobar lo que guarda NVS.
#
# Requisitos: ESP-IDF 6.1 y haber ejecutado antes tools/qemu/instalar_qemu.sh.
set -euo pipefail

SIN_RED=0
SEGUNDOS=""
REPETIR=0
while [ $# -gt 0 ]; do
    case "$1" in
        --sin-red) SIN_RED=1 ;;
        --segundos) SEGUNDOS="$2"; shift ;;
        --repetir) REPETIR=1 ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        *) echo "Opción desconocida: $1 (usa --help)"; exit 1 ;;
    esac
    shift
done

DIR="$(cd "$(dirname "$0")" && pwd)"
FW="$(cd "$DIR/../../firmware" && pwd)"
CACHE="$DIR/.cache"
QEMU_BIN="$CACHE/qemu/bin/qemu-system-riscv32"
export LD_LIBRARY_PATH="$CACHE/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

if [ ! -x "$QEMU_BIN" ]; then
    echo "QEMU no está instalado: ejecuta primero tools/qemu/instalar_qemu.sh"
    exit 1
fi

if [ "$SIN_RED" = 1 ]; then
    BUILD="$FW/build_qemu_sin_red"
    DEFAULTS="$FW/sdkconfig.defaults;$DIR/sdkconfig.qemu;$DIR/sdkconfig.qemu_sin_red"
else
    BUILD="$FW/build_qemu"
    DEFAULTS="$FW/sdkconfig.defaults;$DIR/sdkconfig.qemu"
fi
FLASH="$BUILD/flash_qemu.bin"
EFUSE="$BUILD/efuse_qemu.bin"
LOG="$BUILD/simulacion.log"

if [ "$REPETIR" = 0 ]; then
    if ! command -v idf.py >/dev/null; then
        ACTIVATE="${IDF_ACTIVATE:-$HOME/.espressif/tools/activate_idf_v6.1.1.sh}"
        # El script de activación de ESP-IDF no tolera variables sin definir (set -u).
        set +u
        # shellcheck disable=SC1090
        source "$ACTIVATE" >/dev/null
        set -u
    fi
    echo "Compilando en $BUILD ..."
    # sdkconfig propio dentro de la carpeta de compilación: no toca el de la placa real.
    idf.py -C "$FW" -B "$BUILD" -DSDKCONFIG="$BUILD/sdkconfig" -DSDKCONFIG_DEFAULTS="$DEFAULTS" \
        set-target esp32c6 build > "$BUILD.compilacion.log" 2>&1 || {
        echo "La compilación falló: revisa $BUILD.compilacion.log"; exit 1; }
    (cd "$BUILD" && python -m esptool --chip esp32c6 merge-bin --pad-to-size 4MB \
        -o "$FLASH" @flash_args >/dev/null)
    # eFuses vacíos: chip v0.0 y MAC 00:00:00:00:00:00 (el id del interruptor sale 000000000000).
    head -c 4096 /dev/zero > "$EFUSE"
elif [ ! -f "$FLASH" ]; then
    echo "No hay imagen que repetir: ejecuta primero sin --repetir"
    exit 1
fi

ARGS=(-M esp32c6 -nographic
      -drive "file=$FLASH,if=mtd,format=raw"
      -drive "file=$EFUSE,if=none,format=raw,id=efuse"
      -global driver=nvram.esp32c6.efuse,property=drive,value=efuse
      -global driver=timer.esp32c6.timg,property=wdt_disable,value=true
      -nic user,model=open_eth)

if [ -z "$SEGUNDOS" ]; then
    echo "Arrancando (sal con Ctrl-A y luego X) ..."
    exec "$QEMU_BIN" "${ARGS[@]}"
fi

echo "Arrancando durante $SEGUNDOS s ..."
set +e
timeout "$SEGUNDOS" "$QEMU_BIN" "${ARGS[@]}" > "$LOG" 2>&1
set -e

reinicios=$(grep -c "^rst:" "$LOG" || true)
fallos=$(grep -cE "assert failed|Guru Meditation|abort\(\)|panic|Backtrace" "$LOG" || true)
echo
echo "---- Mensajes de la aplicación ----"
grep -E "^[IWE] \([0-9]+\) (main_task|settings|app|inputs|ui|relay|store|wifi|link|portal|mqtt)" "$LOG" | cut -c1-150 || true
echo "-----------------------------------"
echo "Arranques: $reinicios (1 = sin reinicios)   Fallos: $fallos"
echo "Registro completo: $LOG"
if [ "$reinicios" -gt 1 ] || [ "$fallos" -gt 0 ]; then
    echo "Primer fallo:"
    grep -m1 -E "assert failed|Guru Meditation|abort\(\)|panic" "$LOG" | cut -c1-150 || true
    if grep -q "esp_phy_enable" "$LOG"; then
        echo "  -> Es la WiFi: QEMU no emula la radio. Usa --sin-red."
    fi
    exit 2
fi
