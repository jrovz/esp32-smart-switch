#!/usr/bin/env python3
"""
Simulación de la entrada S1 (interruptor de pared) con ngspice y la lógica real del firmware.

Barre tensión de red, CTR del optoacoplador, tolerancia de C5 y capacidad del cableado, y
comprueba los criterios de docs/especificacion_tecnica.md §10:
  - S1 cerrado a 100 V con CTR mínimo: SW_IN < 0,8 V
  - A 140 V: potencia en cada resistencia < 50 % de su nominal

Cada forma de onda se pasa además por firmware/main/input_logic.c (muestreo cada 5 ms y
antirrebote de 50 ms) para ver cuántas veces alternaría la luz el firmware real.

Uso:  python3 tools/spice/s1_sim.py            (escribe tools/spice/resultados/)
Requisitos: ngspice (tools/spice/instalar_ngspice.sh lo deja en tools/spice/.cache/) y un
compilador de C.
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent
PLANTILLA = AQUI / "s1_entrada.cir"
SALIDA = AQUI / "resultados"

VDD = 3.3
VIL = 0.25 * VDD   # ESP32-C6: máximo nivel bajo garantizado
VIH = 0.75 * VDD   # ESP32-C6: mínimo nivel alto garantizado
CRIT_SWIN = 0.8    # criterio de la especificación (§10)
R_SERIE = 39e3
P_NOMINAL = 0.25   # W, resistencia 1206 estándar (⚠ confirmar con la referencia de la BOM)
DEBOUNCE_MS = 50
TON, TOFF, TSTOP = 0.2, 0.7, 1.0

CTR_MODELOS = {
    "mín. 20 %": (0.2, 0.0),
    "mín. 20 %, cae bajo 1 mA": (0.2, 1.0),   # supuesto pesimista: CTR ∝ IF por debajo de 1 mA
    "máx. 300 %": (3.0, 0.0),
    "máx. 300 %, cae bajo 1 mA": (3.0, 1.0),
}


# ------------------------------------------------------------------ herramientas

def buscar_ngspice() -> str:
    for cand in (os.environ.get("NGSPICE"), str(AQUI / ".cache/ngspice/usr/bin/ngspice"), shutil.which("ngspice")):
        if cand and Path(cand).is_file():
            return cand
    sys.exit("No se encontró ngspice: ejecuta tools/spice/instalar_ngspice.sh o instala el paquete ngspice.")


def compilar_puente(tmp: Path) -> Path:
    exe = tmp / "s1_firmware"
    main = REPO / "firmware/main"
    subprocess.run(["cc", "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{main}", "-o", str(exe),
                    str(AQUI / "s1_firmware.c"), str(main / "input_logic.c")], check=True)
    return exe


@dataclass
class Onda:
    t: list[float]
    v: list[float]
    i: list[float]

    def ventana(self, a: float, b: float) -> tuple[list[float], list[float]]:
        idx = [k for k, x in enumerate(self.t) if a <= x < b]
        return [self.v[k] for k in idx], [self.i[k] for k in idx]

    def primer_cruce(self, desde: float, cond) -> float | None:
        for x, y in zip(self.t, self.v):
            if x > desde and cond(y):
                return x - desde
        return None


def simular(ng: str, tmp: Path, nombre: str, *, vrms, ctr, ctrexp, cwire=1e-12, ccap=1e-6,
            fase=0, ton=TON, toff=TOFF, tstop=TSTOP, rb=1e12) -> Onda:
    sub = {"VRMS": vrms, "FASE": fase, "CTR": ctr, "CTREXP": ctrexp, "CWIRE": cwire, "CCAP": ccap,
           "TON": ton, "TOFF": toff, "TSTOP": tstop, "RB": rb, "OUT": str(tmp / nombre)}
    texto = PLANTILLA.read_text(encoding="utf-8")
    for k, val in sub.items():
        texto = texto.replace("{" + k + "}", str(val))
    cir = tmp / f"{nombre}.cir"
    cir.write_text(texto, encoding="utf-8")
    r = subprocess.run([ng, "-b", str(cir)], cwd=tmp, capture_output=True, text=True, timeout=600)
    csv = tmp / f"{nombre}.csv"
    if r.returncode != 0 or not csv.exists():
        sys.exit(f"ngspice falló en {nombre}:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    t, v, i = [], [], []
    for linea in csv.read_text().splitlines():
        c = linea.split()
        if len(c) >= 4:
            t.append(float(c[0]))
            v.append(float(c[1]))
            i.append(float(c[3]))
    return Onda(t, v, i)


def firmware(puente: Path, onda: Onda, modo: str = "toggle") -> list[tuple[int, str, bool]]:
    entrada = "\n".join(f"{x:.6f} {y:.6f}" for x, y in zip(onda.t, onda.v))
    r = subprocess.run([str(puente), f"{VIL}", f"{VIH}", str(DEBOUNCE_MS), modo],
                       input=entrada, capture_output=True, text=True, check=True)
    eventos = []
    for linea in r.stdout.splitlines():
        c = linea.split()
        if c[0] == "CAMBIO":
            eventos.append((int(c[1]), c[2], c[3] == "alterna"))
    return eventos


def rms(xs: list[float]) -> float:
    return math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else 0.0


def ms(x: float | None) -> str:
    return "nunca" if x is None else f"{x * 1e3:.0f} ms"


# ------------------------------------------------------------------ figura SVG (sin dependencias)

def svg(ondas: list[tuple[str, Onda, str]], titulo: str, ruta: Path, marcas: list[tuple[float, str]]) -> None:
    W, H, ML, MR, MT, MB = 820, 340, 56, 16, 34, 40
    pw, ph = W - ML - MR, H - MT - MB
    tmax = max(o.t[-1] for _, o, _ in ondas)

    def X(t: float) -> float:
        return ML + t / tmax * pw

    def Y(v: float) -> float:
        return MT + (1 - v / 3.6) * ph

    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="{ML}" y="20" font-size="14" font-weight="bold">{titulo}</text>']
    for v, lab in ((VIH, f"VIH {VIH:.3f} V"), (VIL, f"VIL {VIL:.3f} V")):
        p.append(f'<line x1="{ML}" x2="{W - MR}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#999" stroke-dasharray="4 3"/>')
        p.append(f'<text x="{W - MR - 4}" y="{Y(v) - 4:.1f}" text-anchor="end" fill="#666">{lab}</text>')
    for t, lab in marcas:
        p.append(f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{MT}" y2="{MT + ph}" stroke="#c0504d" stroke-dasharray="2 3"/>')
        p.append(f'<text x="{X(t) + 4:.1f}" y="{MT + 12}" fill="#c0504d">{lab}</text>')
    for k in range(0, 4):
        p.append(f'<text x="{ML - 8}" y="{Y(k) + 4:.1f}" text-anchor="end">{k} V</text>')
    for k in range(0, int(tmax * 10) + 1, 2):
        p.append(f'<text x="{X(k / 10):.1f}" y="{H - MB + 16}" text-anchor="middle">{k * 100} ms</text>')
    p.append(f'<rect x="{ML}" y="{MT}" width="{pw}" height="{ph}" fill="none" stroke="#333"/>')
    for n, (lab, o, color) in enumerate(ondas):
        paso = max(1, len(o.t) // 1600)
        pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in list(zip(o.t, o.v))[::paso])
        p.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"/>')
        p.append(f'<text x="{ML + pw * 0.33:.1f}" y="{Y(1.75) + 16 * n:.1f}" fill="{color}">{lab}</text>')
    p.append("</svg>")
    ruta.write_text("\n".join(p), encoding="utf-8")


# ------------------------------------------------------------------ casos

def main() -> int:
    ng = buscar_ngspice()
    SALIDA.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="s1_spice_"))
    puente = compilar_puente(tmp)
    md: list[str] = []
    fallos: list[str] = []
    riesgos: list[str] = []

    def out(s: str = "") -> None:
        md.append(s)


    out("# Simulación de la entrada S1 (resultados)")
    out()
    out("Generado por `tools/spice/s1_sim.py` con ngspice. Modelo y supuestos en [`tools/README.md`](../../README.md#3-ngspice-la-entrada-s1).")
    out(f"Umbrales del GPIO del ESP32-C6 a 3,3 V: VIL = {VIL:.3f} V, VIH = {VIH:.3f} V. Antirrebote del firmware: {DEBOUNCE_MS} ms, muestreo cada 5 ms.")
    out(f"Interruptor cerrado de {TON * 1e3:.0f} ms a {TOFF * 1e3:.0f} ms.")
    out()

    # 1. Detección y tiempos con el interruptor cerrado y abierto
    out("## 1. Detección: interruptor cerrado y abierto")
    out()
    out("| Red | CTR | C5 | SW_IN cerrado (máx.) | Margen a VIL | Baja a VIL | Sube a VIH | Firmware: alterna tras cerrar / abrir | Alternancias |")
    out("|---|---|---|---|---|---|---|---|---|")
    figura = {}
    casos = [(v, c, 1e-6) for v in (100, 108, 120, 132) for c in ("mín. 20 %", "mín. 20 %, cae bajo 1 mA", "máx. 300 %")]
    casos += [(100, "mín. 20 %, cae bajo 1 mA", 0.6e-6), (120, "máx. 300 %", 1.2e-6)]
    for vrms, cname, ccap in casos:
        ctr, exp = CTR_MODELOS[cname]
        nombre = f"det_{vrms}_{ctr}_{exp}_{ccap}"
        o = simular(ng, tmp, nombre, vrms=vrms, ctr=ctr, ctrexp=exp, ccap=ccap)
        vc, _ = o.ventana(TON + 0.3, TOFF)
        vmax = max(vc)
        baja = o.primer_cruce(TON, lambda y: y < VIL)
        sube = o.primer_cruce(TOFF, lambda y: y > VIH)
        ev = firmware(puente, o)
        alterna = [e for e in ev if e[2]]
        lat_on = next((e[0] / 1e3 - TON for e in alterna if e[1] == "cerrado"), None)
        lat_off = next((e[0] / 1e3 - TOFF for e in alterna if e[1] == "abierto"), None)
        ok = vmax < VIL and len(alterna) == 2
        if vrms == 100 and ctr == 0.2 and vmax >= CRIT_SWIN:
            fallos.append(f"SW_IN cerrado a 100 V con {cname} = {vmax:.3f} V (criterio < {CRIT_SWIN} V)")
        if not ok:
            fallos.append(f"Detección a {vrms} V, {cname}, C5 {ccap * 1e6:.1f} µF: máx {vmax:.3f} V, {len(alterna)} alternancias")
        out(f"| {vrms} V | {cname} | {ccap * 1e6:.1f} µF | {vmax:.3f} V | {VIL - vmax:+.3f} V | {ms(baja)} | {ms(sube)} | "
            f"{ms(lat_on)} / {ms(lat_off)} | {len(alterna)} {'✅' if ok else '❌'} |")
        if vrms == 100 and cname == "mín. 20 %, cae bajo 1 mA" and ccap == 1e-6:
            figura["det"] = o
    out()
    out("*Alternancias*: veces que el firmware real (modo palanca) alternaría la luz. Lo correcto es **2**: una al cerrar y otra al abrir; el rizado de 120 Hz no debe provocar ninguna más.")
    out()

    # 2. Potencia en las resistencias
    out("## 2. Potencia y tensión en cada resistencia de 39 kΩ")
    out()
    out("| Red | Corriente (rms) | Potencia por resistencia | % de 0,25 W | Tensión de pico por resistencia |")
    out("|---|---|---|---|---|")
    for vrms in (100, 120, 132, 140, 240):
        o = simular(ng, tmp, f"pot_{vrms}", vrms=vrms, ctr=0.2, ctrexp=0.0, ton=0.0, toff=10, tstop=0.3)
        _, ic = o.ventana(0.1, 0.3)
        irms = rms(ic)
        p = irms ** 2 * R_SERIE
        vpk = max(abs(x) for x in ic) * R_SERIE
        pct = p / P_NOMINAL * 100
        if vrms == 140 and pct >= 50:
            fallos.append(f"Potencia a 140 V = {p * 1e3:.0f} mW ({pct:.0f} % de 0,25 W; criterio < 50 %)")
        nota = " (error de conexión a 240 V)" if vrms == 240 else ""
        out(f"| {vrms} V{nota} | {irms * 1e3:.3f} mA | {p * 1e3:.1f} mW | {pct:.0f} % | {vpk:.0f} V |")
    out()

    # 3. Cable largo con el interruptor ABIERTO
    out("## 3. Interruptor abierto con cable largo (acoplamiento capacitivo)")
    out()
    out("Con S1 abierto, el hilo que va del interruptor al módulo puede correr junto a L. Su capacidad deja pasar una corriente de fuga por los LED del optoacoplador (no hay resistencia en paralelo con ellos). Peor caso: 132 V.")
    out()
    out("**En la instalación prevista** (módulo dentro de la misma caja que el interruptor de pared) ese hilo mide centímetros: muy por debajo de 0,5 nF, sin riesgo. Esta sección importa si el interruptor queda **lejos** del módulo (otra caja, conmutados, tiradas largas).")
    out()
    out("El modelo \"CTR máx. 300 %\" constante es una cota muy pesimista: supone 300 % incluso con decenas de µA en el LED. El real queda entre las filas \"máx. 300 %, cae bajo 1 mA\" y \"mín. 20 %, cae bajo 1 mA\", según la curva CTR–IF del LTV-814.")
    out()
    out("| Capacidad L–S1 | Cable aprox. (50–100 pF/m ⚠) | CTR | SW_IN mín. | SW_IN medio | Lectura del GPIO | Alternancias del firmware |")
    out("|---|---|---|---|---|---|---|")
    peor = None
    for cw in (0.5e-9, 1e-9, 2e-9, 5e-9, 10e-9, 20e-9):
        for cname in ("máx. 300 %", "máx. 300 %, cae bajo 1 mA", "mín. 20 %, cae bajo 1 mA"):
            ctr, exp = CTR_MODELOS[cname]
            o = simular(ng, tmp, f"cw_{cw}_{ctr}_{exp}", vrms=132, ctr=ctr, ctrexp=exp, cwire=cw,
                        ton=10, toff=11, tstop=0.6)
            vv, _ = o.ventana(0.3, 0.6)
            vmin, vmed = min(vv), sum(vv) / len(vv)
            ev = firmware(puente, o)
            n_alt = sum(1 for e in ev if e[2])
            if vmin > VIH:
                lectura = "abierto ✅"
            elif max(vv) < VIL:
                lectura = "**cerrado (falso)** ❌"
            else:
                lectura = "⚠ zona indefinida"
            metros = f"{cw / 100e-12:.0f}–{cw / 50e-12:.0f} m"
            out(f"| {cw * 1e9:g} nF | {metros} | {cname} | {vmin:.2f} V | {vmed:.2f} V | {lectura} | {n_alt} |")
            if cname == "máx. 300 %" and vmin <= VIH and peor is None:
                peor = (cw, o)
            if cw <= 2e-9 and vmin <= VIH:
                riesgos.append(f"S1 abierto con {cw * 1e9:g} nF de cable y CTR {cname}: SW_IN mínimo {vmin:.2f} V")
    out()

    # 4. Propuesta: resistencia en paralelo con los LED
    out("## 4. Propuesta: resistencia Rb en paralelo con los LED del optoacoplador")
    out()
    out("No está en la rev. 4. Rb desvía la corriente de fuga del cableado mientras la tensión de los LED no llega a su umbral (~0,9 V). Se comprueba que no estropea la detección (100 V, CTR mínimo que cae bajo 1 mA, C5 de 0,6 µF: el peor caso de rizado) y cuánto cable aguanta con el CTR máximo constante (la cota más pesimista).")
    out()
    out("| Rb | Detección a 100 V: SW_IN máx. | Alternancias | Cable (132 V) con CTR máx. constante: SW_IN mín. | | |")
    out("|---|---|---|---|---|---|")
    out("| | | | **2 nF** | **5 nF** | **10 nF** |")
    for rb in (1e12, 22e3, 10e3, 4.7e3):
        det = simular(ng, tmp, f"rb_det_{rb}", vrms=100, ctr=0.2, ctrexp=1.0, ccap=0.6e-6, rb=rb)
        vc, _ = det.ventana(TON + 0.3, TOFF)
        n_alt = sum(1 for e in firmware(puente, det) if e[2])
        celdas = []
        for cw in (2e-9, 5e-9, 10e-9):
            o = simular(ng, tmp, f"rb_cw_{rb}_{cw}", vrms=132, ctr=3.0, ctrexp=0.0, cwire=cw, rb=rb,
                        ton=10, toff=11, tstop=0.6)
            vv, _ = o.ventana(0.3, 0.6)
            vmin = min(vv)
            celdas.append(f"{vmin:.2f} V {'✅' if vmin > VIH else '❌'}")
        nombre_rb = "sin Rb (rev. 4)" if rb >= 1e12 else f"{rb / 1e3:g} kΩ"
        out(f"| {nombre_rb} | {max(vc):.3f} V {'✅' if max(vc) < VIL else '❌'} | {n_alt} | " + " | ".join(celdas) + " |")
    out()
    out("Rb disipa menos de 0,3 mW (solo ve la tensión de los LED, ~1 V), así que vale una 0603. Va en el lado de red, entre los pines 1 y 2 de U3, que ya están a la misma distancia de aislamiento.")
    out()

    # Figuras
    if "det" in figura:
        svg([("100 V, CTR mín. que cae bajo 1 mA", figura["det"], "#1f6fb2")],
            "SW_IN al cerrar y abrir S1 (peor caso de detección)", SALIDA / "s1_deteccion.svg",
            [(TON, "cierra"), (TOFF, "abre")])
        out("![SW_IN al cerrar y abrir](s1_deteccion.svg)")
        out()
    if peor:
        cw, o = peor
        svg([(f"S1 abierto, {cw * 1e9:g} nF de cable, 132 V, CTR máx.", o, "#c0504d")],
            f"SW_IN con S1 abierto: {cw * 1e9:g} nF de cable y CTR máx. constante (cota pesimista)",
            SALIDA / "s1_cable_largo.svg", [])
        out("![SW_IN con cable largo](s1_cable_largo.svg)")
        out()

    out("## Veredicto")
    out()
    if fallos:
        out("❌ **Criterios de la especificación que no se cumplen:**")
        out()
        for f in fallos:
            out(f"- {f}")
    else:
        out("✅ **Criterios de la especificación (§10): se cumplen.** S1 se detecta en todo el rango, con margen, y el firmware alterna exactamente una vez por maniobra; la potencia en las resistencias queda muy por debajo del límite.")
    out()
    if riesgos:
        out("⚠ **Riesgo fuera de la especificación: interruptor lejos del módulo.** Si el hilo de S1 corre decenas de metros junto a L, con el interruptor abierto puede leerse \"cerrado\". Cuánto cable se tolera depende de cómo cae el CTR del LTV-814 con corrientes de decenas de µA (curva CTR–IF de la hoja de datos, o medirlo). En la instalación prevista, con el interruptor en la misma caja, no aplica. Casos con 2 nF o menos que entran en riesgo:")
        out()
        for r_ in riesgos:
            out(f"- {r_}")
    out()
    (SALIDA / "resultados.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n".join(md))
    return 1 if fallos else 0  # los riesgos se informan, pero no son criterios de la especificación


if __name__ == "__main__":
    sys.exit(main())
