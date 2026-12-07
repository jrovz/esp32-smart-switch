#!/usr/bin/env bash
# Instala el QEMU de Espressif con soporte para ESP32-C6 en tools/qemu/.cache (fuera de git).
#
# Hace falta la versión esp-develop-9.2.2-20261109 o posterior: es la primera con ESP32-C6.
# La que trae ESP-IDF 6.1.1 (20260417) no lo soporta.
#
# Uso: tools/qemu/instalar_qemu.sh
set -euo pipefail

TAG="esp-develop-9.2.2-20261109"
VER="esp_develop_9.2.2_20261109"
ASSET="qemu-riscv32-softmmu-${VER}-x86_64-linux-gnu.tar.xz"
SUMS="qemu-${VER}-checksum.sha256"
BASE="https://github.com/espressif/qemu/releases/download/${TAG}"

DIR="$(cd "$(dirname "$0")" && pwd)"
CACHE="$DIR/.cache"
QEMU_BIN="$CACHE/qemu/bin/qemu-system-riscv32"
LIBDIR="$CACHE/lib"

if [ "$(uname -s)-$(uname -m)" != "Linux-x86_64" ]; then
    echo "Este script descarga el binario para Linux x86_64. Para otro sistema, elige el tuyo en:"
    echo "  https://github.com/espressif/qemu/releases/tag/${TAG}"
    exit 1
fi

mkdir -p "$CACHE/descargas"
cd "$CACHE/descargas"

if [ ! -x "$QEMU_BIN" ]; then
    echo "Descargando ${ASSET} (~17 MB) de las releases oficiales de Espressif..."
    curl -fsSL --retry 3 -o "$ASSET" "$BASE/$ASSET"
    curl -fsSL --retry 3 -o "$SUMS" "$BASE/$SUMS"

    # El fichero de sumas usa el formato "hash *nombre": se comprueba solo nuestro archivo.
    expected="$(grep -F "*${ASSET}" "$SUMS" | awk '{print $1}')"
    actual="$(sha256sum "$ASSET" | awk '{print $1}')"
    if [ -z "$expected" ] || [ "$expected" != "$actual" ]; then
        echo "ERROR: la suma SHA-256 no coincide (esperada '${expected}', obtenida '${actual}')."
        rm -f "$ASSET"
        exit 1
    fi
    echo "Suma SHA-256 verificada."
    rm -rf "$CACHE/qemu"
    tar -xJf "$ASSET" -C "$CACHE"
fi

# libslirp (red de usuario de QEMU) no viene en el paquete. Si el sistema no la tiene, se
# descarga del repositorio de la distribución sin necesidad de sudo.
if LD_LIBRARY_PATH="$LIBDIR" ldd "$QEMU_BIN" | grep -q "not found"; then
    missing="$(LD_LIBRARY_PATH="$LIBDIR" ldd "$QEMU_BIN" | grep "not found" | awk '{print $1}')"
    if [ "$missing" = "libslirp.so.0" ] && command -v apt-get >/dev/null; then
        echo "Falta libslirp.so.0: se descarga el paquete libslirp0 (sin instalarlo en el sistema)."
        mkdir -p "$CACHE/deb" "$LIBDIR"
        (cd "$CACHE/deb" && apt-get download libslirp0 && dpkg-deb -x libslirp0_*.deb extraido)
        cp -a "$CACHE"/deb/extraido/usr/lib/*/libslirp.so.0* "$LIBDIR/"
    else
        echo "ERROR: faltan bibliotecas del sistema:"
        echo "$missing"
        echo "Instálalas con el gestor de paquetes de tu distribución (por ejemplo, libslirp0)."
        exit 1
    fi
fi

if ! LD_LIBRARY_PATH="$LIBDIR" "$QEMU_BIN" -machine help | grep -q "^esp32c6"; then
    echo "ERROR: este QEMU no tiene la máquina esp32c6."
    exit 1
fi
echo "QEMU listo: $(LD_LIBRARY_PATH="$LIBDIR" "$QEMU_BIN" --version | head -1)"
echo "  $QEMU_BIN"
