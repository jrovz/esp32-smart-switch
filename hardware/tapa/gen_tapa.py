"""Tapa imprimible de PLC_ESP32 V2 (rev. 4, D13): OLED 0,96" + botón táctil TTP223 + LED.

Una sola pieza que sustituye a la tapa metálica de la handy box: se atornilla a las orejas de
la caja (6-32, 83,3 mm entre centros) y lleva un frente en relieve con formato Decora
(33 x 66,8 mm). Debajo, un alojamiento de 11 mm de alto guarda la OLED y el TTP223 contra una
piel frontal de 1,2 mm (el táctil detecta a través del plástico). Un retenedor a presión cierra
el alojamiento y deja una ranura para el cable JST-SH que va a J3 de la PCB.

Uso (Blender 4.x, sin interfaz):
    blender -b --python hardware/tapa/gen_tapa.py            # escribe tapa_frente.stl y tapa_retenedor.stl
    blender -b --python hardware/tapa/gen_tapa.py -- --pared # placa de pared 114,3 x 69,85 mm

Imprimir en PETG o ASA (mejor un material V-0 si se consigue), frente hacia abajo sobre la cama,
0,2 mm de capa, 4 perímetros. Unidades del modelo: metros (como el resto de la escena), salida
STL en mm. Coordenadas locales: z = 0 en el plano del borde de la caja, y a lo largo de la caja.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
MM = 0.001

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PARED = "--pared" in args

# ------------------------------------------------------------------ medidas (mm)
PLATE_L, PLATE_W = (114.3, 69.85) if PARED else (105.0, 59.0)   # pared: placa estándar 1 puesto
PLATE_T = 3.0
PLATE_R = 4.0
FACE_L, FACE_W, FACE_H = 66.8, 33.0, 2.0      # relieve Decora (abertura 2,63" x 1,31")
SKIN = 1.2                                     # piel frontal sobre OLED y táctil
TAB_SPACING = 83.3                             # orejas de la handy box (6-32)
HOUSING_L, HOUSING_W, HOUSING_D = 64.0, 32.0, 11.0
WALL = 1.6
OLED_WIN = (24.0, 13.0)                        # ventana sobre el área activa (21,7 x 10,9)
OLED_WIN_Y = 18.0
TOUCH_Y = -17.0                                # centro del anillo táctil
LED_Y = -3.0
TOP_Z = PLATE_T + FACE_H                       # 5,0 mm sobre el borde de la caja
CAV_TOP = TOP_Z - SKIN                         # techo de la cavidad interior
CABLE_SLOT_Y = (HOUSING_L - 2 * WALL - 0.2) / 2 - 4.0   # ranura del cable en el retenedor


def _rbox(name, sx, sy, sz, r, z0=0.0, segs=8):
    bm = bmesh.new()
    pts = []
    for cx, cy, a0 in [(sx / 2 - r, sy / 2 - r, 0), (-sx / 2 + r, sy / 2 - r, 90),
                       (-sx / 2 + r, -sy / 2 + r, 180), (sx / 2 - r, -sy / 2 + r, 270)]:
        for k in range(segs + 1):
            a = math.radians(a0 + 90 * k / segs)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    bot = [bm.verts.new((x * MM, y * MM, z0 * MM)) for x, y in pts]
    top = [bm.verts.new((x * MM, y * MM, (z0 + sz) * MM)) for x, y in pts]
    bm.faces.new(bot[::-1])
    bm.faces.new(top)
    n = len(pts)
    for i in range(n):
        bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def _frustum(name, b0, b1, z0, z1):
    """Tronco de pirámide rectangular: base b0=(sx, sy) en z0, b1 en z1 (mm)."""
    bm = bmesh.new()
    lo = [bm.verts.new((sx * b0[0] / 2 * MM, sy * b0[1] / 2 * MM, z0 * MM)) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    hi = [bm.verts.new((sx * b1[0] / 2 * MM, sy * b1[1] / 2 * MM, z1 * MM)) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    bm.faces.new(lo[::-1])
    bm.faces.new(hi)
    for i in range(4):
        bm.faces.new((lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def _cyl(name, r, h, loc, r2=None, verts=48):
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r * MM, depth=h * MM,
                                            location=tuple(v * MM for v in loc))
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r * MM, radius2=r2 * MM, depth=h * MM,
                                        location=tuple(v * MM for v in loc))
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _cube(name, size, loc):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * MM for v in loc))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = tuple(s * MM for s in size)
    bpy.ops.object.transform_apply(scale=True)
    return ob


def _bool(target, cutter, op="DIFFERENCE"):
    m = target.modifiers.new("bool", "BOOLEAN")
    m.operation = op
    m.object = cutter
    m.solver = "EXACT"
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def _move(ob, dy):
    ob.location.y += dy * MM
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.ops.object.transform_apply(location=True)
    ob.select_set(False)


def build_frente():
    plate = _rbox("Tapa_frente", PLATE_W, PLATE_L, PLATE_T, PLATE_R)
    bev = plate.modifiers.new("bisel", "BEVEL")         # canto superior suave
    bev.width = 0.8 * MM
    bev.segments = 3
    bev.limit_method = "ANGLE"
    bpy.context.view_layer.objects.active = plate
    bpy.ops.object.modifier_apply(modifier=bev.name)

    _bool(plate, _rbox("relieve", FACE_W, FACE_L, FACE_H + 0.01, 2.0, z0=PLATE_T - 0.01), "UNION")
    _bool(plate, _rbox("alojamiento", HOUSING_W, HOUSING_L, HOUSING_D + 0.01, 2.0, z0=-HOUSING_D), "UNION")

    # cavidad interior abierta por detrás, hasta dejar la piel frontal
    cw, cl = HOUSING_W - 2 * WALL, HOUSING_L - 2 * WALL
    _bool(plate, _rbox("cavidad", cw, cl, HOUSING_D + CAV_TOP + 1, 1.0, z0=-HOUSING_D - 1))

    # ventana de la OLED con chaflán hacia fuera
    win = _frustum("ventana", OLED_WIN, (OLED_WIN[0] + 2.4, OLED_WIN[1] + 2.4), CAV_TOP - 0.2, TOP_Z + 0.01)
    _move(win, OLED_WIN_Y)
    _bool(plate, win)

    # anillo grabado que marca la zona táctil (0,4 mm de profundidad)
    ring = _cyl("anillo", 7.5, 0.8, (0, TOUCH_Y, TOP_Z))
    _bool(ring, _cyl("anillo_in", 6.5, 1.0, (0, TOUCH_Y, TOP_Z)))
    _bool(plate, ring)
    # punto de luz del LED de estado
    _bool(plate, _cyl("led", 1.0, 4, (0, LED_Y, TOP_Z), verts=24))

    # tornillos 6-32 de cabeza plana a las orejas de la caja (avellanados)
    for sy in (-1, 1):
        y = sy * TAB_SPACING / 2
        _bool(plate, _cyl("paso", 1.9, 10, (0, y, 0), verts=32))
        _bool(plate, _cyl("avellanado", 1.9, 1.9, (0, y, PLATE_T - 0.94), r2=3.4, verts=32))
    return plate


def build_retenedor():
    """Fondo a presión del alojamiento: costillas que empujan OLED y TTP223 contra la piel."""
    cw, cl = HOUSING_W - 2 * WALL - 0.2, HOUSING_L - 2 * WALL - 0.2
    base = _rbox("Tapa_retenedor", cw, cl, 1.6, 0.9, z0=-HOUSING_D)
    top_of_base = -HOUSING_D + 1.6
    # OLED: PCB del módulo a ~2,9 mm de la piel (vidrio 1,3 + PCB 1,6); costillas a los lados
    oled_back = CAV_TOP - 2.9
    for sx in (-1, 1):
        r = _cube("costilla_oled", (2.0, 18.0, oled_back - top_of_base), (sx * 11.0, OLED_WIN_Y - 2.0, (oled_back + top_of_base) / 2))
        _bool(base, r, "UNION")
    # TTP223: PCB de 1,6 mm contra la piel, componentes de 1,2 mm detrás
    ttp_back = CAV_TOP - 1.6 - 1.4
    for sx in (-1, 1):
        r = _cube("costilla_ttp", (1.6, 10.0, ttp_back - top_of_base), (sx * 8.0, TOUCH_Y, (ttp_back + top_of_base) / 2))
        _bool(base, r, "UNION")
    # ranura del cable JST-SH (6 hilos, ~6,5 x 2 mm) en el extremo de la OLED, que queda sobre J3
    _bool(base, _cube("ranura_cable", (9.0, 3.0, 4.0), (0, CABLE_SLOT_Y, -HOUSING_D + 0.8)))
    return base


def build(materials=None):
    """Crea frente y retenedor; devuelve (frente, retenedor). Coordenadas locales de la tapa."""
    frente = build_frente()
    ret = build_retenedor()
    if materials:
        frente.data.materials.append(materials["frente"])
        ret.data.materials.append(materials["retenedor"])
    return frente, ret


def export_stl(ob, path):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    if hasattr(bpy.ops.wm, "stl_export") and bpy.app.version >= (4, 1, 0):
        bpy.ops.wm.stl_export(filepath=str(path), export_selected_objects=True, global_scale=1000.0)
    else:
        bpy.ops.export_mesh.stl(filepath=str(path), use_selection=True, global_scale=1000.0)
    ob.select_set(False)


def report(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    vol = bm.calc_volume() * 1e9
    manifold = all(e.is_manifold for e in bm.edges)
    bm.free()
    zs = [v.co.z / MM for v in ob.data.vertices]
    xs = [v.co.x / MM for v in ob.data.vertices]
    ys = [v.co.y / MM for v in ob.data.vertices]
    print(f"{ob.name}: {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm, "
          f"volumen {vol / 1000:.1f} cm3, cerrada={manifold}")


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    f, r = build()
    suf = "_pared" if PARED else ""
    for ob, name in ((f, f"tapa_frente{suf}.stl"), (r, f"tapa_retenedor{suf}.stl")):
        report(ob)
        export_stl(ob, HERE / name)
        print("STL", HERE / name)
