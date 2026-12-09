#!/usr/bin/env python3
"""Construcción de la PCB de PLC_ESP32 V2 con la API pcbnew de KiCad 10.

Se ejecuta con el Python del AppImage de KiCad (trae el módulo pcbnew):

    kicad-10.0.8-x86_64.AppImage python3.11 build_pcb.py place   <netlist.net>
    kicad-10.0.8-x86_64.AppImage python3.11 build_pcb.py hv      # rutas de red (HV) a mano
    kicad-10.0.8-x86_64.AppImage python3.11 build_pcb.py dsn     # exporta a Freerouting
    kicad-10.0.8-x86_64.AppImage python3.11 build_pcb.py ses <archivo.ses>  # importa y rellena planos

Coordenadas en mm, origen en la esquina superior izquierda de la placa
(desplazada OX, OY dentro de la hoja). Zona de red (HV) en la mitad inferior,
baja tensión (LV) en la superior, separadas por una barrera horizontal de 6 mm. Ver docs/informe.
"""
from __future__ import annotations

import glob
import math
import os
import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
BOARD_FILE = PROJ / "plc_esp32_v2.kicad_pcb"
LIBROOT = Path(os.environ.get("KICAD_LIB_ROOT") or glob.glob("/tmp/.mount_kicad*/share/kicad")[0])

OX, OY = 50.0, 50.0          # desplazamiento de la placa en la hoja
W, H = 50.0, 64.5            # caja 2x4": ancho limitado a ~50 mm (rev. 6: 71,5 -> 64,5 mm de largo)
R_CORNER = 2.5              # rev. 6: esquinas redondeadas del contorno
YL = 33.0                    # el cobre LV queda por encima de esta y
YH = 39.0                    # el cobre HV queda por debajo de esta y (6 mm de barrera)
SLOTS = [(24.6, 35.5, 31.6, 36.5),   # ranura bajo K1, entre bobina y contactos (x0, y0, x1, y1)
         (34.5, 35.5, 41.5, 36.5)]   # ranura bajo U3
HOLE_R_HV = 1.6 + 3.0        # agujero M3: 3 mm de cobre HV al borde (aislamiento básico)

# ref: (x, y, rotación, cara)  — posición del origen de la huella
PLACE = {
    # --- mecánica: agujeros M3 en las esquinas ---
    "H1": (3.5, 3.5, 0, "F"), "H2": (W - 3.5, 3.5, 0, "F"),
    "H3": (3.5, H - 3.5, 0, "F"), "H4": (W - 3.5, H - 3.5, 0, "F"),
    # --- alta tensión (abajo), cara superior ---
    "J1":  (25.0, 60.00, 0, "F"),      # rev. 6: DB302 (paso 5,0). 1=N 2=L_OUT 3=L 4=S1; cuerpo enrasado con el borde inferior, fuera de PS1 para que se lean los rótulos
    "RV1": (9.5, 56.80, 0, "F"),       # pin1 L_F, pin2 N
    "PS1": (9.5, 51.00, 90, "F"),      # entradas AC abajo (HV), salidas DC arriba (LV)
    "K1":  (30.5, 30.50, 270, "F"),    # bobina arriba (LV), contactos abajo (HV)
    # --- alta tensión, cara inferior ---
    "F1":  (16.0, 46.50, 0, "B"),     # rev. 6: fusible SMD 443 bajo PS1; pad 1 (L_F) a la izquierda, pad 2 (L) a la derecha
    "R1":  (46.5, 53.60, 90, "B"),     # rev. 6: cadena de S1 junto al borde derecho (J1 ocupa x 23-43)
    "R2":  (46.5, 48.20, 90, "B"),
    "R3":  (46.5, 42.80, 90, "B"),
    "R15": (38.0, 42.90, 180, "B"),    # rev. 5: en paralelo con los LED de U3 (OPTO_A-N), entre sus dos pistas
    # --- cruza la barrera (cara inferior, sobre la ranura) ---
    "U3":  (38.0, 36.00, 90, "B"),
    # --- baja tensión (arriba) ---
    "U1":  (25.0, 5.85, 0, "F"),      # centrado; la antena sobresale por el borde superior
    "C4":  (16.9, 3.0, 90, "F"),
    "C3":  (14.5, 4.5, 90, "F"),
    "C8":  (11.9, 4.5, 90, "F"),
    "R7":  (11.0, 8.6, 0, "F"),
    "C7":  (14.6, 8.6, 0, "F"),
    "R4":  (11.0, 10.6, 0, "F"),
    "C5":  (14.6, 10.6, 0, "F"),
    "SW1": (37.5, 8.6, 0, "F"),
    "R8":  (35.0, 3.6, 0, "F"),
    "LED1": (39.0, 3.6, 180, "F"),
    "R9":  (34.0, 13.2, 0, "F"),
    "R10": (34.0, 15.2, 0, "F"),
    "Q1":  (27.0, 24.50, 0, "F"),
    "D1":  (28.2, 27.60, 180, "F"),
    "R6":  (30.5, 21.00, 0, "F"),
    "R5":  (30.5, 23.00, 0, "F"),
    "J2":  (41.0, 17.0, 0, "F"),      # USB-C vertical
    "U4":  (41.0, 24.0, 0, "F"),
    "R11": (46.6, 14.9, 90, "F"),
    "R12": (46.6, 19.6, 90, "F"),
    "D2":  (46.8, 27.5, 90, "F"),
    # --- interfaz de la tapa (rev. 4, D13): conector arriba, protección abajo ---
    "J3":  (27.0, 14.9, 0, "F"),      # JST-SH 6 vías vertical, bajo los pines IO6/7/14/18 de U1
    "U5":  (27.0, 15.0, 0, "B"),      # ESDA6V1-5SC6 justo bajo J3
    "R13": (22.5, 13.4, 0, "B"),
    "R14": (22.5, 15.4, 0, "B"),
    "C9":  (31.0, 15.0, 90, "B"),
    # --- baja tensión, cara inferior (bajo la mitad DC de PS1) ---
    "U2":  (13.0, 25.50, 0, "B"),
    "C1":  (13.0, 30.80, 0, "B"),
    "C2":  (17.5, 30.80, 0, "B"),
    "C6":  (20.0, 25.50, 90, "B"),
    "TP1": (2.5, 25.50, 0, "B"),
    "TP2": (5.5, 25.50, 0, "B"),
    "TP3": (2.5, 28.50, 0, "B"),
    "TP6": (5.5, 28.50, 0, "B"),
    "TP7": (2.5, 31.50, 0, "B"),
    "TP8": (5.5, 31.50, 0, "B"),
    "TP9": (8.5, 31.50, 0, "B"),
}

HV_LOAD = {"L", "L_OUT"}
HV_PWR = {"N", "L_F"}
HV_SIG = {"S1", "S1_A", "S1_B", "OPTO_A"}
HV_NETS = HV_LOAD | HV_PWR | HV_SIG


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def unpt(p):
    return round(pcbnew.ToMM(p.x) - OX, 3), round(pcbnew.ToMM(p.y) - OY, 3)


# --------------------------------------------------------------------------
# netlist (s-expressions de kicad-cli)
# --------------------------------------------------------------------------
def sexpr(text):
    pos = 0
    n = len(text)

    def expr():
        nonlocal pos
        while text[pos] in " \t\r\n":
            pos += 1
        if text[pos] == "(":
            pos += 1
            out = []
            while True:
                while text[pos] in " \t\r\n":
                    pos += 1
                if text[pos] == ")":
                    pos += 1
                    return out
                out.append(expr())
        if text[pos] == '"':
            pos += 1
            s = []
            while text[pos] != '"':
                if text[pos] == "\\":
                    pos += 1
                s.append(text[pos])
                pos += 1
            pos += 1
            return "".join(s)
        st = pos
        while pos < n and text[pos] not in " \t\r\n()":
            pos += 1
        return text[st:pos]

    return expr()


def child(node, key):
    return next((c for c in node if isinstance(c, list) and c and c[0] == key), None)


def read_netlist(path):
    root = sexpr(Path(path).read_text(encoding="utf-8"))
    comps = {}
    for c in child(root, "components")[1:]:
        ref = child(c, "ref")[1]
        ts = child(c, "tstamps")
        flds = child(c, "fields")
        fields = {child(f, "name")[1]: (f[2] if len(f) > 2 else "") for f in (flds[1:] if flds else [])}
        comps[ref] = {"value": child(c, "value")[1], "footprint": child(c, "footprint")[1],
                      "uuid": ts[1] if ts else None, "fields": fields}
    nets = {}
    for nt in child(root, "nets")[1:]:
        name = child(nt, "name")[1]
        for nd in nt:
            if isinstance(nd, list) and nd[0] == "node":
                nets.setdefault(name, []).append((child(nd, "ref")[1], child(nd, "pin")[1]))
    return comps, nets


# --------------------------------------------------------------------------
# etapa 1: colocación
# --------------------------------------------------------------------------
def add_edge_rect(board, x0, y0, x1, y1, width=0.1, radius=0.0):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(pt(x0, y0))
    s.SetEnd(pt(x1, y1))
    if radius:
        s.SetCornerRadius(mm(radius))
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetWidth(mm(width))
    board.Add(s)


def trim_courtyard(fp, x0, y0, x1, y1):
    """Reemplaza el courtyard de la huella (coordenadas locales) por un rectángulo."""
    for item in list(fp.GraphicalItems()):
        if item.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            fp.Remove(item)
    r = pcbnew.PCB_SHAPE(fp)
    r.SetShape(pcbnew.SHAPE_T_RECT)
    r.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0)))
    r.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    r.SetLayer(pcbnew.F_CrtYd)
    r.SetWidth(mm(0.05))
    fp.Add(r)


def stage_place(netlist):
    comps, nets = read_netlist(netlist)
    board = pcbnew.NewBoard(str(BOARD_FILE))
    netobj = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netobj[name] = ni
    pin_net = {(r, p): n for n, nodes in nets.items() for r, p in nodes}

    for ref, c in sorted(comps.items()):
        lib, name = c["footprint"].split(":")
        libdir = PROJ / "lib" / f"{lib}.pretty" if lib == "plc_esp32_v2" else LIBROOT / "footprints" / f"{lib}.pretty"
        fp = pcbnew.FootprintLoad(str(libdir), name)
        if fp is None:
            sys.exit(f"No se pudo cargar {c['footprint']}")
        fp.SetParent(board)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        if c["uuid"]:
            fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        for fname, fval in c["fields"].items():      # como "Actualizar PCB desde el esquemático"
            if fname in ("Footprint", "Reference", "Value"):
                continue
            if fname == "ki_fp_filters":            # KiCad lo guarda como filtros de huella
                fp.SetFilters(fval)
                continue
            existed = fp.HasField(fname)
            fp.SetField(fname, fval)
            if not existed:
                fp.GetField(fname).SetVisible(False)
        if ref == "U1":
            # el courtyard de librería incluye 15 mm libres alrededor de la antena;
            # la antena sobresale del borde, así que se deja solo el cuerpo del módulo
            trim_courtyard(fp, -6.85, -11.3, 6.85, 5.9)
        board.Add(fp)
        x, y, rot, side = PLACE.get(ref, (W + 10, 5 + 4 * len(board.GetFootprints()), 0, "F"))
        fp.SetPosition(pt(x, y))
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            n = pin_net.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netobj[n])

    # contorno y ranura de aislamiento
    add_edge_rect(board, 0, 0, W, H, radius=R_CORNER)
    for x0, y0, x1, y1 in SLOTS:                         # ranuras de aislamiento sobre la barrera
        add_edge_rect(board, x0, y0, x1, y1)

    esp32_3d(board)
    silkscreen(board)
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    report(board)


# --------------------------------------------------------------------------
# modelo 3D del ESP32-C6-MINI-1 (no viene en la librería de KiCad 10)
# --------------------------------------------------------------------------
WRL = PROJ / "3d" / "ESP32-C6-MINI-1.wrl"


def write_esp32_wrl():
    """Modelo VRML simplificado del módulo: PCB base, blindaje metálico y zona de antena.

    Dimensiones de la hoja de datos de Espressif: 13,2 x 16,6 x 2,4 mm (cuerpo de la
    huella: x ±6,65, y -11,05..5,65). Las unidades VRML de KiCad son de 0,1 pulgadas.
    """
    u = 1 / 2.54

    def box(cx, cy, cz, sx, sy, sz, rgb, shin=0.2):
        # coordenadas de modelo: x a la derecha, y hacia arriba (= -y de la huella), z hacia afuera
        r, g, b = rgb
        return (f"Transform {{ translation {cx*u:.4f} {-cy*u:.4f} {cz*u:.4f} children [ Shape {{\n"
                f"  appearance Appearance {{ material Material {{ diffuseColor {r} {g} {b} "
                f"specularColor 0.5 0.5 0.5 shininess {shin} }} }}\n"
                f"  geometry Box {{ size {sx*u:.4f} {sy*u:.4f} {sz*u:.4f} }} }} ] }}\n")

    pcb_t, can_h = 0.8, 1.6
    parts = [
        box(0, -2.7, pcb_t / 2, 13.3, 16.7, pcb_t, (0.10, 0.25, 0.55)),               # PCB del módulo
        box(0, 0.05, pcb_t + can_h / 2, 12.6, 11.0, can_h, (0.78, 0.78, 0.80), 0.8),   # blindaje (zona sin antena)
        box(0, -8.3, pcb_t + 0.02, 11.5, 4.6, 0.04, (0.85, 0.65, 0.20), 0.6),          # pista de la antena
        box(-4.5, 4.0, pcb_t + can_h + 0.01, 1.2, 1.2, 0.02, (0.2, 0.2, 0.2)),         # marca del pin 1
    ]
    WRL.parent.mkdir(exist_ok=True)
    WRL.write_text("#VRML V2.0 utf8\n# ESP32-C6-MINI-1 simplificado (PLC_ESP32 V2)\n" + "".join(parts))


def esp32_3d(board):
    write_esp32_wrl()
    fp = board.FindFootprintByReference("U1")
    models = fp.Models()
    models.clear()
    m = pcbnew.FP_3DMODEL()
    m.m_Filename = "${KIPRJMOD}/3d/ESP32-C6-MINI-1.wrl"
    models.push_back(m)


# --------------------------------------------------------------------------
# serigrafía
# --------------------------------------------------------------------------
def add_text(board, text, x, y, size=1.0, layer=pcbnew.F_SilkS, bold=False, rot=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pt(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * (0.2 if bold else 0.15)))
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    if rot:
        t.SetTextAngleDegrees(rot)
    board.Add(t)


def add_line(board, x0, y0, x1, y1, layer=pcbnew.F_SilkS, width=0.15):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pt(x0, y0))
    s.SetEnd(pt(x1, y1))
    s.SetLayer(layer)
    s.SetWidth(mm(width))
    board.Add(s)


QR_DATA = "PLC-ESP32 V2 rev6"     # rev. 6: contenido del QR del bloque de identificación (cara inferior)
REV_TXT = "rev. 6 · 12/26"


def add_rect(board, x0, y0, x1, y1, layer, width=0.15, filled=False):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(pt(x0, y0))
    s.SetEnd(pt(x1, y1))
    s.SetLayer(layer)
    s.SetWidth(mm(0 if filled else width))
    s.SetFilled(filled)
    board.Add(s)


def add_qr(board, data, x0, y0, size=7.5, bottom=True):
    """QR nativo de KiCad 10 (PCB_BARCODE). Se crea en F.SilkS y se voltea a la cara inferior,
    así queda espejado y se lee mirando esa cara. Devuelve el lado en mm."""
    q = pcbnew.PCB_BARCODE(board)
    q.SetKind(pcbnew.BARCODE_T_QR_CODE)
    q.SetErrorCorrection(pcbnew.BARCODE_ECC_T_M)
    q.SetText(data)
    q.SetShowText(False)
    q.SetLayer(pcbnew.F_SilkS)
    q.SetWidth(mm(size))
    q.SetHeight(mm(size))
    q.SetPosition(pt(x0 + size / 2, y0 + size / 2))
    q.AssembleBarcode()
    if bottom:
        q.Flip(q.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    board.Add(q)
    return size


def shock_symbol(board, cx, ytop, side=4.6, layer=pcbnew.F_SilkS):
    """Triángulo de advertencia con rayo (riesgo eléctrico, tipo ISO 7010 W012)."""
    h = side * 0.866
    a, b, c = (cx, ytop), (cx - side / 2, ytop + h), (cx + side / 2, ytop + h)
    for p0, p1 in ((a, b), (b, c), (c, a)):
        add_line(board, *p0, *p1, layer, 0.25)
    bolt = [(cx + 0.35, ytop + 1.25), (cx - 0.45, ytop + 2.55), (cx + 0.35, ytop + 2.55), (cx - 0.35, ytop + 3.65)]
    for p0, p1 in zip(bolt, bolt[1:]):
        add_line(board, *p0, *p1, layer, 0.22)
    add_line(board, cx - 0.35, ytop + 3.65, cx - 0.35, ytop + 3.15, layer, 0.22)   # punta de flecha
    add_line(board, cx - 0.35, ytop + 3.65, cx + 0.05, ytop + 3.3, layer, 0.22)


def silkscreen(board):
    for fp in board.GetFootprints():
        ref = fp.Reference()
        ref.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))     # rev. 6: textos propios 1 mm / 0,15; referencias como rev. 5 (con más no caben)
        ref.SetTextThickness(mm(0.12))
        fp.Value().SetVisible(False)
    # rótulos de la bornera J1 (encima de cada borne; los cables entran por el borde inferior)
    j1 = next(f for f in board.GetFootprints() if f.GetReference() == "J1")
    x1 = unpt(j1.GetPosition())[0]
    for i, name in enumerate(["N", "LOAD", "L", "S1"]):
        add_text(board, name, x1 + 5.0 * i, 54.3, 1.2, bold=True)
    # barrera de aislamiento horizontal (fuera de las ranuras y del cuerpo de PS1)
    yb = (YL + YH) / 2
    for x0, x1_, layers in [(0.6, 23.8, (pcbnew.B_SilkS,)), (32.8, 34.2, (pcbnew.F_SilkS, pcbnew.B_SilkS)),
                            (41.8, W - 0.6, (pcbnew.F_SilkS, pcbnew.B_SilkS))]:
        for ly in layers:
            add_line(board, x0, yb, x1_, yb, ly)
    # bloque de advertencia y características (cara superior, zona de red libre a la derecha de L)
    cx = 43.6
    shock_symbol(board, cx, 37.3)
    for txt, y, size, bold in [("PELIGRO", 42.7, 1.0, True), ("DANGER", 44.2, 1.0, True),
                               ("120 V~ 60 Hz", 46.1, 1.0, False), ("5 A máx.", 47.6, 1.0, False),
                               ("SOLO Cu", 49.1, 1.0, False), ("12-14 AWG", 50.6, 1.0, False),
                               ("pelar 6-7 mm", 52.1, 1.0, False)]:
        add_text(board, txt, cx, y, size, bold=bold)
    # cara inferior: aviso bilingüe junto a la bornera
    add_text(board, "PELIGRO 120 V~", 14.5, 61.0, 1.0, layer=pcbnew.B_SilkS, bold=True)
    add_text(board, "DANGER  MAINS", 14.5, 62.7, 1.0, layer=pcbnew.B_SilkS, bold=True)
    # cara inferior: bloque de identificación (modelo, revisión, n.º de serie a mano, QR)
    q = add_qr(board, QR_DATA, 1.6, 37.2)
    tx = 1.6 + q + 7.2                                  # centro de los textos, a la derecha del QR
    add_text(board, "PLC-ESP32 V2", tx, 37.9, 1.0, layer=pcbnew.B_SilkS, bold=True)
    add_text(board, REV_TXT, tx, 39.6, 1.0, layer=pcbnew.B_SilkS)
    add_text(board, "S/N", 1.6 + q + 2.4, 42.2, 1.0, layer=pcbnew.B_SilkS)
    add_rect(board, 1.6 + q + 4.2, 41.3, 23.4, 43.1, pcbnew.B_SilkS)
    # cara inferior, zona LV: autoría del diseño
    add_text(board, "Diseño:", 40.0, 8.6, 1.0, layer=pcbnew.B_SilkS)
    add_text(board, "Ing. Juan Rodríguez", 40.0, 10.3, 1.0, layer=pcbnew.B_SilkS, bold=True)


def _bbox_mm(item):
    bb = item if isinstance(item, pcbnew.BOX2I) else item.GetBoundingBox()
    return (pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))


def _hit(a, b, gap=0.15):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def place_refs(board):
    """Coloca cada referencia en la primera posición libre alrededor de su huella.

    Obstáculos: pads de la misma cara, otras referencias ya colocadas, textos del tablero,
    borde de la placa y ranuras. Si no hay hueco, la referencia pasa a la capa Fab.
    """
    edge = [_bbox_mm(d) for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
    outer = max(edge, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    slots = [b for b in edge if b != outer]
    texts = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
    for d in board.GetDrawings():
        if d.GetLayer() in texts and d.GetClass() == "PCB_TEXT":
            texts[d.GetLayer()].append(_bbox_mm(d))
    pads = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
    gfx = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}   # serigrafía de otras huellas (dueño, bbox)
    for fp in board.GetFootprints():
        for g in fp.GraphicalItems():
            if g.GetLayer() in gfx and g.GetClass() != 'PCB_TEXT':
                gfx[g.GetLayer()].append((fp.GetReference(), _bbox_mm(g)))
        for p in fp.Pads():
            bb = _bbox_mm(p)
            if p.IsOnLayer(pcbnew.F_Cu):
                pads[pcbnew.F_SilkS].append(bb)
            if p.IsOnLayer(pcbnew.B_Cu):
                pads[pcbnew.B_SilkS].append(bb)
    big = {"J1", "K1", "PS1", "U1", "F1", "RV1", "J2", "H1", "H2", "H3", "H4"}
    moved_to_fab = []
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.Reference()
        ref.SetLayer(pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS)
        layer = ref.GetLayer()
        if fp.GetReference() == "U1":            # bajo el módulo está J3 (rev. 4): referencia a su izquierda
            ref.SetPosition(pcbnew.VECTOR2I(mm(OX + 19.3), mm(OY + 13.4)))
        if fp.GetReference() == "J1":            # rev. 6: sobre J1 van los rótulos N/LOAD/L/S1
            ref.SetLayer(pcbnew.F_Fab)
            continue
        if fp.GetReference() in big:
            texts[layer].append(_bbox_mm(ref))
            continue
        body = _bbox_mm(fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).BBox()) \
            if fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).OutlineCount() else _bbox_mm(fp)
        cx, cy = (body[0] + body[2]) / 2, (body[1] + body[3]) / 2
        hw = (body[2] - body[0]) / 2
        cands = [(cx, body[1] - 0.55), (body[0] - 0.2 - 0.9, cy), (cx, body[3] + 0.55), (body[2] + 0.2 + 0.9, cy),
                 (cx - hw, body[1] - 0.55), (cx + hw, body[1] - 0.55), (cx - hw, body[3] + 0.55), (cx + hw, body[3] + 0.55)]
        ref.SetTextAngleDegrees(0)
        done = False
        for x, y in cands:
            ref.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
            bb = _bbox_mm(ref)
            inside = outer[0] + 0.3 <= bb[0] and bb[2] <= outer[2] - 0.3 and outer[1] + 0.3 <= bb[1] and bb[3] <= outer[3] - 0.3
            others = [g for owner, g in gfx[layer] if owner != fp.GetReference()]
            if inside and not any(_hit(bb, o) for o in pads[layer] + texts[layer] + slots + others):
                texts[layer].append(bb)
                done = True
                break
        if not done:
            ref.SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
            ref.SetPosition(pcbnew.VECTOR2I(mm(cx), mm(cy)))
            moved_to_fab.append(fp.GetReference())
    return moved_to_fab


STACKUP = """\t\t(stackup
\t\t\t(layer "F.SilkS" (type "Top Silk Screen") (color "White"))
\t\t\t(layer "F.Paste" (type "Top Solder Paste"))
\t\t\t(layer "F.Mask" (type "Top Solder Mask") (color "Black") (thickness 0.01))
\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))
\t\t\t(layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))
\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (color "Black") (thickness 0.01))
\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))
\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen") (color "White"))
\t\t\t(copper_finish "ENIG")
\t\t\t(dielectric_constraints no)
\t\t)
"""


def set_stackup():
    """rev. 6: máscara negra, serigrafía blanca y acabado ENIG en el stackup (la API SWIG no lo expone)."""
    s = BOARD_FILE.read_text(encoding="utf-8")
    if "(stackup" not in s:
        s = s.replace("\t(setup\n", "\t(setup\n" + STACKUP, 1)
        BOARD_FILE.write_text(s, encoding="utf-8")


def stage_silk():
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    for d in list(board.GetDrawings()):
        if d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) or d.GetClass() == "PCB_BARCODE":
            board.Delete(d)
    # tras board.Delete() la iteración SWIG de huellas deja de ser fiable: guardar y recargar
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    silkscreen(board)
    fab = place_refs(board)
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    set_stackup()
    print("Referencias en capa Fab (sin hueco en serigrafía):", fab)


# --------------------------------------------------------------------------
# etapa 2: pistas de red (HV), trazadas con ancho y separación calculados
# --------------------------------------------------------------------------
def track(board, net, pts, width, layer):
    n = board.FindNet(net)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x0, y0))
        t.SetEnd(pt(x1, y1))
        t.SetWidth(mm(width))
        t.SetLayer(layer)
        t.SetNet(n)
        t.SetLocked(True)
        board.Add(t)


def pad_xy(board, ref, num):
    # FindFootprintByReference devuelve None tras borrar elementos (API SWIG): se busca a mano
    fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
    p = next(p for p in fp.Pads() if p.GetNumber() == num)
    return unpt(p.GetPosition())


HV_ROUTES = [
    # (red, [(ref, pad) | (x, y)], ancho, capa)
    # rev. 6: J1 (DB302, paso 5,0) en y = 60 a la derecha de PS1; F1 SMD bajo PS1 (cara inferior);
    # cadena R1-R3 de S1 junto al borde derecho
    ("/L_OUT", [("J1", "2"), (30.00, 55.00), ("K1", "14")], 3.0, "F"),   # sube recto: lejos del pad N de J1
    ("/L", [("J1", "3"), (35.50, 58.50), (35.50, 42.00), ("K1", "13")], 3.0, "F"),
    ("/L", [("K1", "13"), (23.40, 44.40), ("F1", "2")], 1.0, "B"),          # derivación al fusible (~71 mA)
    ("/L_F", [("RV1", "1"), ("PS1", "1")], 0.8, "F"),
    ("/L_F", [("F1", "1"), (9.50, 48.30), ("PS1", "1")], 0.8, "B"),
    ("/N", [("J1", "1"), ("RV1", "2"), ("PS1", "2")], 0.8, "F"),
    ("/N", [("RV1", "2"), (22.0, 53.50), (30.0, 53.50), (36.73, 46.80), ("U3", "2")], 0.8, "B"),
    ("/S1", [("J1", "4"), (40.00, 57.00), ("R1", "1")], 0.5, "B"),   # lejos de H4
    ("/S1_A", [("R1", "2"), ("R2", "1")], 0.5, "B"),
    ("/S1_B", [("R2", "2"), ("R3", "1")], 0.5, "B"),
    ("/OPTO_A", [("R3", "2"), (44.00, 42.90), ("R15", "1")], 0.5, "B"),
    ("/OPTO_A", [("U3", "1"), (39.27, 42.90)], 0.5, "B"),
    ("/N", [("R15", "2"), (36.73, 42.90)], 0.5, "B"),          # rev. 5: R15 a la pista de U3.2
]


# Masa del USB-C (J2): pines GND -> blindaje -> vía GND fuera del conector. Se trazan antes del
# autorruteo y quedan fijas; sin ellas, las pistas de señal encierran el conector y lo aíslan del plano.
LV_FIXED = [
    # (red, [(ref, pad) | (x, y)], ancho, capa, vía al final)
    ("GND", [("J2", "A1"), (38.6, 14.85)], 0.25, "F", False),
    ("GND", [("J2", "B12"), (38.6, 19.15)], 0.25, "F", False),
    ("GND", [("J2", "A12"), (43.4, 14.85)], 0.25, "F", False),
    ("GND", [("J2", "B1"), (43.4, 19.15)], 0.25, "F", False),
    ("GND", [(38.6, 14.85), (36.0, 14.85)], 0.4, "F", True),
    ("GND", [(38.6, 19.15), (36.0, 19.15)], 0.4, "F", True),
    ("GND", [(43.4, 14.85), (44.8, 13.5)], 0.4, "F", True),
    ("GND", [(43.4, 19.15), (44.8, 20.5)], 0.4, "F", True),
    # GND del filtro de SW_IN (C5.2): vía justo debajo, en el hueco sobre PS1
    ("GND", [("C5", "2"), (15.46, 12.4)], 0.3, "F", True),
    ("GND", [("C7", "2"), ("C5", "2")], 0.3, "F", False),     # GND de C7 (reset) unido al de C5
    # GND de la protección ESD (U4.2), encerrado entre D+ y D-: vía a su izquierda
    ("GND", [("U4", "2"), (38.0, 24.0)], 0.3, "F", True),
    # pad GND de esquina del ESP32 (entre pines sin conexión) hacia una vía fuera del módulo
    ("GND", [("U1", "51"), (31.95, 11.9)], 0.3, "F", True),
    # salida GND de la fuente unida al pad de prueba TP2 (cara inferior)
    ("GND", [("PS1", "3"), ("TP2", "1")], 0.5, "B", False),
    # J3 (tapa) y su ESD U5: GND encerrado entre las señales -> vía bajo el cuerpo de J3
    ("GND", [("U5", "2"), (25.3, 15.0), (24.6, 14.7)], 0.3, "B", True),
    ("GND", [(24.6, 14.7), (25.5, 14.7), ("J3", "2")], 0.3, "F", False),
    ("GND", [(23.2, 13.7), (24.6, 14.7)], 0.3, "F", False),
    ("GND", [(30.8, 13.7), (31.95, 11.9)], 0.3, "F", False),   # MP derecho a la vía GND de U1.51
]


# Remates tras el autorruteo (etapa hvfix), si hicieran falta
POST_FIXED = []


def fixed_via(board, net, x, y, d=0.6, drill=0.3):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pt(x, y))
    v.SetWidth(mm(d))
    v.SetDrill(mm(drill))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(board.FindNet(net))
    v.SetLocked(True)
    board.Add(v)


def stage_hv(with_fixed=True):
    """Traza las pistas HV (y, si with_fixed, la masa fija del USB-C).

    Las coordenadas de pads se resuelven ANTES de borrar nada: tras board.Delete(), la iteración
    de huellas de la API SWIG deja de ser fiable. Tras importar el autorruteo se llama con
    with_fixed=False, porque la masa del USB-C ya vuelve en la sesión y duplicar sus vías chocaría.
    """
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    res = lambda nodes: [pad_xy(board, *n) if isinstance(n[0], str) else n for n in nodes]  # noqa: E731
    hv = [(net, res(nodes), width, side) for net, nodes, width, side in HV_ROUTES]
    fixed = [(net, res(nodes), width, side, v, True) for net, nodes, width, side, v in LV_FIXED + POST_FIXED]
    if not with_fixed:
        # tras importar la sesión: reponer solo los tramos y vías fijas que no hayan vuelto
        def near(p, q, tol=0.02):
            return abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol
        segs = [(unpt(t.GetStart()), unpt(t.GetEnd())) for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
        vias = [unpt(t.GetPosition()) for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
        keep = []
        for net, pts, width, side, via_end, _ in fixed:
            missing = any(not any((near(a, s0) and near(b, s1)) or (near(a, s1) and near(b, s0)) for s0, s1 in segs)
                          for a, b in zip(pts, pts[1:]))
            need_via = via_end and not any(near(pts[-1], v) for v in vias)
            if missing or need_via:
                keep.append((net, pts, width, side, need_via, missing))
        fixed = keep
    hv_names = {"/" + n for n in HV_NETS}
    for t in [t for t in board.GetTracks() if t.GetNetname() in hv_names]:
        board.Delete(t)
    for net, pts, width, side in hv:
        track(board, net, pts, width, pcbnew.F_Cu if side == "F" else pcbnew.B_Cu)
    for net, pts, width, side, via_end, draw in fixed:
        if draw:
            track(board, net, pts, width, pcbnew.F_Cu if side == "F" else pcbnew.B_Cu)
        if via_end:
            fixed_via(board, net, *pts[-1])
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    print("Pistas HV trazadas:", len(hv), "| pistas fijas LV:", len(fixed))


# --------------------------------------------------------------------------
# etapa 3: planos de GND y exportación a Freerouting
# --------------------------------------------------------------------------
def poly_zone(board, pts, layers, net=None, rule_area=False, name=""):
    z = pcbnew.ZONE(board)
    ls = pcbnew.LSET()
    for ly in layers:
        ls.AddLayer(ly)
    z.SetLayerSet(ls)
    if net:
        z.SetNet(board.FindNet(net))
    z.SetZoneName(name)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        o.Append(mm(OX + x), mm(OY + y))
    if rule_area:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
    else:
        z.SetMinThickness(mm(0.25))
        z.SetLocalClearance(mm(0.3))
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.4))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetAssignedPriority(0)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(z)
    return z


GND_OUTLINE = [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, YL - 0.5), (0.5, YL - 0.5)]
HV_KEEPOUT = [(0, YL + 0.3), (W, YL + 0.3), (W, H), (0, H)]


def stage_dsn(dsn):
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    for z in list(board.Zones()):
        board.Delete(z)
    poly_zone(board, GND_OUTLINE, [pcbnew.B_Cu], net="GND", name="GND_B")
    poly_zone(board, GND_OUTLINE, [pcbnew.F_Cu], net="GND", name="GND_F")
    poly_zone(board, HV_KEEPOUT, [pcbnew.F_Cu, pcbnew.B_Cu], rule_area=True, name="HV_KEEPOUT")
    # franja junto al borde: Freerouting no conoce el margen cobre-borde de 0,5 mm
    e = 0.6
    for i, ring in enumerate([[(0, 0), (W, 0), (W, e), (0, e)], [(0, H - e), (W, H - e), (W, H), (0, H)],
                              [(0, 0), (e, 0), (e, H), (0, H)], [(W - e, 0), (W, 0), (W, H), (W - e, H)]]):
        poly_zone(board, ring, [pcbnew.F_Cu, pcbnew.B_Cu], rule_area=True, name=f"FR_EDGE{i}")
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    ok = pcbnew.ExportSpecctraDSN(board, dsn)
    print("DSN exportado:", ok, dsn)


def stage_finish(pitch=2.5, via_d=0.6, via_drill=0.3, margin=0.75):
    """Vías de cosido GND entre ambos planos y conexión sólida del pad GND de U3."""
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    gnd = board.FindNet("GND")
    for fp in board.GetFootprints():
        if fp.GetReference() == "U1":
            # La zona "Antenna" sigue prohibiendo cobre (pistas, vías, rellenos y pads). Solo se
            # permite que la toquen huellas: como la antena sobresale de la placa, en la placa solo
            # queda una franja de 0,25 mm en el borde, que rozan los courtyards de H1/H2.
            for z in fp.Zones():
                if z.GetZoneName() == "Antenna":
                    z.SetDoNotAllowFootprints(False)
        if fp.GetReference() == "U3":
            for p in fp.Pads():
                if p.GetNetname() == "GND":
                    p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    zf = next(z for z in board.Zones() if z.GetZoneName() == "GND_F")
    zb = next(z for z in board.Zones() if z.GetZoneName() == "GND_B")
    ring = [(margin * math.cos(a), margin * math.sin(a)) for a in [i * math.pi / 4 for i in range(8)]] + [(0, 0)]
    holes = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    holes += [p.GetPosition() for f in board.GetFootprints() for p in f.Pads() if p.HasHole()]
    added = 0
    y = 1.5
    while y < YL - 1.0:
        x = 1.5
        while x < W - 1.0:
            here = pt(x, y)
            ok = all((h - here).EuclideanNorm() >= mm(via_d + 0.5) for h in holes) and all(
                zf.HitTestFilledArea(pcbnew.F_Cu, pt(x + dx, y + dy)) and
                zb.HitTestFilledArea(pcbnew.B_Cu, pt(x + dx, y + dy)) for dx, dy in ring)
            if ok:
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pt(x, y))
                v.SetWidth(mm(via_d))
                v.SetDrill(mm(via_drill))
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetNet(gnd)
                board.Add(v)
                holes.append(here)
                added += 1
            x += pitch
        y += pitch
    filler.Fill(board.Zones())
    bridged = bridge_islands(board, filler, via_d, via_drill)
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    print("Vías de cosido GND añadidas:", added, "| vías para unir fragmentos:", bridged)


def bridge_islands(board, filler, via_d, via_drill, rounds=3):
    """Une cada fragmento de plano GND aislado con el plano principal de la otra cara.

    Un fragmento se da por conectado si ya contiene una vía GND que cae dentro del plano
    principal de la otra cara. Si no, se le pone una vía a 1 mm o más de las existentes.
    """
    gnd = board.FindNet("GND")
    zones = {z.GetZoneName(): z for z in board.Zones() if z.GetZoneName() in ("GND_F", "GND_B")}
    pairs = [(zones["GND_F"], pcbnew.F_Cu, zones["GND_B"], pcbnew.B_Cu),
             (zones["GND_B"], pcbnew.B_Cu, zones["GND_F"], pcbnew.F_Cu)]
    r = mm(via_d / 2 + 0.35)
    ring = [(0, 0)] + [(int(r * math.cos(a * math.pi / 4)), int(r * math.sin(a * math.pi / 4))) for a in range(8)]
    min_gap = mm(1.0 + via_d)
    total = 0
    for _ in range(rounds):
        vias = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
        added = 0
        for z, ly, other, oly in pairs:
            polys = z.GetFilledPolysList(ly)
            if polys.OutlineCount() < 2:
                continue
            frags = sorted(range(polys.OutlineCount()), key=lambda i: -abs(polys.Outline(i).Area()))
            opolys = other.GetFilledPolysList(oly)
            omain = max(range(opolys.OutlineCount()), key=lambda i: abs(opolys.Outline(i).Area()))

            def inside(p, fi=None, polys=polys, opolys=opolys, omain=omain):   # respeta los huecos del relleno
                return polys.Contains(p, fi) and opolys.Contains(p, omain)

            for fi in frags[1:]:
                if any(inside(v, fi) for v in vias):
                    continue          # ya unido al plano principal de la otra cara
                bb = polys.Outline(fi).BBox()
                step = mm(0.1)
                spot = None
                yy = bb.GetTop()
                while yy <= bb.GetBottom() and spot is None:
                    xx = bb.GetLeft()
                    while xx <= bb.GetRight():
                        p = pcbnew.VECTOR2I(xx, yy)
                        if all((v - p).EuclideanNorm() >= min_gap for v in vias) and all(
                                inside(pcbnew.VECTOR2I(xx + dx, yy + dy), fi) for dx, dy in ring):
                            spot = p
                            break
                        xx += step
                    yy += step
                if spot:
                    v = pcbnew.PCB_VIA(board)
                    v.SetPosition(spot)
                    v.SetWidth(mm(via_d))
                    v.SetDrill(mm(via_drill))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    v.SetNet(gnd)
                    board.Add(v)
                    vias.append(spot)
                    added += 1
        if not added:
            break
        total += added
        filler.Fill(board.Zones())
    return total


def stage_ses(ses):
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    ok = pcbnew.ImportSpecctraSES(board, ses)
    print("SES importado:", ok)
    for z in list(board.Zones()):
        if z.GetIsRuleArea() and (z.GetZoneName() == "HV_KEEPOUT" or z.GetZoneName().startswith("FR_")):
            board.Delete(z)      # solo servía para guiar al autorruteador
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)


def report(board):
    print(f"{'ref':5s} {'pad':4s} {'net':14s} {'x':>7s} {'y':>7s} capa")
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        for pad in fp.Pads():
            x, y = unpt(pad.GetPosition())
            side = "B" if fp.IsFlipped() else "F"
            print(f"{fp.GetReference():5s} {pad.GetNumber():4s} {pad.GetNetname():14s} {x:7.2f} {y:7.2f} {side}")


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "place":
        stage_place(sys.argv[2])
    elif stage == "report":
        report(pcbnew.LoadBoard(str(BOARD_FILE)))
    elif stage == "hv":
        stage_hv()
    elif stage == "hvfix":
        stage_hv(with_fixed=False)
    elif stage == "dsn":
        stage_dsn(sys.argv[2])
    elif stage == "ses":
        stage_ses(sys.argv[2])
    elif stage == "finish":
        stage_finish()
    elif stage == "silk":
        stage_silk()
    else:
        sys.exit(f"etapa desconocida: {stage}")
