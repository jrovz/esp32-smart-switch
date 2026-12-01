"""Animación: PLC_ESP32 V2 encajando en una caja de interruptor tipo "handy box" (2x4"), con la tapa.

Secuencia: la PCB entra y se atornilla (1-142), se enchufa el cable de la tapa en J3 (150-185),
baja la tapa impresa (hardware/tapa/gen_tapa.py) y se atornilla a las orejas (185-246) y se
encienden la OLED y el LED (246-270).

Uso (Blender 4.x, sin interfaz):
    blender -b --python docs/animacion/encaje_caja.py -- [--preview] [--frames INI FIN]

La caja se modela por script con las medidas estándar de una handy box metálica de una
posición (exterior 4" x 2-1/8" x 1-7/8", chapa de 1,6 mm), tomando como referencia visual el
modelo "Handy Box" de SketchUp; su formato .skp no se puede importar en Blender en Linux.
La PCB es el GLB exportado de KiCad (pcb_v2.glb, no versionado: ver import_pcb() para el comando).
Unidades: metros (como glTF).
"""
import math
import sys
from pathlib import Path

sys.path.append(str(Path.home() / ".local/share/blender-py/lib/python3.12/site-packages"))  # numpy para glTF

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "hardware" / "tapa"))
GLB = HERE / "pcb_v2.glb"
OUT_VIDEO = HERE / "encaje_pcb_caja.mp4"
OUT_BLEND = HERE / "encaje_caja.blend"
OUT_STILL = HERE / "encaje_pcb_caja.png"

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PREVIEW = "--preview" in args
FRAMES = (1, 270)
if "--frames" in args:
    i = args.index("--frames")
    FRAMES = (int(args[i + 1]), int(args[i + 2]))

MM = 0.001
# --- caja handy box (mm) ---
BOX_L, BOX_W, BOX_D = 101.6, 54.0, 47.6      # exterior: largo (y), ancho (x), profundidad (z)
T = 1.6                                     # espesor de chapa
R_OUT = 3.0                                 # radio de las esquinas verticales
TAB_HOLE_SPACING = 83.3                     # 3-9/32": tornillos de montaje del dispositivo
STANDOFF_H = 6.0                            # separadores de nailon M3
HOLES = [(sx * 21.5, sy * 32.25) for sx in (-1, 1) for sy in (-1, 1)]   # agujeros M3 de la PCB (mm)
PCB_T = 1.6
PCB_Y_CENTER = 2.6                          # la PCB (con antena) va centrada en el largo de la caja
PCB_TOP = T + STANDOFF_H + PCB_T            # cara superior de la PCB sobre el fondo de la caja
# J3 (rev. 4) en coordenadas de la escena: placa (27, 14,9) mm, origen GLB en el centro de la placa
J3_XY = (27.0 - 25.0, 35.75 - 14.9 - PCB_Y_CENTER)


# --------------------------------------------------------------------------
# utilidades
# --------------------------------------------------------------------------
def mat(name, color, metal=0.0, rough=0.5, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    return m


def rounded_box(name, sx, sy, sz, r, z0=0.0, segs=8):
    """Prisma de planta rectangular con esquinas verticales redondeadas (mm)."""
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


def cylinder(name, r, h, loc, rot=(0, 0, 0), verts=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r * MM, depth=h * MM,
                                        location=tuple(v * MM for v in loc), rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    return ob


def cube(name, size, loc):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * MM for v in loc))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = tuple(s * MM for s in size)
    bpy.ops.object.transform_apply(scale=True)
    return ob


def boolean(target, cutter, op="DIFFERENCE"):
    m = target.modifiers.new("bool", "BOOLEAN")
    m.operation = op
    m.object = cutter
    m.solver = "EXACT"
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def shade_smooth_auto(ob, angle=35):
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    if bpy.app.version >= (4, 1, 0):
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))
    else:
        bpy.ops.object.shade_smooth(use_auto_smooth=True, auto_smooth_angle=math.radians(angle))
    ob.select_set(False)


# --------------------------------------------------------------------------
# caja handy box
# --------------------------------------------------------------------------
def build_box():
    steel = mat("Acero galvanizado", (0.62, 0.64, 0.66), metal=1.0, rough=0.38)
    box = rounded_box("Caja_handy_box", BOX_W, BOX_L, BOX_D, R_OUT)
    inner = rounded_box("hueco", BOX_W - 2 * T, BOX_L - 2 * T, BOX_D, R_OUT - T, z0=T)
    boolean(box, inner)

    # knockouts: anillos marcados en la chapa (Ø 22,2 mm = 1/2" trade size)
    def knockout(loc, axis):
        rot = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}[axis]
        ring = cylinder("ko_out", 11.4, 1.2, loc, rot)
        hole = cylinder("ko_in", 10.6, 1.4, loc, rot)
        boolean(ring, hole)               # anillo
        boolean(box, ring)                # ranura del knockout
    zc = BOX_D / 2 + 2
    for y in (-30, 0, 30):                 # 3 por cada lateral largo
        for sx in (-1, 1):
            knockout((sx * (BOX_W / 2 - 0.35), y, zc), "x")
    for sy in (-1, 1):                     # 1 por cada extremo
        knockout((0, sy * (BOX_L / 2 - 0.35), zc + 4), "y")
    knockout((0, -22, 0.35), "z")         # fondo
    knockout((0, 22, 0.35), "z")
    for x, y in [(-12, 0), (12, 0), (0, 8), (0, -8)]:   # agujeros pequeños del fondo
        boolean(box, cylinder("h", 2.1, 5, (x, y, T / 2)))

    # orejas de montaje dobladas hacia dentro en los extremos, con agujero 6-32
    for sy in (-1, 1):
        tab_len = BOX_L / 2 - T - (TAB_HOLE_SPACING / 2 - 4.5)
        yc = sy * (BOX_L / 2 - T - tab_len / 2)
        tab = cube("oreja", (12.0, tab_len, T), (0, yc, BOX_D - 2.6))
        boolean(tab, cylinder("h", 1.8, 5, (0, sy * TAB_HOLE_SPACING / 2, BOX_D - 2.6)))
        boolean(box, tab, op="UNION")
        # pestaña vertical que une la oreja con la pared
        lip = cube("pestaña", (12.0, T, 5.5), (0, sy * (BOX_L / 2 - T - 0.8 + 0.01), BOX_D - 5.0))
        boolean(box, lip, op="UNION")

    box.data.materials.append(steel)
    shade_smooth_auto(box)
    bev = box.modifiers.new("bisel", "BEVEL")
    bev.width = 0.25 * MM
    bev.segments = 2
    bev.limit_method = "ANGLE"
    return box


def build_standoffs():
    nylon = mat("Nailon", (0.93, 0.92, 0.88), rough=0.55)
    objs = []
    for x, y in HOLES:
        s = cylinder("Separador_M3", 2.8, STANDOFF_H, (x, y + PCB_Y_CENTER, T + STANDOFF_H / 2), verts=6)
        s.data.materials.append(nylon)
        objs.append(s)
    return objs


def build_screws():
    nylon = mat("Nailon tornillo", (0.93, 0.92, 0.88), rough=0.5)
    objs = []
    z_top = T + STANDOFF_H + PCB_T
    for x, y in HOLES:
        head = cylinder("Tornillo_M3", 2.75, 2.0, (x, y + PCB_Y_CENTER, z_top + 1.0))
        slot = cube("ranura", (5.8, 0.7, 1.2), (x, y + PCB_Y_CENTER, z_top + 1.8))
        boolean(head, slot)
        shank = cylinder("vastago", 1.45, 5.0, (x, y + PCB_Y_CENTER, z_top - 2.5), verts=24)
        boolean(head, shank, op="UNION")
        head.data.materials.append(nylon)
        objs.append(head)
    return objs


# --------------------------------------------------------------------------
# PCB
# --------------------------------------------------------------------------
def import_pcb():
    if not GLB.exists():
        sys.exit(f"Falta {GLB}. Genéralo desde hardware/ con:\n  kicad-cli pcb export glb --force --include-tracks "
                 "--include-pads --include-zones --include-silkscreen --include-soldermask "
                 "--user-origin 75x85.75mm -o ../docs/animacion/pcb_v2.glb plc_esp32_v2.kicad_pcb")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(GLB))
    new = [o for o in bpy.data.objects if o not in before]
    rig = bpy.data.objects.new("PCB_PLC_ESP32_V2", None)
    bpy.context.collection.objects.link(rig)
    for o in new:
        if o.parent is None:
            o.parent = rig
    # punto de giro en el centro de la placa (incluida la antena), cara inferior de la PCB
    for o in new:
        if o.parent is rig:
            o.location.y -= PCB_Y_CENTER * MM
    return rig


# --------------------------------------------------------------------------
# escena, luz, cámara y animación
# --------------------------------------------------------------------------
def scene_setup():
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.length_unit = "MILLIMETERS"
    world = bpy.data.worlds.new("Mundo")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.55, 0.58, 0.64, 1)
    bg.inputs["Strength"].default_value = 0.18

    floor = cube("Mesa", (600, 600, 2), (0, 0, -1.0))
    fm = mat("Mesa", (0.16, 0.17, 0.19), rough=0.55)
    floor.data.materials.append(fm)

    def area(name, loc, energy, size, color=(1, 1, 1)):
        bpy.ops.object.light_add(type="AREA", location=tuple(v * MM for v in loc))
        light = bpy.context.active_object
        light.name = name
        light.data.energy = energy
        light.data.size = size * MM
        light.data.color = color
        tr = light.constraints.new("TRACK_TO")
        tr.target = target
        return light

    global target
    target = bpy.data.objects.new("Objetivo", None)
    bpy.context.collection.objects.link(target)
    target.location = (0, 0, 18 * MM)
    area("Luz_principal", (180, -160, 260), 5.0, 220, (1.0, 0.97, 0.92))
    area("Luz_relleno", (-220, -60, 160), 1.6, 260, (0.85, 0.9, 1.0))
    area("Luz_contra", (-40, 220, 220), 2.8, 160)

    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    cam.name = "Camara"
    cam.data.lens = 50
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = target
    cam.data.dof.aperture_fstop = 8
    tr = cam.constraints.new("TRACK_TO")
    tr.target = target
    sc.camera = cam
    return cam


def key(ob, frame, loc=None, rot=None):
    if loc is not None:
        ob.location = tuple(v * MM for v in loc)
        ob.keyframe_insert("location", frame=frame)
    if rot is not None:
        ob.rotation_euler = Euler(tuple(math.radians(a) for a in rot))
        ob.keyframe_insert("rotation_euler", frame=frame)


def animate(pcb, screws, cam):
    z_rest = T + STANDOFF_H          # la cara inferior de la PCB apoya sobre los separadores
    # PCB: flota -> se alinea -> entra inclinada (antena primero, bajo la oreja) -> baja plana
    key(pcb, 1, (0, -55, 105), (28, 0, -30))
    key(pcb, 30, (0, -40, 95), (22, 0, -15))
    key(pcb, 60, (0, -4, 62), (-14, 0, 0))
    key(pcb, 82, (0, 3.5, 32), (-14, 0, 0))     # la antena pasa bajo la oreja superior
    key(pcb, 100, (0, 1.0, z_rest + 6), (-3, 0, 0))
    key(pcb, 112, (0, 0, z_rest), (0, 0, 0))
    # tornillos de nailon: bajan y giran
    for i, s in enumerate(screws):
        base = s.location.copy()
        f0 = 112 + i * 4
        s.location = base + Vector((0, 0, 40 * MM))
        s.rotation_euler = Euler((0, 0, 0))
        s.keyframe_insert("location", frame=1)
        s.keyframe_insert("location", frame=f0)
        s.keyframe_insert("rotation_euler", frame=f0)
        s.location = base + Vector((0, 0, 4 * MM))
        s.keyframe_insert("location", frame=f0 + 10)
        s.location = base
        s.rotation_euler = Euler((0, 0, math.radians(540)))
        s.keyframe_insert("location", frame=f0 + 18)
        s.keyframe_insert("rotation_euler", frame=f0 + 18)
    # cámara en órbita lenta
    for f, ang, r, h in [(1, -60, 230, 290), (75, -35, 230, 290), (150, -15, 190, 330),
                         (200, -8, 230, 300), (240, -3, 200, 265), (270, 0, 175, 245)]:
        a = math.radians(ang)
        cam.location = (r * math.sin(a) * MM * -1, -r * math.cos(a) * MM, h * MM)
        cam.keyframe_insert("location", frame=f)
    target.location = (0, -15 * MM, 55 * MM)
    target.keyframe_insert("location", frame=1)
    target.location = (0, 0, 14 * MM)
    target.keyframe_insert("location", frame=100)
    target.keyframe_insert("location", frame=165)
    target.location = (0, 2 * MM, 46 * MM)
    target.keyframe_insert("location", frame=222)
    target.location = (0, 5 * MM, 50 * MM)
    target.keyframe_insert("location", frame=270)
    for ob in [pcb, cam, target, *screws]:
        if ob.animation_data and ob.animation_data.action:
            for fc in ob.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.easing = "EASE_IN_OUT"


# --------------------------------------------------------------------------
# tapa, cable y pantalla (rev. 4)
# --------------------------------------------------------------------------
def emissive(name, color, strength=0.0):
    m = mat(name, (0.02, 0.02, 0.02), rough=0.3)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Emission Color" if "Emission Color" in b.inputs else "Emission"].default_value = (*color, 1)
    b.inputs["Emission Strength"].default_value = strength
    return m


def text(name, body, size, loc, material, align="CENTER"):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size * MM
    cu.align_x = align
    cu.align_y = "CENTER"
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    ob.location = tuple(v * MM for v in loc)
    cu.materials.append(material)
    return ob


def visible_from(objs, frame):
    for ob in objs:
        ob.hide_render = ob.hide_viewport = True
        ob.keyframe_insert("hide_render", frame=frame - 1)
        ob.keyframe_insert("hide_viewport", frame=frame - 1)
        ob.hide_render = ob.hide_viewport = False
        ob.keyframe_insert("hide_render", frame=frame)
        ob.keyframe_insert("hide_viewport", frame=frame)


def build_tapa():
    """Tapa impresa con OLED, LED y tornillos; todo hijo de un vacío en el borde de la caja."""
    import gen_tapa as g
    pla = mat("PETG blanco", (0.70, 0.70, 0.68), rough=0.5)
    frente, ret = g.build({"frente": pla, "retenedor": pla})
    rig = bpy.data.objects.new("Tapa", None)
    bpy.context.collection.objects.link(rig)
    parts = [frente, ret]
    # OLED: vidrio negro bajo la ventana, píxeles emisivos justo encima
    glass = cube("OLED_vidrio", (26.7, 19.3, 1.3), (0, g.OLED_WIN_Y, g.CAV_TOP - 0.65))
    gm = mat("Vidrio OLED", (0.004, 0.004, 0.005), rough=0.35)
    gb = gm.node_tree.nodes["Principled BSDF"]
    gb.inputs["Specular IOR Level" if "Specular IOR Level" in gb.inputs else "Specular"].default_value = 0.04
    glass.data.materials.append(gm)
    pix = emissive("Pixeles OLED", (0.70, 0.92, 1.0))
    z = g.CAV_TOP + 0.02
    y0 = g.OLED_WIN_Y
    parts += [glass,
              text("OLED_estado", "ENCENDIDA", 3.1, (0, y0 - 1.6, z), pix),
              text("OLED_hora", "19:42", 1.7, (-10.2, y0 + 3.9, z), pix, align="LEFT"),
              text("OLED_ayuda", "toca para cambiar", 1.15, (0, y0 - 4.6, z), pix),
              cube("OLED_linea", (21.0, 0.18, 0.02), (0, y0 + 2.7, z))]
    parts[-1].data.materials.append(pix)
    for i in range(4):                       # barras de señal WiFi
        h = 0.6 + i * 0.45
        b = cube("OLED_barra", (0.55, h, 0.02), (7.6 + i * 0.9, y0 + 3.2 + h / 2, z))
        b.data.materials.append(pix)
        parts.append(b)
    led = cylinder("LED_tapa", 1.4, 1.0, (0, g.LED_Y, g.CAV_TOP - 0.6), verts=24)
    led.data.materials.append(emissive("LED verde", (0.25, 1.0, 0.35)))
    parts.append(led)
    for ob in parts:
        ob.parent = rig
    pixels = [o for o in parts if o.name.startswith("OLED_") and o is not glass]
    # tornillos 6-32 de cabeza plana (acero) a las orejas
    steel = mat("Tornillo acero", (0.75, 0.76, 0.78), metal=1.0, rough=0.3)
    screws = []
    for sy in (-1, 1):
        y = sy * TAB_HOLE_SPACING / 2
        head = cylinder("Tornillo_tapa", 3.35, 1.9, (0, y, BOX_D + g.PLATE_T - 0.95))
        slot = cube("ranura", (6.0, 0.7, 1.2), (0, y, BOX_D + g.PLATE_T - 0.3))
        boolean(head, slot)
        shank = cylinder("vastago", 1.7, 9.0, (0, y, BOX_D + g.PLATE_T - 6.0), verts=24)
        boolean(head, shank, op="UNION")
        head.data.materials.append(steel)
        screws.append(head)
    return rig, screws, [pix, led.data.materials[0]], pixels


def build_cable():
    """Clavija JST-SH sobre J3 y cable con funda de 300 V hasta la ranura del retenedor."""
    import gen_tapa as g
    x, y = J3_XY
    plug = cube("Clavija_JST", (7.6, 3.4, 4.2), (x, y, PCB_TOP + 4.25 + 1.6))
    plug.data.materials.append(mat("Nailon JST", (0.92, 0.91, 0.86), rough=0.5))
    cu = bpy.data.curves.new("Cable_tapa", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.1 * MM
    cu.bevel_resolution = 4
    sp = cu.splines.new("BEZIER")
    z_slot = BOX_D - g.HOUSING_D
    pts = [(x, y, PCB_TOP + 7.5), (x * 0.6, y + 2.5, 24.0), (0, g.CABLE_SLOT_Y, z_slot - 4.0),
           (0, g.CABLE_SLOT_Y, z_slot + 1.0)]
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = tuple(v * MM for v in p)
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    cable = bpy.data.objects.new("Cable_tapa", cu)
    bpy.context.collection.objects.link(cable)
    cu.materials.append(mat("Funda cable", (0.05, 0.05, 0.055), rough=0.55))
    return plug, cable


def animate_tapa(tapa, tscrews, lights, pixels, plug, cable):
    # clavija: baja sobre J3; el cable "crece" hasta la tapa
    base = plug.location.copy()
    visible_from([plug, cable], 150)
    plug.location = base + Vector((0, 0, 14 * MM))
    plug.keyframe_insert("location", frame=150)
    plug.location = base
    plug.keyframe_insert("location", frame=162)
    cu = cable.data
    cu.bevel_factor_end = 0.0
    cu.keyframe_insert("bevel_factor_end", frame=158)
    cu.bevel_factor_end = 1.0
    cu.keyframe_insert("bevel_factor_end", frame=184)
    # tapa: baja desde arriba con un leve giro y asienta en el borde
    visible_from([tapa, *[c for c in tapa.children if c not in pixels]], 185)
    visible_from(pixels, 247)
    key(tapa, 185, (0, -10, BOX_D + 85), (12, 0, 8))
    key(tapa, 212, (0, 0, BOX_D + 14), (2, 0, 0))
    key(tapa, 226, (0, 0, BOX_D), (0, 0, 0))
    # tornillos de la tapa
    for i, s in enumerate(tscrews):
        b = s.location.copy()
        f0 = 228 + i * 5
        visible_from([s], f0)
        s.location = b + Vector((0, 0, 30 * MM))
        s.keyframe_insert("location", frame=f0)
        s.keyframe_insert("rotation_euler", frame=f0)
        s.location = b + Vector((0, 0, 3 * MM))
        s.keyframe_insert("location", frame=f0 + 8)
        s.location = b
        s.rotation_euler = Euler((0, 0, math.radians(720)))
        s.keyframe_insert("location", frame=f0 + 14)
        s.keyframe_insert("rotation_euler", frame=f0 + 14)
    # la tapa blanca llena el cuadro: se baja la exposición de forma gradual
    vs = bpy.context.scene.view_settings
    vs.exposure = 0.0
    vs.keyframe_insert("exposure", frame=180)
    vs.exposure = -0.9
    vs.keyframe_insert("exposure", frame=215)
    # se encienden la OLED y el LED
    for m, on in zip(lights, (14.0, 60.0)):
        sock = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        sock.default_value = 0.0
        sock.keyframe_insert("default_value", frame=247)
        sock.default_value = on
        sock.keyframe_insert("default_value", frame=252)
    for ob in [tapa, plug, *tscrews]:
        if ob.animation_data and ob.animation_data.action:
            for fc in ob.animation_data.action.fcurves:
                if fc.data_path.startswith("hide"):
                    continue
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.easing = "EASE_IN_OUT"
    for ob in [tapa, *tapa.children, plug, cable, *tscrews]:
        if ob.animation_data and ob.animation_data.action:
            for fc in ob.animation_data.action.fcurves:
                if fc.data_path.startswith("hide"):
                    for kp in fc.keyframe_points:
                        kp.interpolation = "CONSTANT"


def render_setup():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 24 if PREVIEW else 64
    sc.cycles.use_denoising = False          # el Blender de Ubuntu viene sin OpenImageDenoise
    sc.cycles.max_bounces = 6
    sc.cycles.sample_clamp_indirect = 3.0    # menos "luciérnagas" sin denoiser
    sc.render.resolution_x, sc.render.resolution_y = (960, 540) if PREVIEW else (1280, 720)
    sc.render.resolution_percentage = 100
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = FRAMES
    sc.view_settings.view_transform = "AgX" if "AgX" in [v.identifier for v in
                                                          type(sc.view_settings).bl_rna.properties["view_transform"].enum_items] else "Filmic"
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "FFMPEG"
    sc.render.ffmpeg.format = "MPEG4"
    sc.render.ffmpeg.codec = "H264"
    sc.render.ffmpeg.constant_rate_factor = "HIGH"
    sc.render.ffmpeg.ffmpeg_preset = "GOOD"
    sc.render.filepath = str(OUT_VIDEO)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam = scene_setup()
    build_box()
    build_standoffs()
    screws = build_screws()
    pcb = import_pcb()
    animate(pcb, screws, cam)
    plug, cable = build_cable()
    tapa, tscrews, lights, pixels = build_tapa()
    animate_tapa(tapa, tscrews, lights, pixels, plug, cable)
    render_setup()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print("ESCENA_GUARDADA", OUT_BLEND)


if __name__ == "__main__":
    main()
