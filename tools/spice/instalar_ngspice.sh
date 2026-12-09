#!/usr/bin/env bash
# Deja ngspice listo para tools/spice/s1_sim.py sin instalar nada en el sistema.
#
# Si ngspice ya está instalado (por ejemplo, con `sudo apt install ngspice`), no hace nada.
# Si no, descarga el paquete de la distribución (Debian/Ubuntu) y lo extrae en
# tools/spice/.cache/ngspice (fuera de git), sin sudo.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
CACHE="$DIR/.cache"
BIN="$CACHE/ngspice/usr/bin/ngspice"

if command -v ngspice >/dev/null; then
    echo "ngspice ya está instalado en el sistema: $(command -v ngspice)"
    exit 0
fi
if [ -x "$BIN" ]; then
    echo "ngspice listo: $BIN"
    exit 0
fi
if ! command -v apt-get >/dev/null; then
    echo "No hay apt-get: instala ngspice con el gestor de paquetes de tu sistema."
    exit 1
fi

mkdir -p "$CACHE/deb"
(cd "$CACHE/deb" && apt-get download ngspice)
dpkg-deb -x "$CACHE"/deb/ngspice_*.deb "$CACHE/ngspice"

if ldd "$BIN" | grep -q "not found"; then
    echo "ngspice necesita bibliotecas que faltan en el sistema:"
    ldd "$BIN" | grep "not found"
    echo "Instálalas, o instala ngspice directamente: sudo apt install ngspice"
    exit 1
fi
echo "ngspice listo: $("$BIN" --version 2>/dev/null | grep -m1 ngspice || true)"
echo "  $BIN"
