#!/usr/bin/env python3
"""Genera docs/instalacion/conexion_luz.png: el modelo 3D de la placa y cómo se conecta a la luz.

Uso:
    python3 docs/instalacion/gen_diagrama_conexion.py

Renderiza la placa con `kicad-cli pcb render` (vista isométrica), localiza los tornillos de la
bornera J1 en la imagen y dibuja encima el cableado hacia el tablero, el interruptor de pared y la luz.
Requisitos: kicad-cli (KiCad 10) en ~/.local/bin o en el PATH, y Pillow.
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent
PCB = REPO / "hardware/plc_esp32_v2.kicad_pcb"
SALIDA = AQUI / "conexion_luz.png"

FUENTES = Path("/usr/share/fonts/truetype/dejavu")
F = {k: ImageFont.truetype(str(FUENTES / v), s) for k, (v, s) in {
    "titulo": ("DejaVuSans-Bold.ttf", 46), "sub": ("DejaVuSans.ttf", 26), "h": ("DejaVuSans-Bold.ttf", 28),
    "txt": ("DejaVuSans.ttf", 24), "peq": ("DejaVuSans.ttf", 21), "tag": ("DejaVuSans-Bold.ttf", 24),
}.items()}

FONDO = (247, 247, 244)
TINTA = (34, 38, 46)
GRIS = (110, 116, 126)
# Colores de cable habituales en instalaciones de 120 V
CABLES = {
    "L": ((25, 25, 25), "Fase (L)"),
    "N": ((250, 250, 250), "Neutro (N)"),
    "S1": ((205, 35, 35), "Retorno del interruptor (S1)"),
    "L_OUT": ((30, 95, 200), "Fase conmutada a la luz (L_OUT)"),
}


def kicad_cli() -> str:
    for c in (os.path.expanduser("~/.local/bin/kicad-cli"), shutil.which("kicad-cli")):
        if c and Path(c).exists():
            return c
    sys.exit("No se encontró kicad-cli")


def render(tmp: Path) -> Image.Image:
    out = tmp / "placa_iso.png"
    subprocess.run([kicad_cli(), "pcb", "render", "--side", "top", "--quality", "high", "--background",
                    "transparent", "--perspective", "--rotate", "-50,0,35", "--zoom", "0.62",
                    "--width", "1600", "--height", "1300", "-o", str(out), str(PCB)],
                   check=True, capture_output=True)
    return Image.open(out).convert("RGBA")


def tornillos(im: Image.Image) -> list[tuple[float, float]]:
    """Centros de los 4 tornillos de J1 (blanco dentro del bloque verde), de izquierda a derecha."""
    W, H = im.size
    px = im.load()
    verdes = [(x, y) for y in range(0, H, 2) for x in range(0, W, 2)
              if px[x, y][3] > 200 and px[x, y][1] > 150 and px[x, y][0] < 120 and px[x, y][1] - px[x, y][0] > 70]
    x0, y0 = min(p[0] for p in verdes), min(p[1] for p in verdes)
    x1, y1 = max(p[0] for p in verdes), max(p[1] for p in verdes)
    blancos = {(x, y) for y in range(y0, y1) for x in range(x0, x1)
               if px[x, y][3] > 200 and min(px[x, y][:3]) > 200}
    vistos, grupos = set(), []
    for p in blancos:
        if p in vistos:
            continue
        pila, comp = [p], []
        vistos.add(p)
        while pila:
            u = pila.pop()
            comp.append(u)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    v = (u[0] + dx, u[1] + dy)
                    if v in blancos and v not in vistos:
                        vistos.add(v)
                        pila.append(v)
        if len(comp) > 300:      # mitades de cabeza de tornillo (la ranura las parte en dos)
            grupos.append((sum(x for x, _ in comp) / len(comp), sum(y for _, y in comp) / len(comp), len(comp)))
    # Descarta lo que no está en la fila de tornillos (flecha del pin 1, textos blancos de la serigrafía):
    # la fila va en diagonal, así que se busca la recta que pasa cerca del mayor número de manchas
    def cerca(g, a, b):
        (ax, ay), (bx, by) = a[:2], b[:2]
        n = math.hypot(bx - ax, by - ay) or 1
        return abs((bx - ax) * (ay - g[1]) - (ax - g[0]) * (by - ay)) / n < 15
    mejor = max(([g for g in grupos if cerca(g, a, b)] for a in grupos for b in grupos if a is not b),
                key=len, default=grupos)
    grupos = sorted(g[:2] for g in mejor)
    if len(grupos) != 8:
        sys.exit(f"Se esperaban 8 mitades de tornillo y se encontraron {len(grupos)}")
    return [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(grupos[0::2], grupos[1::2])]


def linea(d: ImageDraw.ImageDraw, pts, color, ancho=16):
    borde = (90, 90, 90) if color == CABLES["N"][0] else (15, 15, 15)
    d.line(pts, fill=borde, width=ancho + 6, joint="curve")
    d.line(pts, fill=color, width=ancho, joint="curve")
    for p in pts[1:-1]:
        r = (ancho + 6) / 2
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=borde)
        r = ancho / 2
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)


def empalme(d, p):
    d.ellipse([p[0] - 15, p[1] - 15, p[0] + 15, p[1] + 15], fill=(240, 180, 40), outline=TINTA, width=3)


def etiqueta(d, p, texto, color, ancla="lm"):
    izq, arr, der, aba = d.textbbox(p, texto, font=F["tag"], anchor=ancla)
    d.rounded_rectangle([izq - 10, arr - 6, der + 10, aba + 6], radius=8, fill=(255, 255, 255), outline=color, width=3)
    d.text(p, texto, font=F["tag"], fill=TINTA, anchor=ancla)


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        iso = render(Path(td))
    screws = tornillos(iso)                       # N, L_OUT, L, S1 (orden de la bornera)
    caja = iso.getchannel("A").getbbox()
    iso = iso.crop(caja)
    k = 1.2
    iso = iso.resize((int(iso.width * k), int(iso.height * k)), Image.LANCZOS)
    OX, OY = 40, 150

    def tr(p):
        return ((p[0] - caja[0]) * k + OX, (p[1] - caja[1]) * k + OY)

    # Entrada de cable: en la cara frontal, debajo de cada tornillo (medido en el render)
    entradas = [tr((x + 25, y + 117)) for x, y in screws]
    nombres = ["N", "L_OUT", "L", "S1"]

    W, H = 2600, 1640
    img = Image.new("RGB", (W, H), FONDO)
    img.paste(iso, (OX, OY), iso)
    d = ImageDraw.Draw(img)

    d.text((60, 40), "Conexión del módulo PLC_ESP32 V2 a la luz (120 V)", font=F["titulo"], fill=TINTA)
    d.text((62, 100), "Modelo 3D de la placa rev. 6 · bornera J1 (rotulada N · LOAD · L · S1): 1 = N, 2 = L_OUT, 3 = L, 4 = S1",
           font=F["sub"], fill=GRIS)

    # ---- dispositivos (rótulos donde no pasa ningún cable) ----
    # Interruptor de pared
    sx0, sy0, sx1, sy1 = 1650, 200, 1850, 440
    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=18, fill=(255, 255, 255), outline=TINTA, width=4)
    d.rounded_rectangle([1725, 265, 1775, 375], radius=12, fill=(225, 225, 220), outline=TINTA, width=3)
    d.rounded_rectangle([1732, 272, 1768, 318], radius=8, fill=(160, 160, 155))
    d.text((1625, 295), "Interruptor de pared", font=F["h"], fill=TINTA, anchor="rm")
    d.text((1625, 335), "simple, un polo, sin piloto", font=F["peq"], fill=GRIS, anchor="rm")
    sw_top, sw_bot = (1750, sy0), (1750, sy1)

    # Tablero (breaker)
    px0, py0, px1, py1 = 2150, 230, 2500, 560
    d.rounded_rectangle([px0, py0, px1, py1], radius=14, fill=(70, 76, 86), outline=TINTA, width=4)
    d.rounded_rectangle([2245, 290, 2405, 480], radius=8, fill=(30, 33, 38))
    d.rounded_rectangle([2300, 330, 2350, 410], radius=6, fill=(225, 225, 225))
    d.text((2325, 445), "15 A", font=F["peq"], fill=(230, 230, 230), anchor="mm")
    d.text((2325, 180), "Tablero eléctrico", font=F["h"], fill=TINTA, anchor="mm")
    d.text((2325, 213), "breaker del circuito, 120 V", font=F["peq"], fill=GRIS, anchor="mm")
    pan_L, pan_N = (px0, 300), (2440, py1)

    # Luz (lámpara de techo: casquillo arriba, así le llegan los dos cables desde arriba)
    lx, base_y = 2100, 880
    d.rectangle([lx - 55, base_y, lx + 55, base_y + 60], fill=(170, 170, 170), outline=TINTA, width=4)
    cy = base_y + 60 + 95
    d.ellipse([lx - 100, cy - 95, lx + 100, cy + 95], fill=(255, 226, 120), outline=TINTA, width=4)
    for a in range(20, 170, 25):
        c, sn = math.cos(math.radians(a)), math.sin(math.radians(a))
        d.line([(lx + 118 * c, cy + 118 * sn), (lx + 145 * c, cy + 145 * sn)], fill=(240, 180, 40), width=6)
    d.text((1950, cy - 15), "Luz", font=F["h"], fill=TINTA, anchor="rm")
    d.text((1950, cy + 20), "hasta 5 A resistivos (600 W)", font=F["peq"], fill=GRIS, anchor="rm")
    luz_L, luz_N = (lx - 30, base_y), (lx + 30, base_y)

    # ---- cables ----
    def salida(p):
        return (p[0] + 58, p[1] + 130)

    e = dict(zip(nombres, entradas))
    s = {n: salida(e[n]) for n in nombres}
    # S1: bornera -> interruptor (abajo)
    linea(d, [e["S1"], s["S1"], (sw_bot[0], s["S1"][1]), sw_bot], CABLES["S1"][0])
    # L: bornera -> empalme -> interruptor (arriba) y tablero
    emp_L = (1960, 160)
    linea(d, [e["L"], s["L"], (emp_L[0], s["L"][1]), emp_L], CABLES["L"][0])
    linea(d, [emp_L, (sw_top[0], emp_L[1]), sw_top], CABLES["L"][0])
    linea(d, [emp_L, (2080, emp_L[1]), (2080, pan_L[1]), pan_L], CABLES["L"][0])
    # L_OUT: bornera -> luz
    linea(d, [e["L_OUT"], s["L_OUT"], (luz_L[0], s["L_OUT"][1]), luz_L], CABLES["L_OUT"][0])
    # N: bornera -> por debajo de la luz -> empalme -> tablero y luz
    y_n = 1185
    emp_N = (2440, 820)
    linea(d, [e["N"], s["N"], (s["N"][0], y_n), (emp_N[0], y_n), emp_N], CABLES["N"][0])
    linea(d, [emp_N, pan_N], CABLES["N"][0])
    linea(d, [emp_N, (luz_N[0], emp_N[1]), luz_N], CABLES["N"][0])
    empalme(d, emp_L)
    empalme(d, emp_N)

    # Etiqueta de cada borne sobre su propio cable, a alturas alternas para que no se pisen
    for n, f in zip(nombres, (0.8, 0.42, 0.8, 0.42)):
        p, q = e[n], s[n]
        etiqueta(d, (p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])), n,
                 CABLES[n][0] if n != "N" else (90, 90, 90), ancla="mm")

    # ---- leyenda ----
    lx0, ly0, ly1 = 60, 1225, 1610
    d.rounded_rectangle([lx0, ly0, 1180, ly1], radius=16, fill=(255, 255, 255), outline=(200, 200, 195), width=2)
    d.text((lx0 + 30, ly0 + 22), "Cables", font=F["h"], fill=TINTA)
    for i, n in enumerate(("L", "N", "S1", "L_OUT")):
        y = ly0 + 85 + i * 52
        linea(d, [(lx0 + 30, y), (lx0 + 130, y)], CABLES[n][0], ancho=12)
        d.text((lx0 + 155, y), CABLES[n][1], font=F["txt"], fill=TINTA, anchor="lm")
    d.ellipse([lx0 + 65, ly0 + 300, lx0 + 95, ly0 + 330], fill=(240, 180, 40), outline=TINTA, width=3)
    d.text((lx0 + 155, ly0 + 315), "Empalme (borna o conector de empalme)", font=F["txt"], fill=TINTA, anchor="lm")

    # ---- reglas ----
    rx0 = 1220
    d.rounded_rectangle([rx0, ly0, 1880, ly1], radius=16, fill=(255, 248, 230), outline=(230, 180, 60), width=3)
    d.text((rx0 + 25, ly0 + 22), "Reglas de instalación", font=F["h"], fill=TINTA)
    reglas = [
        "1. Corta el breaker antes de conectar.",
        "2. Interruptor y módulo en el mismo",
        "    circuito (mismo breaker).",
        "3. Interruptor simple, sin piloto ni",
        "    electrónica.",
        "4. Hilo S1 de 20 m como máximo; mejor",
        "    módulo e interruptor en la misma caja.",
    ]
    for i, t in enumerate(reglas):
        d.text((rx0 + 25, ly0 + 75 + i * 40), t, font=F["peq"], fill=TINTA)

    # ---- notas ----
    nx0 = 1920
    d.rounded_rectangle([nx0, ly0, W - 40, ly1], radius=16, fill=(255, 255, 255), outline=(200, 200, 195), width=2)
    d.text((nx0 + 25, ly0 + 22), "Notas", font=F["h"], fill=TINTA)
    notas = [
        "El interruptor de pared ya no corta",
        "la luz: solo avisa al módulo, y el relé",
        "conmuta la fase hacia L_OUT.",
        "La tierra (verde) va a la caja y a la luz;",
        "el módulo no la usa.",
        "Diagrama ilustrativo: respeta el",
        "código eléctrico local.",
    ]
    for i, t in enumerate(notas):
        d.text((nx0 + 25, ly0 + 75 + i * 40), t, font=F["peq"], fill=TINTA)

    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    img.save(SALIDA, optimize=True)
    print(f"Guardado {SALIDA} ({W}x{H}); tornillos de J1 en {[(round(x), round(y)) for x, y in screws]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
