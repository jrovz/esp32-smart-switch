#!/usr/bin/env python3
"""Generador del esquemático inicial de PLC_ESP32 V2 (KiCad 10).

Crea hardware/plc_esp32_v2.kicad_sch a partir de la especificación
docs/especificacion_tecnica.md. Los componentes se conectan con etiquetas
de red y símbolos de alimentación en el extremo de cada pin, así el circuito
queda definido sin dibujar cables a mano.

Es un *bootstrap*: una vez que el esquemático se edite en KiCad, la fuente de
verdad pasa a ser el .kicad_sch y este script no debe volver a ejecutarse sobre
él (sobrescribiría los cambios).

Uso:
    python3 gen_schematic.py                # busca las librerías en el AppImage montado
    KICAD_SYMBOL_DIR=/ruta python3 gen_schematic.py
"""
from __future__ import annotations

import copy
import glob
import json
import os
import sys
import uuid
from pathlib import Path

PROJECT = "plc_esp32_v2"
OUT_DIR = Path(__file__).resolve().parent.parent
GRID = 2.54
STUB = 2.54

# Piezas de compra (LCSC/JLCPCB, buscadas el 2026-12-09). Se aplican en place() y
# tienen prioridad sobre el MPN que se pase en extra.
PIEZAS = {
    'J2': {'MPN': 'YUWENFA PTCFW-H12E-017 (2.ª fuente: SHOU HAN TYPE-C 16PLT-H6.5 C3151748, XUNPU TYPEC-303-ACP16 C720628); misma huella que GCT USB4120-03-C', 'LCSC Part': 'C54829825'},
    'C1': {'MPN': 'Samsung CL21A106KAYNNNE (25 V)', 'LCSC Part': 'C15850'},
    'C2': {'MPN': 'Samsung CL21A106KAYNNNE (25 V)', 'LCSC Part': 'C15850'},
    'C3': {'MPN': 'Samsung CL31A226KAHNNNE (25 V)', 'LCSC Part': 'C12891'},
    'C4': {'LCSC Part': 'C14663'},
    'C5': {'LCSC Part': 'C15849'},
    'C6': {'MPN': 'Samsung CL21A226MAQNNNE (25 V)', 'LCSC Part': 'C45783'},
    'C7': {'LCSC Part': 'C15849'},
    'C8': {'MPN': 'Samsung CL31A226KAHNNNE (25 V)', 'LCSC Part': 'C12891'},
    'C9': {'LCSC Part': 'C14663'},
    'D1': {'LCSC Part': 'C81598'},
    'D2': {'LCSC Part': 'C82046'},
    'F1': {'MPN': 'Littelfuse 0443.500DR (NANO2 443, 250 VAC T, 50 A, UL E10480)', 'LCSC Part': 'C315874'},
    'J1': {'MPN': 'DORABO DB302-5.0-4P-GN-S (M3, 12-20 AWG / 4 mm², cURus 300 V 20 A)', 'LCSC Part': 'C5143708'},
    'J3': {'LCSC Part': 'C160392'},
    'K1': {'MPN': 'Omron G5NB-1A-E-DC5V', 'LCSC Part': 'C48746'},
    'LED1': {'MPN': 'Everlight 19-217/G7C-AN1P2/6T (verde-amarillo, Vf ~2 V)', 'LCSC Part': 'C2986030'},
    'PS1': {'LCSC Part': 'C209903'},
    'Q1': {'LCSC Part': 'C20917'},
    'R1': {'MPN': 'UNI-ROYAL 1206W4F3902T5E', 'LCSC Part': 'C18008'},
    'R2': {'MPN': 'UNI-ROYAL 1206W4F3902T5E', 'LCSC Part': 'C18008'},
    'R3': {'MPN': 'UNI-ROYAL 1206W4F3902T5E', 'LCSC Part': 'C18008'},
    'R4': {'LCSC Part': 'C25819'},
    'R5': {'LCSC Part': 'C25803'},
    'R6': {'LCSC Part': 'C22775'},
    'R7': {'LCSC Part': 'C25804'},
    'R8': {'LCSC Part': 'C21190'},
    'R9': {'LCSC Part': 'C25804'},
    'R10': {'LCSC Part': 'C25804'},
    'R11': {'LCSC Part': 'C23186'},
    'R12': {'LCSC Part': 'C23186'},
    'R13': {'LCSC Part': 'C23162'},
    'R14': {'LCSC Part': 'C23162'},
    'R15': {'LCSC Part': 'C23162'},
    'RV1': {'MPN': 'VDR-07D241K', 'LCSC Part': 'C283926'},
    'SW1': {'MPN': 'C&K PTS810SJM250SMTRLFS', 'LCSC Part': 'C116501'},
    'U1': {'LCSC Part': 'C5736265'},
    'U2': {'LCSC Part': 'C500795'},
    'U3': {'MPN': 'Lite-On LTV-814S-TA1-A (rango A: CTR 50-150 % a ±1 mA)', 'LCSC Part': 'C108051'},
    'U4': {'LCSC Part': 'C7519'},
    'U5': {'LCSC Part': 'C6650'},
}
NS = uuid.UUID("6f1c2d3e-0000-4000-8000-00000000e532")  # espacio fijo -> UUID estables entre regeneraciones

POWER_NETS = {"GND", "+5V", "+3V3"}


# --------------------------------------------------------------------------
# S-expressions
# --------------------------------------------------------------------------
class Q(str):
    """Cadena que se serializa entre comillas."""


def parse(text: str):
    pos, n = 0, len(text)

    def skip():
        nonlocal pos
        while pos < n and text[pos] in " \t\r\n":
            pos += 1

    def expr():
        nonlocal pos
        skip()
        c = text[pos]
        if c == "(":
            pos += 1
            out = []
            while True:
                skip()
                if text[pos] == ")":
                    pos += 1
                    return out
                out.append(expr())
        if c == '"':
            pos += 1
            buf = []
            while text[pos] != '"':
                if text[pos] == "\\":
                    pos += 1
                    buf.append({"n": "\n", "t": "\t"}.get(text[pos], text[pos]))
                else:
                    buf.append(text[pos])
                pos += 1
            pos += 1
            return Q("".join(buf))
        start = pos
        while pos < n and text[pos] not in ' \t\r\n()':
            pos += 1
        return text[start:pos]

    return expr()


def dump(x, ind=0) -> str:
    if isinstance(x, Q):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(x, (int, float)):
        return fmt(x)
    if isinstance(x, str):
        return x
    if not any(isinstance(i, list) for i in x):
        return "(" + " ".join(dump(i) for i in x) + ")"
    pad = "\t" * (ind + 1)
    head = [dump(i) for i in x if not isinstance(i, list)]
    out = "(" + " ".join(head)
    for i in x:
        if isinstance(i, list):
            out += "\n" + pad + dump(i, ind + 1)
    return out + "\n" + "\t" * ind + ")"


def fmt(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def find(node, key):
    return next((i for i in node if isinstance(i, list) and i and i[0] == key), None)


def find_all(node, key):
    return [i for i in node if isinstance(i, list) and i and i[0] == key]


# --------------------------------------------------------------------------
# Librerías
# --------------------------------------------------------------------------
def symbol_dir() -> Path:
    env = os.environ.get("KICAD_SYMBOL_DIR")
    if env:
        return Path(env)
    for cand in ["/usr/share/kicad/symbols", *glob.glob("/tmp/.mount_kicad*/share/kicad/symbols")]:
        if Path(cand, "Device.kicad_symdir").exists():
            return Path(cand)
    sys.exit("No encuentro las librerías de símbolos: abre KiCad (AppImage) o define KICAD_SYMBOL_DIR")


SYMDIR = symbol_dir()
_cache: dict[tuple[str, str], list] = {}


def load_symbol(lib: str, name: str) -> list:
    """Devuelve el símbolo aplanado (sin 'extends') con nombre `name`."""
    key = (lib, name)
    if key in _cache:
        return copy.deepcopy(_cache[key])
    if lib == PROJECT:   # librería propia del proyecto (un solo archivo .kicad_sym)
        path = OUT_DIR / "lib" / f"{PROJECT}.kicad_sym"
    else:
        path = SYMDIR / f"{lib}.kicad_symdir" / f"{name}.kicad_sym"
    root = parse(path.read_text(encoding="utf-8"))
    sym = next(s for s in find_all(root, "symbol") if s[1] == name)
    ext = find(sym, "extends")
    if ext:
        parent = load_symbol(lib, ext[1])
        flat = [parent[0], Q(name)]
        child_props = {p[1]: p for p in find_all(sym, "property")}
        for item in parent[2:]:
            if isinstance(item, list) and item[0] == "property" and item[1] in child_props:
                flat.append(child_props.pop(item[1]))
            elif isinstance(item, list) and item[0] == "symbol":
                sub = copy.deepcopy(item)
                sub[1] = Q(str(sub[1]).replace(ext[1], name, 1))
                flat.append(sub)
            else:
                flat.append(item)
        # propiedades que solo existen en el hijo
        idx = max(i for i, it in enumerate(flat) if isinstance(it, list) and it[0] == "property")
        for p in child_props.values():
            idx += 1
            flat.insert(idx, p)
        sym = flat
    _cache[key] = sym
    return copy.deepcopy(sym)


def pins_of(sym: list) -> list[dict]:
    out = []
    for sub in find_all(sym, "symbol"):
        for p in find_all(sub, "pin"):
            at = find(p, "at")
            hidden = any(isinstance(i, list) and i[0] == "hide" and i[1] == "yes" for i in p) or "hide" in p
            out.append({
                "type": p[1],
                "x": float(at[1]), "y": float(at[2]), "rot": int(float(at[3])),
                "name": str(find(p, "name")[1]),
                "number": str(find(p, "number")[1]),
                "hidden": hidden,
            })
    return out


# --------------------------------------------------------------------------
# Construcción del esquemático
# --------------------------------------------------------------------------
def uid(*parts) -> Q:
    return Q(str(uuid.uuid5(NS, "/".join(map(str, parts)))))


def snap(v: float) -> float:
    return round(v / GRID) * GRID


def font(size=1.27, bold=False):
    f = ["font", ["size", size, size]]
    if bold:
        f.append(["bold", "yes"])
    return f


OUTWARD = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}  # coordenadas de esquemático (y hacia abajo)


class Sheet:
    def __init__(self):
        self.root_uuid = uid("root")
        self.lib_symbols: dict[str, list] = {}
        self.items: list = []
        self.pwr_count = 0
        self.flag_count = 0

    # -- símbolos ---------------------------------------------------------
    def _lib(self, lib_id: str) -> list:
        if lib_id not in self.lib_symbols:
            lib, name = lib_id.split(":")
            sym = load_symbol(lib, name)
            sym[1] = Q(lib_id)
            self.lib_symbols[lib_id] = sym
        return self.lib_symbols[lib_id]

    def place(self, lib_id, ref, value, x, y, rot=0, footprint=None, extra=None, in_bom=True):
        x, y = snap(x), snap(y)
        extra = {**(extra or {}), **PIEZAS.get(ref, {})}
        sym = self._lib(lib_id)
        node = ["symbol", ["lib_id", Q(lib_id)], ["at", x, y, rot], ["unit", 1], ["body_style", 1],
                ["exclude_from_sim", "no"], ["in_bom", "yes" if in_bom else "no"], ["on_board", "yes"],
                ["in_pos_files", "yes" if in_bom else "no"], ["dnp", "no"], ["uuid", uid("sym", ref)]]
        props = {p[1]: p for p in find_all(sym, "property")}
        override = {"Reference": ref, "Value": value}
        if footprint is not None:
            override["Footprint"] = footprint
        names = list(props) + [k for k in (extra or {}) if k not in props]
        for name in names:
            src = props.get(name)
            val = override.get(name, (extra or {}).get(name, src[2] if src else ""))
            if src is not None:
                at = find(src, "at")
                eff = copy.deepcopy(find(src, "effects")) or ["effects", font()]
                hide = find(src, "hide")
                px, py = x + float(at[1]), y - float(at[2])
                prot = int(float(at[3])) if len(at) > 3 else 0
            else:
                eff, hide, px, py, prot = ["effects", font()], ["hide", "yes"], x, y, 0
            prop = ["property", Q(name), Q(str(val)), ["at", px, py, prot]]
            if hide is not None:
                prop.append(hide)
            prop += [["show_name", "no"], ["do_not_autoplace", "no"], eff]
            node.append(prop)
        pins = pins_of(sym)
        for num in dict.fromkeys(p["number"] for p in pins):
            node.append(["pin", Q(num), ["uuid", uid("pin", ref, num)]])
        node.append(["instances", ["project", Q(PROJECT),
                     ["path", Q("/" + self.root_uuid), ["reference", Q(ref)], ["unit", 1]]]])
        self.items.append(node)
        return x, y, pins

    def part(self, lib_id, ref, value, x, y, nets: dict, footprint=None, extra=None, stub=STUB, ties=(), in_bom=True):
        """Coloca un símbolo y conecta cada pin a su red; los pines sin red quedan como no conectados.

        `ties`: pares (pin_a, pin_b) que se unen con un cable directo; pin_a no lleva etiqueta propia.
        """
        x, y, pins = self.place(lib_id, ref, value, x, y, footprint=footprint, extra=extra, in_bom=in_bom)
        end = {}
        for p in pins:
            end.setdefault(p["number"], (snap_pin(x + p["x"]), snap_pin(y - p["y"])))
            end.setdefault(p["name"], end[p["number"]])
        done = set()
        for a, b in ties:
            (ax, ay), (bx, by) = end[a], end[b]
            self.items.append(["wire", ["pts", ["xy", ax, ay], ["xy", bx, by]],
                               ["stroke", ["width", 0], ["type", "default"]], ["uuid", uid("tie", ref, a, b)]])
            done.add((ax, ay))
        for p in pins:
            ex, ey = snap_pin(x + p["x"]), snap_pin(y - p["y"])
            if (ex, ey) in done:
                continue
            net = nets.get(p["number"], nets.get(p["name"]))
            if net is None:
                if p["hidden"] or p["type"] == "no_connect":
                    continue
                self.items.append(["no_connect", ["at", ex, ey], ["uuid", uid("nc", ref, p["number"])]])
                done.add((ex, ey))
                continue
            done.add((ex, ey))
            dx, dy = OUTWARD[p["rot"]]
            sx, sy = ex + dx * stub, ey + dy * stub
            self.items.append(["wire", ["pts", ["xy", ex, ey], ["xy", sx, sy]],
                               ["stroke", ["width", 0], ["type", "default"]], ["uuid", uid("w", ref, p["number"])]])
            if net in POWER_NETS:
                self.power(net, sx, sy, (dx, dy), tag=f"{ref}.{p['number']}")
            else:
                self.label(net, sx, sy, (dx, dy), tag=f"{ref}.{p['number']}")
        missing = set(nets) - {p["number"] for p in pins} - {p["name"] for p in pins}
        if missing:
            sys.exit(f"{ref}: pines inexistentes en {lib_id}: {missing}")

    def power(self, net, x, y, d, tag):
        self.pwr_count += 1
        ref = f"#PWR{self.pwr_count:03d}"
        if net == "GND":
            rot = {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[d]
        else:
            rot = {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[d]
        self._place_raw(f"power:{net}", ref, net, x, y, rot)

    def flag(self, x, y):
        self.flag_count += 1
        self._place_raw("power:PWR_FLAG", f"#FLG{self.flag_count:02d}", "PWR_FLAG", x, y, 0)

    def _place_raw(self, lib_id, ref, value, x, y, rot):
        sym = self._lib(lib_id)
        node = ["symbol", ["lib_id", Q(lib_id)], ["at", x, y, rot], ["unit", 1], ["body_style", 1],
                ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["in_pos_files", "yes"],
                ["dnp", "no"], ["uuid", uid("sym", ref)]]
        for src in find_all(sym, "property"):
            at = find(src, "at")
            val = {"Reference": ref, "Value": value}.get(src[1], src[2])
            prop = ["property", Q(src[1]), Q(str(val)), ["at", x + float(at[1]), y - float(at[2]), 0]]
            if find(src, "hide") is not None:
                prop.append(["hide", "yes"])
            prop += [["show_name", "no"], ["do_not_autoplace", "no"], copy.deepcopy(find(src, "effects"))]
            node.append(prop)
        for p in pins_of(sym):
            node.append(["pin", Q(p["number"]), ["uuid", uid("pin", ref, p["number"])]])
        node.append(["instances", ["project", Q(PROJECT),
                     ["path", Q("/" + self.root_uuid), ["reference", Q(ref)], ["unit", 1]]]])
        self.items.append(node)

    def label(self, net, x, y, d, tag):
        angle, just = {(1, 0): (0, "left"), (-1, 0): (180, "right"), (0, -1): (90, "left"), (0, 1): (270, "right")}[d]
        self.items.append(["label", Q(net), ["at", x, y, angle],
                           ["effects", font(), ["justify", just, "bottom"]], ["uuid", uid("lbl", tag)]])

    # -- gráficos ---------------------------------------------------------
    def box(self, x1, y1, x2, y2, title, color=None):
        stroke = ["stroke", ["width", 0.3], ["type", "dash"]]
        if color:
            stroke.append(["color", *color, 1])
        self.items.append(["rectangle", ["start", x1, y1], ["end", x2, y2], stroke,
                           ["fill", ["type", "none"]], ["uuid", uid("box", title)]])
        self.text(title, x1 + 2, y1 + 5, size=2.2, bold=True)

    def text(self, s, x, y, size=1.5, bold=False):
        self.items.append(["text", Q(s), ["exclude_from_sim", "no"], ["at", x, y, 0],
                           ["effects", font(size, bold), ["justify", "left", "bottom"]], ["uuid", uid("txt", s)]])

    # -- salida -----------------------------------------------------------
    def write(self, path: Path):
        doc = ["kicad_sch", ["version", "20260101"], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
               ["uuid", Q(self.root_uuid)], ["paper", Q("A2")],
               ["title_block", ["title", Q("PLC_ESP32 V2 - Módulo domótico 120 VAC")], ["date", Q("2026-11-30")],
                ["rev", Q("0.5")], ["company", Q("github.com/jrovz")],
                ["comment", 1, Q("Basado en docs/especificacion_tecnica.md (rev. 5) - D7 a D13 aplicadas; R15 en la entrada S1")],
                ["comment", 2, Q("Borrador generado por scripts/gen_schematic.py - valores marcados con (!) por verificar")]],
               ["lib_symbols", *self.lib_symbols.values()], *self.items,
               ["sheet_instances", ["path", Q("/"), ["page", Q("1")]]], ["embedded_fonts", "no"]]
        path.write_text(dump(doc) + "\n", encoding="utf-8")


def snap_pin(v: float) -> float:
    return round(v / 1.27) * 1.27


# --------------------------------------------------------------------------
# Circuito (ver especificación §5 y §6)
# --------------------------------------------------------------------------
FP_R0603 = "Resistor_SMD:R_0603_1608Metric_Pad0.98x0.95mm_HandSolder"
FP_R1206 = "Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric_Pad1.08x0.95mm_HandSolder"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"
FP_C1206 = "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"
FP_TP = "TestPoint:TestPoint_Pad_D1.5mm"


def build() -> Sheet:
    s = Sheet()
    HV = (200, 0, 0)

    # ---------------- Bloque 1: entrada de red y fuente (HV) -------------
    s.box(15, 20, 205, 110, "1. ENTRADA DE RED 120 VAC Y FUENTE AISLADA  —  ALTA TENSIÓN", HV)
    s.text("(!) Todo lo de este recuadro está a potencial de red. Distancia de aislamiento ≥ 6 mm hacia la zona de baja tensión.", 20, 33)
    s.part("Connector:Screw_Terminal_01x04", "J1", "Bornera N/L_OUT/L/S1", 45, 65,
           {"1": "N", "2": "L_OUT", "3": "L", "4": "S1"},
           footprint="plc_esp32_v2:TerminalBlock_DORABO_DB302-5.0-4P_1x04_P5.00mm_Horizontal",
           extra={"Nota": "1=N 2=L_OUT (a la carga) 3=L 4=S1 (retorno del interruptor de pared). Paso 5,0 mm; entradas de cable hacia el borde inferior. Pelar 6-7 mm, par 0,5 N·m"})
    s.part("Device:Fuse", "F1", "T500mA 250VAC", 80, 65, {"1": "L_F", "2": "L"},
           footprint="plc_esp32_v2:Fuse_Littelfuse_443_Nano2_250V",
           extra={"MPN": "Littelfuse 37205000411 (TR5 T500mA) (!) verificar"})
    s.part("Device:Varistor", "RV1", "150VAC 07D241K", 105, 65, {"1": "L_F", "2": "N"},
           footprint="Varistor:RV_Disc_D7mm_W3.4mm_P5mm",
           extra={"Nota": "150 VAC solo para red de 120 V. Para 230 V usar 275 VAC (07D431K)"})
    s.part("Converter_ACDC:HLK-PM01", "PS1", "HLK-PM01 5V 0.6A", 145, 65,
           {"1": "L_F", "2": "N", "3": "GND", "4": "+5V"}, extra={"MPN": "Hi-Link HLK-PM01"})
    s.part("Device:C", "C6", "22u 10V", 185, 65, {"1": "+5V", "2": "GND"}, footprint=FP_C0805)
    # Las entradas AC del módulo son power_in: PWR_FLAG indica que L_F y N vienen de la red
    s.text("PWR_FLAG: L_F y N se alimentan desde la red (para el ERC)", 20, 100, size=1.27)
    s._lib("power:PWR_FLAG")
    for i, net in enumerate(["L_F", "N"]):
        fx, fy = snap(120 + i * 15), snap(95)
        s.flag(fx, fy)
        s.items.append(["wire", ["pts", ["xy", fx, fy], ["xy", fx, fy + STUB]],
                        ["stroke", ["width", 0], ["type", "default"]], ["uuid", uid("wflag", net)]])
        s.label(net, fx, fy + STUB, (0, 1), tag=f"flag.{net}")

    # ---------------- Bloque 2: salida de relé ---------------------------
    s.box(15, 120, 205, 200, "2. SALIDA DE RELÉ (5 A @ 120 VAC)", HV)
    s.text("Contactos 13-14 en zona HV; bobina A1-A2 en zona de baja tensión (aislamiento del propio relé)", 20, 133)
    s.part("Relay:G5NB", "K1", "G5NB-1A-E 5VDC", 45, 165,
           {"13": "L", "14": "L_OUT", "A1": "+5V", "A2": "RELAY_COIL"},
           extra={"MPN": "Omron G5NB-1A-E DC5"})
    s.part("Diode:1N4148W", "D1", "1N4148W", 85, 165, {"K": "+5V", "A": "RELAY_COIL"})
    s.part("Transistor_FET:AO3400A", "Q1", "AO3400A", 120, 165,
           {"G": "Q1_G", "S": "GND", "D": "RELAY_COIL"}, extra={"MPN": "AOS AO3400A"})
    s.part("Device:R", "R6", "100", 150, 165, {"1": "RELAY_DRV", "2": "Q1_G"}, footprint=FP_R0603)
    s.part("Device:R", "R5", "100k", 175, 165, {"1": "Q1_G", "2": "GND"}, footprint=FP_R0603)
    s.text("R5 mantiene el relé apagado mientras el ESP32 arranca", 140, 190, size=1.27)

    # ---------------- Bloque 3: entrada de interruptor S1 ----------------
    s.box(15, 210, 205, 285, "3. ENTRADA DEL INTERRUPTOR DE PARED (S1)", HV)
    s.text("R1-R3: 3 x 39k 1206 en serie -> ~1,0 mA a 120 V, 41 mW c/u. (!) simular a 100 V y 140 V", 20, 223)
    s.part("Device:R", "R1", "39k 1206", 35, 250, {"1": "S1", "2": "S1_A"}, footprint=FP_R1206)
    s.part("Device:R", "R2", "39k 1206", 55, 250, {"1": "S1_A", "2": "S1_B"}, footprint=FP_R1206)
    s.part("Device:R", "R3", "39k 1206", 75, 250, {"1": "S1_B", "2": "OPTO_A"}, footprint=FP_R1206)
    s.part("Isolator:LTV-814", "U3", "LTV-814S", 115, 250, {"1": "OPTO_A", "2": "N", "3": "GND", "4": "SW_IN"},
           footprint="Package_DIP:SMDIP-4_W9.53mm_Clearance8mm",
           extra={"Nota": "Opción S = SMD gull-wing estándar de 0,3\" (10,16 mm de punta a punta); no existe versión SMD ancha. La huella Clearance8mm deja 8 mm entre pads de los dos lados. Cara inferior, sobre la ranura de la barrera",
                  "MPN": "Lite-On LTV-814S-TA1-A-G (rango A: CTR 50-150 % a ±1 mA)"})
    # rev. 5: desvía la fuga capacitiva del cable de S1 (ver tools/spice). En el .kicad_sch se añadió a mano.
    s.part("Device:R", "R15", "4k7", 91.44, 250, {"1": "OPTO_A", "2": "N"}, footprint=FP_R0603)
    s.part("Device:R", "R4", "47k", 155, 250, {"1": "+3V3", "2": "SW_IN"}, footprint=FP_R0603)
    s.part("Device:C", "C5", "1u", 180, 250, {"1": "SW_IN", "2": "GND"}, footprint=FP_C0603)
    s.text("Lado LED (pines 1-2) en HV, fototransistor (3-4) en baja tensión", 95, 275, size=1.27)

    # ---------------- Bloque 4: regulación 3V3 ---------------------------
    s.box(215, 20, 405, 110, "4. REGULACIÓN 5 V -> 3,3 V (AP7361C-33E)")
    s.part("Device:C", "C1", "10u 10V", 235, 65, {"1": "+5V", "2": "GND"}, footprint=FP_C0805)
    s.part("Regulator_Linear:AP7361C-33E", "U2", "AP7361C-33E", 270, 65,
           {"VI": "+5V", "GND": "GND", "VO": "+3V3"}, stub=5.08,
           extra={"MPN": "Diodes AP7361C-33E-13 (sufijo E = SOT223: 1=IN 2=GND 3=OUT; NO usar ER, pinout invertido)",
                  "Nota": "D7: SOT-223, pestaña = GND para disipar en el plano. Sustituye al AP2112K (SOT-23-5)"})
    s.text("D7: LDO 1 A en SOT-223 (pestaña a GND) por disipación térmica", 245, 95, size=1.27)
    s.part("Device:C", "C2", "10u 10V", 305, 65, {"1": "+3V3", "2": "GND"}, footprint=FP_C0805)
    s.part("Device:C", "C3", "22u 10V X5R", 325, 65, {"1": "+3V3", "2": "GND"}, footprint=FP_C1206)
    s.part("Device:C", "C8", "22u 10V X5R", 345, 65, {"1": "+3V3", "2": "GND"}, footprint=FP_C1206)
    s.part("Device:C", "C4", "100n", 365, 65, {"1": "+3V3", "2": "GND"}, footprint=FP_C0603)
    s.text("D8: C3 + C8 (2 x 22u 1206) + C4 junto al pin 3V3 del módulo (picos de RF ~350 mA)", 290, 95, size=1.27)

    # ---------------- Bloque 5: ESP32-C6 ---------------------------------
    s.box(215, 120, 405, 252, "5. MICROCONTROLADOR ESP32-C6-MINI-1")
    s.text("GPIO4, 5, 8, 9, 15 son pines de arranque/JTAG: no usar como E/S. (!) validar contra datasheet", 220, 133)
    s.part("RF_Module:ESP32-C6-MINI-1", "U1", "ESP32-C6-MINI-1", 310, 195,
           {"3V3": "+3V3", "1": "GND", "EN": "EN",
            "IO2": "RELAY_DRV", "IO3": "SW_IN", "IO22": "LED_STATUS",
            "IO9": "BOOT", "IO8": "IO8_STRAP",
            "IO12": "USB_DM", "IO13": "USB_DP", "TXD0": "U0TXD", "RXD0": "U0RXD",
            "IO6": "I2C_SDA", "IO7": "I2C_SCL", "IO14": "TAPA_BTN", "IO18": "TAPA_LED"},
           extra={"MPN": "ESP32-C6-MINI-1-N4"})
    # Reset (EN)
    s.part("Device:R", "R7", "10k", 235, 150, {"1": "+3V3", "2": "EN"}, footprint=FP_R0603)
    s.part("Device:C", "C7", "1u", 250, 150, {"1": "EN", "2": "GND"}, footprint=FP_C0603)
    # Strapping
    s.part("Device:R", "R9", "10k", 235, 230, {"1": "+3V3", "2": "BOOT"}, footprint=FP_R0603)
    s.part("Switch:SW_Push", "SW1", "BOOT", 255, 240, {"1": "BOOT", "2": "GND"},
           footprint="Button_Switch_SMD:SW_SPST_PTS810")
    s.part("Device:R", "R10", "10k", 280, 230, {"1": "+3V3", "2": "IO8_STRAP"}, footprint=FP_R0603)
    s.text("R9: BOOT en alto (arranque normal). R10: GPIO8 en alto, requerido para el modo descarga", 220, 250, size=1.27)
    # LED de estado
    s.part("Device:R", "R8", "1k", 372, 222, {"1": "LED_STATUS", "2": "LED_A"}, footprint=FP_R0603)
    s.part("Device:LED", "LED1", "Verde", 388, 238, {"1": "GND", "2": "LED_A"},
           footprint="LED_SMD:LED_0603_1608Metric_Pad1.05x0.95mm_HandSolder")
    # Pads de depuración (UART y alimentaciones); la programación se hace por el USB-C (bloque 6)
    s.text("Pads de depuración (UART, EN, BOOT, rieles)", 338, 141, size=1.27)
    tps = [("TP1", "+5V"), ("TP2", "GND"), ("TP3", "+3V3"),
           ("TP6", "U0TXD"), ("TP7", "U0RXD"), ("TP8", "EN"), ("TP9", "BOOT")]
    for i, (ref, net) in enumerate(tps):
        s.part("Connector:TestPoint", ref, net, 345 + (i % 4) * 14, 150 + (i // 4) * 22, {"1": net}, footprint=FP_TP,
               in_bom=False)   # pads de cobre: no se compran

    # ---------------- Bloque 6: USB-C de programación y depuración -------
    s.box(215, 300, 405, 395, "6. USB-C VERTICAL: PROGRAMACIÓN Y DEPURACIÓN (USB-SERIAL-JTAG)")
    s.text("Lado de baja tensión (MBTS, aislado de la red por PS1). Prototipo: programar con la red desconectada", 220, 313)
    usb = {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "S1": "GND",
           "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
           "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM"}
    s.part("plc_esp32_v2:USB4120-03-C", "J2", "USB4120-03-C", 255, 352, usb,
           footprint="plc_esp32_v2:USB_C_Receptacle_GCT_USB4120-03-C_Vertical",
           extra={"MPN": "GCT USB4120-03-C"})
    s.part("Device:R", "R11", "5k1", 295, 345, {"1": "CC1", "2": "GND"}, footprint=FP_R0603)
    s.part("Device:R", "R12", "5k1", 310, 345, {"1": "CC2", "2": "GND"}, footprint=FP_R0603)
    s.text("R11/R12: 5,1 k a GND en CC1/CC2 (dispositivo USB-C: el cargador entrega VBUS)", 285, 372, size=1.27)
    s.part("Power_Protection:USBLC6-2SC6", "U4", "USBLC6-2SC6", 345, 350,
           {"1": "USB_DP", "6": "USB_DP", "3": "USB_DM", "4": "USB_DM", "5": "VBUS", "2": "GND"},
           extra={"MPN": "ST USBLC6-2SC6"})
    s.part("Diode:MBR0530", "D2", "MBR0530", 385, 345, {"K": "+5V", "A": "VBUS"}, extra={"MPN": "onsemi MBR0530T1G"})
    s.text("D2: evita que +5V de PS1 retroalimente al PC y que VBUS alimente la fuente", 345, 380, size=1.27)

    # ---------------- Bloque 7: mecánica ---------------------------------
    s.box(15, 300, 205, 395, "7. MECÁNICA: AGUJEROS DE MONTAJE M3 (CAJA 2x4)")
    for i, ref in enumerate(["H1", "H2", "H3", "H4"]):
        s.part("Mechanical:MountingHole", ref, "M3", 40 + i * 40, 345, {},
               footprint="MountingHole:MountingHole_3.2mm_M3", in_bom=False)
    s.text("NPTH, sin cobre. Lado de red (H3, H4): >= 3 mm de cobre HV al borde del agujero (aislamiento básico); se recomiendan tornillos de nailon", 20, 375, size=1.27)

    # ---------------- Bloque 8: interfaz de la tapa (OLED + táctil + LED) --
    s.box(415, 20, 580, 200, "8. INTERFAZ DE TAPA: OLED I2C, BOTÓN TÁCTIL Y LED (D13)")
    s.text("Solo baja tensión (MBTS). Tapa aislante obligatoria; cable con funda de 300 V lejos de J1/K1", 420, 33, size=1.27)
    s.part("Connector_Generic_MountingPin:Conn_01x06_MountingPin", "J3", "TAPA", 545, 110,
           {"1": "+3V3", "2": "GND", "3": "I2C_SDA", "4": "I2C_SCL", "5": "TAPA_BTN", "6": "TAPA_LED",
            "MP": "GND"},
           footprint="Connector_JST:JST_SH_BM06B-SRSS-TB_1x06-1MP_P1.00mm_Vertical",
           extra={"MPN": "JST BM06B-SRSS-TB"})
    s.text("J3: 1=3V3 2=GND 3=SDA(IO6) 4=SCL(IO7) 5=BTN(IO14) 6=LED(IO18)", 500, 140, size=1.27)
    s.part("Device:R", "R13", "4k7", 440, 70, {"1": "+3V3", "2": "I2C_SDA"}, footprint=FP_R0603)
    s.part("Device:R", "R14", "4k7", 455, 70, {"1": "+3V3", "2": "I2C_SCL"}, footprint=FP_R0603)
    s.text("R13/R14: pull-up I2C 4,7 k (bus a 100 kHz por la capacidad de U5; 2,2 k si se quiere 400 kHz)", 425, 95, size=1.27)
    s.part("Power_Protection:ESDA6V1-5SC6", "U5", "ESDA6V1-5SC6", 470, 150,
           {"1": "I2C_SDA", "3": "I2C_SCL", "4": "TAPA_BTN", "5": "TAPA_LED", "6": "+3V3", "2": "GND"},
           extra={"MPN": "ST ESDA6V1-5SC6"})
    s.part("Device:C", "C9", "100n", 440, 150, {"1": "+3V3", "2": "GND"}, footprint=FP_C0603)
    s.text("U5: TVS en las 5 líneas que salen a la tapa (superficie que se toca)", 425, 185, size=1.27)

    return s


def write_project():
    pro = OUT_DIR / f"{PROJECT}.kicad_pro"
    if not pro.exists():
        pro.write_text(json.dumps({"meta": {"filename": pro.name, "version": 3}}, indent=2) + "\n")


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sheet = build()
    out = OUT_DIR / f"{PROJECT}.kicad_sch"
    sheet.write(out)
    write_project()
    print(f"Escrito {out} ({len(sheet.items)} elementos, {len(sheet.lib_symbols)} símbolos de librería)")
