# rivet · el taller de rigs en Blender: mientras el taller de rivet está en vivo, el rig se ve como allá.
#   · una bolita en cada unión y una raya a la de su papá (el color dice qué es; ámbar = rivet no sabe qué es);
#   · eliges un hueso y lo demás se pone transparente; das clic afuera y regresa normal;
#   · los huesos de Blender como huesos (octaedros) o delgados (como joints): lo eliges en Rigs › Ver como, y rivet igual.
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import ws

# como los colores del taller de rivet
COLOR = {
    "pierna": (0.93, 0.45, 0.85, 1.0), "brazo": (0.35, 0.62, 1.0, 1.0), "torso": (0.30, 0.85, 0.85, 1.0),
    "cabeza": (0.95, 0.35, 0.30, 1.0), "cola": (0.45, 0.85, 0.40, 1.0), "ala": (0.75, 0.55, 1.0, 1.0),
    "mandibula": (1.0, 0.60, 0.35, 1.0), "ojo": (0.95, 0.95, 0.45, 1.0), "suelto": (0.75, 0.75, 0.75, 1.0),
}
AMBAR = (0.96, 0.70, 0.25, 1.0)
BLANCO = (1.0, 1.0, 1.0, 1.0)
TRANSPARENTE = 0.3

_e = {"dibujo": None, "elegido": None, "sombreado": {}}


def ver_como():
    """«huesos» (como Blender, octaedros) o «joints» (bolitas y rayitas): lo eliges aquí en Rigs o en el taller de rivet."""
    try:
        v = bpy.context.preferences.addons[__package__].preferences.ver_como
    except (KeyError, AttributeError):
        v = "HUESOS"
    return "uniones" if v == "UNIONES" else "huesos"


def _en_taller():
    rv = ws.estado.get("rivet") or {}
    return ws.conectado() and bool(rv.get("vivo")) and bool(rv.get("rig"))


def armadura():
    """El rig del taller (el .blend del rig tiene uno solo emparejado con rivet)."""
    if not _en_taller():
        return None
    sc = bpy.context.scene
    for ob in sc.objects:
        if ob.type == "ARMATURE" and ob.get("rivet_actor"):
            return ob
    return None


def _uniones(ob):
    """{hueso: (dónde está su unión en el mundo, papá)}, sin los huesos que pone el addon."""
    M = ob.matrix_world
    t = {}
    if ob.mode == "EDIT":
        for eb in ob.data.edit_bones:
            if not eb.name.startswith("rivet"):
                p = eb.parent.name if eb.parent and not eb.parent.name.startswith("rivet") else None
                t[eb.name] = (M @ eb.head, p)
    else:
        for pb in ob.pose.bones:
            if not pb.name.startswith("rivet"):
                p = pb.parent.name if pb.parent and not pb.parent.name.startswith("rivet") else None
                t[pb.name] = (M @ pb.head, p)
    return t


def _activo(ob):
    b = ob.data.edit_bones.active if ob.mode == "EDIT" else ob.data.bones.active
    return b.name if b and not b.name.startswith("rivet") else None


def _tipo(ob, n):
    b = ob.data.bones.get(n)
    return b.get("rivet_tipo") if b else None


def _circulo(c, r, n=16):
    import math
    v = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        v += [c, (c[0] + r * math.cos(a0), c[1] + r * math.sin(a0)), (c[0] + r * math.cos(a1), c[1] + r * math.sin(a1))]
    return v


def _dibujar():
    # en pixeles (encima de todo, como las bolitas del taller): rayas blancas y bolitas redondas con borde
    try:
        ob = armadura()
        if ob is None or not ob.visible_get():
            return
        U = _uniones(ob)
        if not U:
            return
        from bpy_extras.view3d_utils import location_3d_to_region_2d
        reg, rv3d = bpy.context.region, bpy.context.region_data
        P = {}
        for n, (q, _p) in U.items():
            x = location_3d_to_region_2d(reg, rv3d, q)
            if x is not None:
                P[n] = (x.x, x.y)
        act = _activo(ob) if _e["elegido"] else None
        gpu.state.blend_set("ALPHA")
        como_h = ver_como() == "huesos"
        # con huesos: Blender dibuja los huesos; aquí solo la bolita de color de cada unión (qué es)
        lineas = [] if como_h else [v for n, (q, p) in U.items() if n in P and p in P for v in (P[p], P[n])]
        if lineas:
            sh = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
            sh.uniform_float("viewportSize", (reg.width, reg.height))
            sh.uniform_float("lineWidth", 2.0)
            sh.uniform_float("color", (1.0, 1.0, 1.0, 0.8))
            batch_for_shader(sh, "LINES", {"pos": lineas}).draw(sh)
        sh = gpu.shader.from_builtin("UNIFORM_COLOR")
        por, borde = {}, []
        for n, c2 in P.items():
            r = (8 if n == act else 5.5) * (0.6 if como_h else 1.0)
            borde += _circulo(c2, r + 1.5)
            c = BLANCO if n == act else COLOR.get(_tipo(ob, n), AMBAR)
            por.setdefault(c, []).extend(_circulo(c2, r))
        sh.uniform_float("color", (0.1, 0.1, 0.1, 0.6))
        batch_for_shader(sh, "TRIS", {"pos": borde}).draw(sh)
        for c, v in por.items():
            sh.uniform_float("color", c)
            batch_for_shader(sh, "TRIS", {"pos": v}).draw(sh)
        gpu.state.blend_set("NONE")
    except Exception as e:  # noqa: BLE001 — dibujar nunca debe romper la vista
        print("rivet: taller dibujo", e)


def _vista(ob):
    """Una vez por rig: los huesos delgados y encima de todo (se agarran fácil), sin bandas ni ayudantes."""
    forma = "OCTAHEDRAL" if ver_como() == "huesos" else "STICK"
    if ob.data.display_type != forma:
        ob.data.display_type = forma
    if ob.get("rivet_vista_taller") == 2:
        return
    from .animacion import _esconder
    arm = ob.data
    arm.show_bone_custom_shapes = False
    ob.show_in_front = True
    for b in arm.bones:
        # (en una malla de una sola pieza, el hueso de la malla entera tapa a los demás: rivet tampoco lo enseña ahí)
        _esconder(ob, b.name, b.name.startswith("rivet") or b.name == ob.get("rivet_hueso_malla"))
    for s in _espacios():
        s.overlay.show_relationship_lines = False
    ob["rivet_vista_taller"] = 2


def _piezas(ob):
    return [o for o in bpy.context.scene.objects if o.get("rivet_pieza") and o.parent == ob]


def _espacios():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                for s in a.spaces:
                    if s.type == "VIEW_3D":
                        yield s


def _transparentar(ob, n):
    """n: el hueso elegido (lo demás transparente) o None (todo normal)."""
    pz = _piezas(ob)
    if n:
        for s in _espacios():
            k = s.as_pointer()
            if k not in _e["sombreado"]:
                _e["sombreado"][k] = s.shading.color_type
            s.shading.color_type = "OBJECT"  # (así cada pieza puede ser transparente por su cuenta)
        for o in pz:
            o.color[3] = 1.0 if o.parent_bone == n or o.get("rivet_gk") else TRANSPARENTE
    else:
        _soltar(pz)


def _soltar(pz=None):
    for o in pz if pz is not None else [o for o in bpy.context.scene.objects if o.get("rivet_pieza")]:
        if o.color[3] != 1.0:
            o.color[3] = 1.0
    for s in _espacios():
        k = s.as_pointer()
        if k in _e["sombreado"]:
            s.shading.color_type = _e["sombreado"].pop(k)
    _e["sombreado"].clear()


def elegido(ob):
    """El hueso elegido (el activo, si sigue elegido; con clic afuera ya no hay ninguno)."""
    n = _activo(ob) if ob.mode in ("POSE", "EDIT") else None
    if n is not None:
        if ob.mode == "EDIT":
            eb = ob.data.edit_bones.get(n)
            if eb is None or not eb.select:
                n = None
        else:
            pb = ob.pose.bones.get(n)
            if pb is None or not (getattr(pb, "select", False) or getattr(pb.bone, "select", False)):
                n = None
    return n


def tick():
    """Cada ~30 ms (desde el reloj del addon)."""
    ob = armadura()
    if ob is None:
        if _e["elegido"] is not None or _e["sombreado"]:
            _e["elegido"] = None
            _soltar()
        _e["sin_ik"] = None
        return
    _vista(ob)
    if _e.get("sin_ik") != ob.name_full:
        # al entrar al taller: las patas sin el IK de las placas, como en el taller de rivet (ahí los pies no se
        # pegan al piso). Con el IK, una restricción tuya en el muslo lo movía solo a él y la espinilla y el pie se
        # quedaban con su placa (la pata se partía). Si lo prendes en el panel mientras estás aquí, se queda prendido
        _e["sin_ik"] = ob.name_full
        try:
            from .animacion import tiene_ik, ik_prendido, _influencia
            if tiene_ik(ob) and ik_prendido(ob):
                ob["rivet_ik_on"] = 0
                _influencia(ob, 0.0)
        except Exception as e:  # noqa: BLE001
            print("rivet: taller sin ik", e)
    if ob.mode == "EDIT" and _e.get("edit") is not ob:
        # en Edit Mode lo escondido es aparte: los ayudantes del addon tampoco se ven
        for eb in ob.data.edit_bones:
            if eb.name.startswith("rivet"):
                eb.hide = True
        _e["edit"] = ob
    elif ob.mode != "EDIT":
        _e["edit"] = None
    n = elegido(ob)
    if n != _e["elegido"]:
        _e["elegido"] = n
        _transparentar(ob, n)


def register():
    if _e["dibujo"] is None:
        _e["dibujo"] = bpy.types.SpaceView3D.draw_handler_add(_dibujar, (), "WINDOW", "POST_PIXEL")


def unregister():
    if _e["dibujo"] is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_e["dibujo"], "WINDOW")
        _e["dibujo"] = None
    try:
        _soltar()
    except Exception:  # noqa: BLE001
        pass
