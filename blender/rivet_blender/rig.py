# rivet · tu rig de Blender para Roblox Studio.
# exportar(nombre) lee un Armature y regresa todo lo que rivet necesita para armarlo en Studio:
#   · huesos (en su pose de descanso, nunca la pose de ahora), papás, cuáles deforman y sus colecciones;
#   · la forma de cada control (custom shape) simplificada, para dibujarla en Studio y agarrarla con el mouse;
#   · restricciones (IK, copiar giro/posición/todo, mirar, límites, pegado a, armature…) con su objetivo e influencia;
#   · drivers y shape keys (Roblox no tiene shape keys: se avisan para que sepas qué no pasa);
#   · las mallas como cajas por hueso (cada vértice cuenta para el hueso que más lo mueve).
# Las medidas ya van en el espacio de Roblox (1 unidad = 1 stud, Y arriba).
import bpy
from mathutils import Vector, Matrix
from .conversion import K, a_roblox

MAX_ARISTAS = 600
MAX_VERTICES = 250000


def _v(p):
    q = K @ p
    return [round(q.x, 5), round(q.y, 5), round(q.z, 5)]


def _forma(pb, largo):
    cs = pb.custom_shape
    if not cs or cs.type != "MESH":
        return None
    me = cs.data
    try:
        esc = Vector(pb.custom_shape_scale_xyz)
        tr = Vector(pb.custom_shape_translation)
        rot = pb.custom_shape_rotation_euler.to_matrix()
    except AttributeError:
        esc, tr, rot = Vector((1, 1, 1)), Vector((0, 0, 0)), Matrix.Identity(3)
    k = largo if pb.use_custom_shape_bone_size else 1.0
    def punto(co):
        p = rot @ Vector((co.x * esc.x, co.y * esc.y, co.z * esc.z)) * k + tr
        return _v(p)
    aristas = [tuple(e.vertices) for e in me.edges]
    if len(aristas) > MAX_ARISTAS:
        # demasiado detalle: solo su caja (se ve igual de lejos y no pesa)
        xs = [v.co for v in me.vertices]
        lo = Vector((min(c.x for c in xs), min(c.y for c in xs), min(c.z for c in xs)))
        hi = Vector((max(c.x for c in xs), max(c.y for c in xs), max(c.z for c in xs)))
        vs = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
        return {"verts": [punto(v) for v in vs],
                "aristas": [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)],
                "simplificada": True}
    usados = sorted({i for a in aristas for i in a})
    nuevo = {i: n for n, i in enumerate(usados)}
    return {"verts": [punto(me.vertices[i].co) for i in usados], "aristas": [(nuevo[a], nuevo[b]) for a, b in aristas],
            "simplificada": False}


def _restriccion(pb, c):
    d = {"hueso": pb.name, "tipo": c.type, "nombre": c.name, "influencia": round(getattr(c, "influence", 1.0), 4),
         "apagada": bool(getattr(c, "mute", False))}
    t = getattr(c, "target", None)
    if t is not None:
        d["objetivo"] = t.name
        sub = getattr(c, "subtarget", "")
        if sub:
            d["sub"] = sub
    if c.type == "IK":
        d["cadena"] = c.chain_count
        if c.pole_target:
            d["polo"] = c.pole_target.name
            d["polo_sub"] = c.pole_subtarget
            d["polo_angulo"] = round(c.pole_angle, 5)
        d["estirar"] = bool(c.use_stretch)
    elif c.type in ("COPY_ROTATION", "COPY_LOCATION", "COPY_SCALE"):
        d["ejes"] = [bool(c.use_x), bool(c.use_y), bool(c.use_z)]
        d["invertir"] = [bool(getattr(c, "invert_x", False)), bool(getattr(c, "invert_y", False)), bool(getattr(c, "invert_z", False))]
        d["mezcla"] = getattr(c, "mix_mode", "")
    elif c.type == "LIMIT_ROTATION":
        d["limites"] = {e: [bool(getattr(c, "use_limit_" + e)), round(getattr(c, "min_" + e), 5), round(getattr(c, "max_" + e), 5)]
                        for e in ("x", "y", "z")}
    elif c.type == "SPLINE_IK":
        d["cadena"] = c.chain_count
    elif c.type == "ARMATURE":
        d["objetivos"] = [{"objetivo": x.target.name if x.target else "", "sub": x.subtarget, "peso": round(x.weight, 4)}
                          for x in c.targets]
    return d


def _drivers(ob):
    l = []
    ad = ob.animation_data
    for fc in (ad.drivers if ad else []):
        dr = fc.driver
        l.append({"ruta": fc.data_path, "expresion": dr.expression if dr.type == "SCRIPTED" else dr.type,
                  "variables": [{"nombre": v.name, "tipo": v.type,
                                 "objetivo": v.targets[0].id.name if v.targets and v.targets[0].id else "",
                                 "hueso": v.targets[0].bone_target if v.targets else ""} for v in dr.variables]})
    return l


def _mallas(ob, huesos_def):
    """Cajas por hueso: para cada malla movida por este Armature, a qué hueso le toca cada vértice."""
    W = ob.matrix_world
    inv = {b.name: (W @ b.matrix_local).inverted() for b in ob.data.bones}
    cajas = {}
    avisos = []
    shape = []
    total = 0
    for me_ob in bpy.data.objects:
        if me_ob.type != "MESH" or me_ob.hide_get():
            continue
        usa = me_ob.parent == ob or any(m.type == "ARMATURE" and m.object == ob for m in me_ob.modifiers)
        if not usa:
            continue
        me = me_ob.data
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks[1:]:
                shape.append({"malla": me_ob.name, "nombre": kb.name, "valor": round(kb.value, 4),
                              "min": kb.slider_min, "max": kb.slider_max})
        Wm = me_ob.matrix_world
        color = list(me_ob.color[:3])
        if me.materials and me.materials[0]:
            try:
                color = list(me.materials[0].diffuse_color[:3])
            except Exception:
                pass
        fijo = me_ob.parent_bone if me_ob.parent == ob and me_ob.parent_type == "BONE" else None
        nombres = {g.index: g.name for g in me_ob.vertex_groups}
        paso = max(1, len(me.vertices) // MAX_VERTICES)
        for i in range(0, len(me.vertices), paso):
            v = me.vertices[i]
            h = fijo
            if not h:
                mejor = 0.0
                for g in v.groups:
                    n = nombres.get(g.group)
                    if n in huesos_def and g.weight > mejor:
                        mejor, h = g.weight, n
            if not h or h not in inv:
                continue
            p = inv[h] @ (Wm @ v.co)
            c = cajas.setdefault(h, {"lo": p.copy(), "hi": p.copy(), "color": color, "n": 0})
            c["lo"] = Vector((min(c["lo"].x, p.x), min(c["lo"].y, p.y), min(c["lo"].z, p.z)))
            c["hi"] = Vector((max(c["hi"].x, p.x), max(c["hi"].y, p.y), max(c["hi"].z, p.z)))
            c["n"] += 1
            total += 1
    salida = []
    for h, c in cajas.items():
        if c["n"] < 3:
            continue
        # mallas de pocos vértices (un cubo para dos huesos) dejan cajas planas: la caja abarca su hueso entero
        largo = ob.data.bones[h].length
        for p in (Vector((0, 0, 0)), Vector((0, largo, 0))):
            c["lo"] = Vector((min(c["lo"].x, p.x), min(c["lo"].y, p.y), min(c["lo"].z, p.z)))
            c["hi"] = Vector((max(c["hi"].x, p.x), max(c["hi"].y, p.y), max(c["hi"].z, p.z)))
        centro = (c["lo"] + c["hi"]) / 2
        tam = c["hi"] - c["lo"]
        salida.append({"hueso": h, "centro": _v(centro), "tam": [round(abs(x), 5) for x in (K @ tam)], "color": c["color"]})
    if not salida:
        avisos.append("sin_mallas")
    return salida, shape, avisos


def exportar(nombre=None, actor=None):
    ob = bpy.data.objects.get(nombre) if nombre else None
    if ob is None:
        x = bpy.context.view_layer.objects.active
        ob = x if x and x.type == "ARMATURE" else None
    if ob is None:
        arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        ob = arms[0] if len(arms) == 1 else None
    if ob is None or ob.type != "ARMATURE":
        raise ValueError("Elige un Armature en Blender")
    if actor == "*":
        actor = ob.name
    if actor:
        # rivet lo va a armar en Studio con este nombre: queda emparejado para mandar y traer tomas
        for o in bpy.data.objects:
            if o is not ob and o.get("rivet_actor") == actor:
                del o["rivet_actor"]
        ob["rivet_actor"] = actor
        if "rivet_c1" in ob:
            del ob["rivet_c1"]
    W = ob.matrix_world
    arm = ob.data
    huesos = []
    colecciones = {}
    try:
        for bc in arm.collections_all:
            colecciones[bc.name] = {"visible": bool(bc.is_visible), "huesos": [b.name for b in bc.bones]}
    except AttributeError:
        pass
    for b in arm.bones:
        pb = ob.pose.bones[b.name]
        M = W @ b.matrix_local
        huesos.append({
            "n": b.name,
            "papa": b.parent.name if b.parent else None,
            "cf": a_roblox(M),
            "cabeza": _v(W @ b.head_local),
            "cola": _v(W @ b.tail_local),
            "largo": round(b.length * W.to_scale().y, 5),
            "deforma": bool(b.use_deform),
            "forma": _forma(pb, b.length),
            "oculto": bool(b.hide),
            "rotacion": pb.rotation_mode,
            "colecciones": [bc.name for bc in getattr(b, "collections", [])],
        })
    restricciones = [_restriccion(pb, c) for pb in ob.pose.bones for c in pb.constraints]
    deforman = {b.name for b in arm.bones if b.use_deform}
    mallas, shape, avisos = _mallas(ob, deforman)
    return {"nombre": ob.name, "huesos": huesos, "restricciones": restricciones, "drivers": _drivers(ob),
            "colecciones": colecciones, "mallas": mallas, "shape_keys": shape, "avisos": avisos,
            "objeto": a_roblox(W)}
