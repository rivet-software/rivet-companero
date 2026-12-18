# rivet · tu rig de Blender para Roblox Studio.
# exportar(nombre) lee un Armature y regresa todo lo que rivet necesita para armarlo en Studio:
#   · huesos (en su pose de descanso, nunca la pose de ahora), papás, cuáles deforman y sus colecciones;
#   · la forma de cada control (custom shape) simplificada, para dibujarla en Studio y agarrarla con el mouse;
#   · restricciones (IK, copiar giro/posición/todo, mirar, límites, pegado a, armature…) con su objetivo e influencia;
#   · drivers (los sencillos ya convertidos a fórmula de rivet) y shape keys (solo pasan las de cara con nombre de Roblox);
#   · las mallas como cajas por hueso (cada vértice cuenta para el hueso que más lo mueve).
# Las medidas ya van en el espacio de Roblox (1 unidad = 1 stud, Y arriba).
import math
import re
import bpy
from mathutils import Vector, Matrix
from .conversion import K, a_roblox, ejes, eje_rivet, orden_rivet
from .idioma import T

MAX_ARISTAS = 600
MAX_VERTICES = 250000


def _v(p):
    q = K @ p
    return [round(q.x, 5), round(q.y, 5), round(q.z, 5)]


def _forma(pb, largo, O=None):
    """La forma del control, en el marco de rivet (O: el giro que lleva el hueso a lo largo de su pieza)."""
    O3 = O.to_3x3() if O is not None else Matrix.Identity(3)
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
        return _v(O3 @ p)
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


def _lado_polo(pb, c):
    """¿El polo del IK está enfrente o atrás de la rodilla? (en descanso; el frente de rivet es -Y del Armature)"""
    ob = pb.id_data
    try:
        rodilla = pb.parent.bone.head_local if pb.parent is not None else pb.bone.head_local
        pt = c.pole_target
        if pt == ob and c.pole_subtarget in ob.data.bones:
            polo = ob.data.bones[c.pole_subtarget].head_local
        else:
            polo = ob.matrix_world.inverted() @ pt.matrix_world.translation
        if abs(polo.y - rodilla.y) < 1e-4:
            return None
        return "frente" if polo.y < rodilla.y else "atras"
    except (AttributeError, KeyError, TypeError):
        return None


def _polo_dir(pb, c, E):
    """Hacia dónde apunta al polo el primer hueso de la cadena (eso dice Pole Angle), en los ejes de su marco de rivet.
    Con eso rivet dobla la rodilla hacia el mismo lado que tu rig, aunque en descanso no esté de ese lado."""
    b, n = pb, 1
    while b.parent is not None and (c.chain_count == 0 or n < c.chain_count):
        b, n = b.parent, n + 1
    v = Vector((math.cos(c.pole_angle), 0.0, math.sin(c.pole_angle)))
    O = E.get(b.name)
    if O is not None:
        v = O.to_3x3() @ v
    return [round(-v.x, 6), round(v.z, 6), round(v.y, 6)]


def candados(pb):
    """Los candados de giro que pusiste tú (los que pone rivet a las piernas con IK no cuentan), en los ejes del
    marco de rivet (el hueso puede ir girado a lo largo de su pieza)."""
    if pb.get("rivet_candado") or (all(pb.lock_location) and all(pb.lock_rotation) and pb.lock_rotation_w):
        return [False, False, False]
    E = ejes(pb.id_data)
    r = [False, False, False]
    for i, x in enumerate(pb.lock_rotation):
        r[eje_rivet(E, pb.name, i)[0]] = bool(x)
    return r


_TIPO_ASA = {"AUTO": "a", "VECTOR": "v", "ALIGNED": "l", "FREE": "f"}


def _curva(arm, cu):
    """La curva de un Spline IK para rivet: sus puntos (y manijas) en el mundo, en coordenadas de Roblox,
    y de qué hueso cuelga cada punto (modificador Hook o curva emparentada a un hueso)."""
    if cu is None or cu.type != "CURVE" or not cu.data.splines:
        return None
    sp = cu.data.splines[0]
    M = cu.matrix_world
    # el hueso de cada vértice (en una Bézier cada punto son 3: manija izq., punto, manija der.)
    hueso_de = {}
    for md in cu.modifiers:
        if md.type == "HOOK" and md.object == arm and md.subtarget in arm.data.bones:
            for i in md.vertex_indices:
                hueso_de[i] = md.subtarget
    papa = cu.parent_bone if (cu.parent == arm and cu.parent_type == "BONE" and cu.parent_bone in arm.data.bones) else None
    if papa:
        # en descanso (si no, cada pose cambiaría la curva): emparentar a un hueso cuelga de su cola
        from mathutils import Matrix
        bn = arm.data.bones[papa]
        M = arm.matrix_world @ bn.matrix_local @ Matrix.Translation((0, bn.length, 0)) @ cu.matrix_parent_inverse @ cu.matrix_basis
    pts = []
    if sp.type == "BEZIER":
        # los índices de los vértices cuentan todas las splines de antes
        for i, bp in enumerate(sp.bezier_points):
            h = hueso_de.get(i * 3 + 1) or papa
            # (con el tipo de cada asa: las AUTO y VECTOR Blender las vuelve a calcular cuando el Hook mueve un punto,
            # y rivet hace lo mismo; si no, con la curva colgada de un hueso que se mueve, la curva quedaba distinta)
            pts.append({"p": _v(M @ bp.co), "a": _v(M @ bp.handle_left), "b": _v(M @ bp.handle_right), "h": h,
                        "ta": _TIPO_ASA.get(bp.handle_left_type, "f"), "tb": _TIPO_ASA.get(bp.handle_right_type, "f")})
    else:
        for i, pt in enumerate(sp.points):
            h = hueso_de.get(i) or papa
            pts.append({"p": _v(M @ pt.co.xyz), "h": h})
    return pts if len(pts) >= 2 else None


def _ejes3(E, n, xs, inv=None):
    """Tres valores por eje de este hueso -> por eje del marco de rivet (inv: los que se voltean si el eje va al revés)."""
    r = list(xs)
    for i, x in enumerate(xs):
        j, s = eje_rivet(E, n, i)
        r[j] = (not x) if (inv and s < 0) else x
    return r


_TRACK = {"TRACK_X": (0, 1), "TRACK_Y": (1, 1), "TRACK_Z": (2, 1),
          "TRACK_NEGATIVE_X": (0, -1), "TRACK_NEGATIVE_Y": (1, -1), "TRACK_NEGATIVE_Z": (2, -1)}
_TRACK_DE = {v: k for k, v in _TRACK.items()}


def _restriccion(pb, c):
    E = ejes(pb.id_data)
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
            d["polo_dir"] = _polo_dir(pb, c, E)
            lado = _lado_polo(pb, c)
            if lado:
                d["polo_lado"] = lado
        d["estirar"] = bool(c.use_stretch)
    elif c.type in ("COPY_ROTATION", "COPY_LOCATION", "COPY_SCALE"):
        ej = [bool(c.use_x), bool(c.use_y), bool(c.use_z)]
        iv = [bool(getattr(c, "invert_x", False)), bool(getattr(c, "invert_y", False)), bool(getattr(c, "invert_z", False))]
        # (en espacio local, los ejes son los del hueso: van a los del marco de rivet)
        if getattr(c, "owner_space", "") == "LOCAL":
            sig = [eje_rivet(E, pb.name, i)[1] for i in range(3)]
            ej2 = _ejes3(E, pb.name, ej)
            iv2 = [False, False, False]
            for i in range(3):
                j, sg = eje_rivet(E, pb.name, i)
                iv2[j] = iv[i] if sg > 0 else iv[i]
            ej, iv = ej2, iv2
        d["ejes"] = ej
        d["invertir"] = iv
        d["mezcla"] = getattr(c, "mix_mode", "")
        # rivet copia giro en modo Add, espacio local; otro modo/espacio pasa, pero parecido (se avisa)
        d["espacio"] = [getattr(c, "owner_space", ""), getattr(c, "target_space", "")]
        if c.type == "COPY_LOCATION":
            d["suma"] = bool(getattr(c, "use_offset", False))
            d["cabeza_cola"] = round(getattr(c, "head_tail", 0.0), 4)
    elif c.type == "LIMIT_ROTATION":
        lim = {}
        for i, e in enumerate(("x", "y", "z")):
            j, sg = eje_rivet(E, pb.name, i)
            mn, mx = round(getattr(c, "min_" + e), 5), round(getattr(c, "max_" + e), 5)
            if sg < 0:
                mn, mx = -mx, -mn
            lim["xyz"[j]] = [bool(getattr(c, "use_limit_" + e)), mn, mx]
        d["limites"] = lim
        # el orden de los giros con el que mide (AUTO = el del hueso; si el hueso no usa euler, XYZ)
        orden = getattr(c, "euler_order", "AUTO")
        if orden == "AUTO":
            orden = pb.rotation_mode if pb.rotation_mode in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX") else "XYZ"
        d["orden"] = orden_rivet(E, pb.name, orden)
        d["espacio"] = [getattr(c, "owner_space", "")]
    elif c.type == "FLOOR":
        d["offset"] = round(c.offset, 5)
        d["piso_eje"] = c.floor_location
    elif c.type == "LIMIT_DISTANCE":
        d["distancia"] = round(c.distance, 5)
        d["modo"] = c.limit_mode
    elif c.type == "STRETCH_TO":
        d["cabeza_cola"] = round(getattr(c, "head_tail", 0.0), 4)
    elif c.type in ("DAMPED_TRACK", "TRACK_TO", "LOCKED_TRACK"):
        ta = _TRACK.get(getattr(c, "track_axis", ""))
        if ta:
            j, sg = eje_rivet(E, pb.name, ta[0])
            d["eje"] = _TRACK_DE[(j, int(ta[1] * sg))]
        else:
            d["eje"] = getattr(c, "track_axis", "")
        d["cabeza_cola"] = round(getattr(c, "head_tail", 0.0), 4)
    elif c.type == "SPLINE_IK":
        d["cadena"] = c.chain_count
        d["parejo"] = bool(c.use_even_divisions)
        d["fija"] = bool(c.use_chain_offset)
        d["ajuste"] = getattr(c, "y_scale_mode", "")
        d["grosor"] = getattr(c, "xz_scale_mode", "")
        cv = _curva(pb.id_data, c.target)
        if cv:
            d["curva"] = cv
            # cuántos pedacitos por tramo (Resolution): el Spline IK sigue la curva así de cortada
            d["res"] = int(getattr(getattr(c.target, "data", None), "resolution_u", 12) or 12)
    elif c.type == "ARMATURE":
        d["objetivos"] = [{"objetivo": x.target.name if x.target else "", "sub": x.subtarget, "peso": round(x.weight, 4)}
                          for x in c.targets]
    return d


# ---------------------------------------------------------------- drivers sencillos -> fórmula de rivet
# Un driver pasa si: mueve el giro (euler) de un hueso, lee UNA variable que es el giro o la posición local de otro
# hueso del mismo Armature, y su fórmula usa solo números, + - * / ** y funciones comunes.
# Ejes: el hueso de Blender va por su Y; en Studio su marco tiene ese Y en +Z (X -> -X, Y -> +Z, Z -> +Y).
EJE_A_RIVET = {0: ("X", -1.0), 1: ("Z", 1.0), 2: ("Y", 1.0)}
TIPO_A_RIVET = {"ROT_X": ("giroX", -1.0), "ROT_Y": ("giroZ", 1.0), "ROT_Z": ("giroY", 1.0),
                "LOC_X": ("posX", -1.0), "LOC_Y": ("posZ", 1.0), "LOC_Z": ("posY", 1.0)}
FUNCIONES = {"abs": ("abs(", ")"), "min": ("min(", ")"), "max": ("max(", ")"), "sqrt": ("sqrt(", ")"),
             "floor": ("floor(", ")"), "ceil": ("ceil(", ")"), "round": ("round(", ")"), "clamp": ("clamp(", ")"),
             "lerp": ("lerp(", ")"),
             # rivet usa grados en sin/cos/tan; Blender, radianes
             "sin": ("sin(57.29578*(", "))"), "cos": ("cos(57.29578*(", "))"), "tan": ("tan(57.29578*(", "))"),
             "radians": ("(0.01745329*(", "))"), "degrees": ("(57.29578*(", "))")}
_TOKEN = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)|([A-Za-z_][A-Za-z0-9_]*)|(\*\*|[-+*/%(),]))")


def _hueso_de_ruta(ruta):
    m = re.match(r'^pose\.bones\["(.+?)"\]\.(\w+)$', ruta or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def _formula(expr, var, k):
    """La fórmula de Blender como fórmula de rivet. var se vuelve (k*x). Regresa None si usa algo que rivet no tiene."""
    salida, pila, i = [], [], 0
    expr = expr.strip()
    while i < len(expr):
        m = _TOKEN.match(expr, i)
        if not m or m.end() == i:
            return None
        i = m.end()
        num, nombre, op = m.groups()
        if num is not None:
            salida.append(num if "e" not in num.lower() else ("%.10f" % float(num)))
        elif nombre is not None:
            sig = _TOKEN.match(expr, i)
            llama = sig is not None and sig.group(3) == "("
            if nombre == var and not llama:
                salida.append("(%s*x)" % repr(round(k, 8)))
            elif nombre == "pi" and not llama:
                salida.append("pi")
            elif llama and nombre in FUNCIONES:
                ab, cierra = FUNCIONES[nombre]
                salida.append(ab)
                pila.append(cierra)
                i = sig.end()
            else:
                return None
        elif op == "(":
            salida.append("(")
            pila.append(")")
        elif op == ")":
            if not pila:
                return None
            salida.append(pila.pop())
        elif op == "**":
            salida.append("^")
        else:
            salida.append(op)
    if pila:
        return None
    return "".join(salida)


def _driver_a_rivet(ob, fc):
    dr = fc.driver
    hueso, prop = _hueso_de_ruta(fc.data_path)
    if not hueso or hueso not in ob.pose.bones:
        return None, "no mueve un hueso"
    if prop != "rotation_euler":
        return None, "mueve %s (rivet solo gira con fórmulas)" % prop
    if len(dr.variables) != 1:
        return None, "usa %d variables (rivet usa una)" % len(dr.variables)
    v = dr.variables[0]
    t = v.targets[0] if v.targets else None
    fuente, tipo = None, None
    if v.type == "TRANSFORMS" and t:
        if t.id != ob or not t.bone_target:
            return None, "lee algo que no es un hueso de este rig"
        if t.transform_space not in ("LOCAL_SPACE", "TRANSFORM_SPACE"):
            return None, "lee el hueso en el espacio del mundo"
        fuente, tipo = t.bone_target, t.transform_type
    elif v.type == "SINGLE_PROP" and t and t.id == ob:
        m = re.match(r'^pose\.bones\["(.+?)"\]\.(rotation_euler|location)\[(\d)\]$', t.data_path or "")
        if not m:
            return None, "lee una propiedad que rivet no mide"
        fuente = m.group(1)
        tipo = ("ROT_" if m.group(2) == "rotation_euler" else "LOC_") + "XYZ"[int(m.group(3))]
    else:
        return None, "lee algo que rivet no mide"
    if fuente not in ob.pose.bones or tipo not in TIPO_A_RIVET:
        return None, "lee %s" % (tipo or "otra cosa").lower()
    E = ejes(ob)
    # (los ejes del hueso que lee y del que gira, en el marco de rivet: los huesos pueden ir a lo largo de su pieza)
    j, sgf = eje_rivet(E, fuente, "XYZ".index(tipo[-1]))
    tipo = tipo[:-1] + "XYZ"[j]
    jh, sgh = eje_rivet(E, hueso, fc.array_index)
    if dr.type == "SCRIPTED":
        expr = dr.expression
    elif dr.type in ("AVERAGE", "SUM", "MIN", "MAX"):
        expr = v.name
    else:
        return None, "tipo de driver %s" % dr.type
    cantidad, sf = TIPO_A_RIVET[tipo]
    k = sf * sgf * (0.01745329 if cantidad.startswith("giro") else 1.0)
    f = _formula(expr, v.name, k)
    if f is None:
        return None, "la fórmula usa algo que rivet no tiene"
    eje, sd = EJE_A_RIVET.get(jh, ("Y", 1.0))
    sd *= sgh
    texto = "%s*(%s)" % (repr(round(sd * 57.29578, 5)), f)
    if len(texto) > 200:
        return None, "la fórmula es muy larga"
    return {"hueso": hueso, "eje": eje, "fuente": fuente, "cantidad": cantidad, "expr": texto}, None


def _driver_de_rivet(fc):
    """Un driver que puso rivet (comps.py: su variable se llama "rivet"): no es tuyo."""
    try:
        return any(v.name.startswith("rivet") for v in fc.driver.variables)
    except AttributeError:
        return False


def bid(ob):
    """La marca de este Armature en este .blend. Lo que hiciste en Blender (una curva, un IK, límites) solo se quita
    en rivet si lo quitas en el .blend de donde vino: en otro .blend no existe y rivet lo arma ahí como suyo."""
    import uuid
    b = ob.get("rivet_bid")
    if not isinstance(b, str) or len(b) < 8:
        b = uuid.uuid4().hex[:16]
        ob["rivet_bid"] = b
    return b


def _drivers(ob):
    l = []
    ad = ob.animation_data
    for fc in (ad.drivers if ad else []):
        if _driver_de_rivet(fc):
            continue
        dr = fc.driver
        d = {"ruta": fc.data_path, "indice": fc.array_index, "expresion": dr.expression if dr.type == "SCRIPTED" else dr.type,
             "variables": [{"nombre": v.name, "tipo": v.type,
                            "objetivo": v.targets[0].id.name if v.targets and v.targets[0].id else "",
                            "hueso": v.targets[0].bone_target if v.targets else ""} for v in dr.variables]}
        d["hueso"] = _hueso_de_ruta(fc.data_path)[0] or fc.data_path
        try:
            r, motivo = _driver_a_rivet(ob, fc)
        except Exception as e:  # noqa: BLE001
            r, motivo = None, str(e)
        if r:
            d["rivet"] = r
        else:
            d["motivo"] = motivo
        l.append(d)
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


def exportar(nombre=None, actor=None, propio=False):
    """propio: un rig hecho en rivet (taller en vivo): sin los huesos ni las restricciones que puso rivet."""
    ob = bpy.data.objects.get(nombre) if nombre else None
    if ob is None:
        x = bpy.context.view_layer.objects.active
        ob = x if x and x.type == "ARMATURE" else None
    if ob is None:
        arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        ob = arms[0] if len(arms) == 1 else None
    if ob is None or ob.type != "ARMATURE":
        raise ValueError(T("Elige un Armature en Blender"))
    # este Armature lo armó rivet (el .blend de una toma o del taller), aunque el rig haya nacido en otro .blend tuyo: lo
    # que aquí no está no es que lo quitaste (antes rivet le borraba su IK al entrar en vivo con el taller)
    de_rivet = not actor and bool(ob.get("rivet_raiz0"))
    propio = propio or de_rivet
    # rivet se lleva el rig como está ahora: ya lo tiene
    try:
        if ob.mode != "EDIT":
            ob["rivet_firma_rivet"] = firma(ob)
    except Exception:  # noqa: BLE001
        pass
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
    E = ejes(ob)
    from . import jalar
    nuestros = jalar.escondidos(ob)
    for b in arm.bones:
        if propio and b.name.startswith("rivet"):
            continue
        pb = ob.pose.bones[b.name]
        O = E.get(b.name)
        # (el marco de rivet: sin el giro que lleva el hueso a lo largo de su pieza)
        M = W @ b.matrix_local @ (O.transposed() if O is not None else Matrix.Identity(4))
        # la punta del hueso en el marco de rivet (Roblox): rivet la usa para IK, Mirar, Curva…
        pv = (O.to_3x3() if O is not None else Matrix.Identity(3)) @ Vector((0, b.length * W.to_scale().y, 0))
        huesos.append({
            "punta": [round(x, 5) for x in (K @ pv)],
            "n": b.name,
            # su código fijo de rivet (si vino de rivet): así rivet sabe qué pieza es aunque lo renombres aquí
            "id": str(b["rivet_id"]) if b.get("rivet_id") else None,
            "papa": b.parent.name if b.parent and not (propio and b.parent.name.startswith("rivet")) else None,
            "cf": a_roblox(M),
            "cabeza": _v(W @ b.head_local),
            "cola": _v(W @ b.tail_local),
            "largo": round(b.length * W.to_scale().y, 5),
            "deforma": bool(b.use_deform),
            "forma": _forma(pb, b.length, O),
            # (los que esconde el addon en una toma no cuentan: no los escondiste tú)
            "oculto": bool(b.hide or getattr(pb, "hide", False)) and b.name not in nuestros,
            "rotacion": orden_rivet(E, b.name, pb.rotation_mode),
            "colecciones": [bc.name for bc in getattr(b, "collections", [])],
            "tipo": str(b.get("rivet_tipo") or "") or None,
            # conectado a la punta de su papá (Alt+P «Disconnect» lo suelta): rivet lo pone igual
            "conectado": bool(b.use_connect),
            # Transform › candados de giro: esos ejes no giran (rivet los quita de su Movimiento)
            "candados": candados(pb),
        })
    restricciones = [_restriccion(pb, c) for pb in ob.pose.bones for c in pb.constraints
                     if c.name != TEMPORAL and not (propio and (pb.name.startswith("rivet") or c.name.startswith("rivet")))]
    deforman = {b.name for b in arm.bones if b.use_deform}
    mallas, shape, avisos = _mallas(ob, deforman)
    return {"nombre": ob.name, "huesos": huesos, "restricciones": restricciones, "drivers": _drivers(ob),
            "colecciones": colecciones, "mallas": mallas, "shape_keys": shape, "avisos": avisos,
            "objeto": a_roblox(W), "bid": bid(ob), "deRivet": de_rivet}


# ---------------------------------------------------------------- el rig en vivo (Blender -> rivet)
# Una firma de lo que es el rig (huesos en descanso, de quién cuelgan, restricciones y drivers), sin la pose ni las
# mallas. Si cambia, rivet pide /rig otra vez y pone al día su modelo (Blender manda).
# la que Blender pone solo mientras arrastras un hueso con IK (y quita al soltar): no es tuya ni cambia el rig
TEMPORAL = "TempConstraint"


def firma(ob):
    import json
    import zlib
    arm = ob.data
    partes = []
    # (lo que pone rivet, huesos y restricciones que empiezan con "rivet", no cuenta: así rivet no se avisa a sí mismo)
    for b in arm.bones:
        if b.name.startswith("rivet"):
            continue
        M = b.matrix_local
        partes.append([b.name, b.parent.name if b.parent else "", [round(x, 4) for fila in M for x in fila], round(b.length, 4),
                       bool(b.use_deform), str(b.get("rivet_tipo") or ""), bool(b.use_connect)])
    for pb in ob.pose.bones:
        if pb.name.startswith("rivet"):
            continue
        partes.append([pb.name, pb.rotation_mode, candados(pb),
                       [_restriccion(pb, c) for c in pb.constraints if not c.name.startswith("rivet") and c.name != TEMPORAL]])
    ad = ob.animation_data
    for fc in (ad.drivers if ad else []):
        if _driver_de_rivet(fc):
            continue
        dr = fc.driver
        partes.append([fc.data_path, fc.array_index, dr.type, dr.expression,
                       [[v.name, v.type, [(t.id.name if t.id else "", t.bone_target, t.transform_type, t.transform_space, t.data_path)
                                         for t in v.targets]] for v in dr.variables]])
    partes.append([round(x, 4) for fila in ob.matrix_world for x in fila])
    return "%08x" % (zlib.crc32(json.dumps(partes, sort_keys=True, default=str).encode("utf-8")) & 0xFFFFFFFF)


_vistas = {}


def vigilar():
    """Los Armatures que vinieron de rivet o fueron a rivet y cuyo rig cambió desde la última vez. Regresa sus nombres."""
    cambiados = []
    vivos = set()
    for ob in bpy.data.objects:
        if ob.type != "ARMATURE" or not ob.get("rivet_actor"):
            continue
        # (antes de ver si está en Edit Mode: si no, al entrar se olvidaba la firma y al salir no se notaba el cambio)
        vivos.add(ob.name)
        if ob.mode == "EDIT":
            continue  # en Edit Mode los huesos se ponen al día al salir
        try:
            f = firma(ob)
        except Exception:  # noqa: BLE001
            continue
        # (también guardada en el objeto: si el addon se recarga, un cambio hecho mientras tanto no se pierde)
        antes = _vistas.get(ob.name) or ob.get("rivet_firma_vista")
        _vistas[ob.name] = f
        if ob.get("rivet_firma_vista") != f:
            ob["rivet_firma_vista"] = f
        if antes is not None and antes != f:
            cambiados.append(ob.name)
    for n in list(_vistas):
        if n not in vivos:
            del _vistas[n]
    return cambiados


# ---------------------------------------------------------------- la malla de verdad (Blender -> rivet)
# Cada malla que mueve este Armature, en su descanso, ya en el espacio de Roblox: puntos, triángulos (con normales por
# esquina), color de cada triángulo (su material) y hasta 4 huesos por punto con su peso. rivet la arma con EditableMesh,
# te la enseña pegada a tu rig y la sube a Roblox solo si le das Subir.
MAX_TRIANGULOS = 20000  # lo más que acepta Roblox en una malla


def _color_material(mat, ob):
    # el color del material: su Base Color; si esa no se tocó (o lleva una imagen), el color con que se ve en el visor
    if mat is None:
        return list(ob.color[:3])
    try:
        vista = list(mat.diffuse_color[:3])
        if mat.use_nodes and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    entrada = n.inputs["Base Color"]
                    c = list(entrada.default_value[:3])
                    sin_tocar = all(abs(x - 0.8) < 1e-3 for x in c)
                    if entrada.is_linked or (sin_tocar and not all(abs(x - 0.8) < 1e-3 for x in vista)):
                        return vista
                    return c
        return vista
    except Exception:  # noqa: BLE001
        return [0.8, 0.8, 0.8]


LADO_TEXTURA = 1024  # lo más grande que acepta una imagen editable de Roblox


def _imagen_material(mat):
    """(imagen, nombre del mapa UV o None) de lo que está conectado al Base Color del material."""
    if mat is None or not mat.use_nodes or not mat.node_tree:
        return None, None
    nodos = mat.node_tree.nodes
    pend = [n.inputs["Base Color"] for n in nodos if n.type == "BSDF_PRINCIPLED"]
    if not pend:
        pend = [i for n in nodos if n.type in {"BSDF_DIFFUSE", "EMISSION"} for i in n.inputs if i.name == "Color"]
    vistos = set()
    while pend:
        ent = pend.pop(0)
        for l in ent.links:
            n = l.from_node
            if n.name in vistos:
                continue
            vistos.add(n.name)
            if n.type == "TEX_IMAGE":
                if n.image is None or n.image.size[0] == 0:
                    continue
                uv = None
                v = n.inputs["Vector"]
                if v.is_linked and v.links[0].from_node.type == "UVMAP":
                    uv = v.links[0].from_node.uv_map or None
                return n.image, uv
            pend += [i for i in n.inputs if i.is_linked]
    return None, None


def _pixeles(img, ancho, alto):
    """La imagen a ese tamaño: arreglo alto x ancho x 4 (0 a 255), con la primera fila arriba."""
    import numpy as np
    w, h = img.size
    ch = img.channels
    a = np.empty(w * h * ch, dtype=np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, ch)[::-1]
    if ch < 3:
        a = np.repeat(a[:, :, :1], 3, axis=2)
    a = np.clip(a[:, :, :3], 0.0, 1.0)
    if img.is_float:  # las de 32 bits vienen lineales
        a = np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055)
    if (w, h) != (ancho, alto):
        # promedio por zonas al achicar; el punto más cercano al agrandar
        for eje, (de, hacia) in enumerate(((h, alto), (w, ancho))):
            if hacia < de:
                cortes = (np.arange(hacia) * de) // hacia
                cuantos = np.diff(np.append(cortes, de)).astype(np.float32)
                a = np.add.reduceat(a, cortes, axis=eje) / cuantos.reshape((-1, 1, 1) if eje == 0 else (1, -1, 1))
            elif hacia > de:
                a = np.take(a, (np.arange(hacia) * de) // hacia, axis=eje)
    r = np.full((alto, ancho, 4), 255, dtype=np.uint8)
    r[:, :, :3] = np.round(a * 255)
    return r


def _zstd(crudo):
    try:
        import zstandard
        return zstandard.ZstdCompressor(level=6).compress(crudo)
    except ImportError:
        pass
    # sin la librería: el mismo formato pero sin comprimir
    import struct
    r = [b"\x28\xb5\x2f\xfd\xa0", struct.pack("<I", len(crudo))]
    for i in range(0, len(crudo), 131072):
        b = crudo[i:i + 131072]
        r.append(struct.pack("<I", (len(b) << 3) | (1 if i + 131072 >= len(crudo) else 0))[:3])
        r.append(b)
    return b"".join(r)


def _textura(me, texturas):
    """Junta las imágenes de los materiales de la malla en una sola (Roblox acepta una por malla).
    Regresa (número de textura, uvs por esquina, materiales con imagen, ¿se repite?) o None si no lleva."""
    import base64
    import numpy as np
    if not me.uv_layers:
        return None
    de_mat = [_imagen_material(m) for m in me.materials]
    usados = {min(lt.material_index, len(de_mat) - 1) for lt in me.loop_triangles} if de_mat else set()
    con = [i for i in sorted(usados) if de_mat[i][0] is not None]
    if not con:
        return None
    imgs = []
    for i in con:
        if de_mat[i][0] not in imgs:
            imgs.append(de_mat[i][0])
    lisos = len(con) < len(usados)
    celdas = len(imgs) + (1 if lisos else 0)
    clave = (tuple(i.name for i in imgs), lisos)
    lado = 1
    while lado * lado < celdas:
        lado += 1
    if celdas == 1:
        w, h = imgs[0].size
        f = min(1.0, LADO_TEXTURA / max(w, h))
        W, H = max(1, round(w * f)), max(1, round(h * f))
    else:
        W = H = min(LADO_TEXTURA, max(max(i.size) for i in imgs) * lado)
    celda = W // lado
    num = next((k for k, t in enumerate(texturas) if t["_clave"] == clave), None)
    if num is None:
        if celdas == 1:
            px = _pixeles(imgs[0], W, H)
        else:
            px = np.full((H, W, 4), 255, dtype=np.uint8)
            for k, im in enumerate(imgs):
                f, c = divmod(k, lado)
                px[f * celda:(f + 1) * celda, c * celda:(c + 1) * celda] = _pixeles(im, celda, celda)
        num = len(texturas)
        texturas.append({"_clave": clave, "nombre": imgs[0].name, "ancho": W, "alto": H,
                         "datos": base64.b64encode(_zstd(px.tobytes())).decode("ascii")})
    activo = next((l for l in me.uv_layers if l.active_render), me.uv_layers[0])
    capas = {i: (me.uv_layers.get(de_mat[i][1]) if de_mat[i][1] else None) or activo for i in con}
    blanco = divmod(len(imgs), lado)
    uvs, repite = [], False
    for lt in me.loop_triangles:
        i = min(lt.material_index, len(de_mat) - 1)
        if i not in capas:
            uvs += [round((blanco[1] + 0.5) * celda / W, 5), round((blanco[0] + 0.5) * celda / H, 5)] * 3
            continue
        p = [capas[i].uv[li].vector for li in lt.loops]
        p = [(v[0], 1.0 - v[1]) for v in p]
        if celdas > 1:
            f, c = divmod(imgs.index(de_mat[i][0]), lado)
            q = []
            for e in (0, 1):
                m = sum(v[e] for v in p) / 3
                base = m // 1.0
                vals = [v[e] - base for v in p]
                if min(vals) < -0.02 or max(vals) > 1.02:
                    repite = True
                q.append([min(max(x, 0.0), 1.0) for x in vals])
            # medio píxel hacia adentro, para que no se asome el color del vecino
            p = [((c * celda + 0.5 + q[0][k] * (celda - 1)) / W, (f * celda + 0.5 + q[1][k] * (celda - 1)) / H) for k in range(3)]
        for v in p:
            uvs += [round(v[0], 5), round(v[1], 5)]
    return num, uvs, con, repite


def malla_real(nombre=None):
    ob = bpy.data.objects.get(nombre) if nombre else None
    if ob is None or ob.type != "ARMATURE":
        raise ValueError(T("Elige un Armature en Blender"))
    W = ob.matrix_world
    deforman = {b.name for b in ob.data.bones if b.use_deform}
    huesos = {}
    for b in ob.data.bones:
        if b.name in deforman:
            huesos[b.name] = a_roblox(W @ b.matrix_local)
    antes = ob.data.pose_position
    ob.data.pose_position = "REST"  # la malla en descanso (como la pone el rig)
    salida, avisos, texturas = [], [], []
    try:
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        for me_ob in bpy.data.objects:
            if me_ob.type != "MESH" or me_ob.hide_get():
                continue
            usa = me_ob.parent == ob or any(m.type == "ARMATURE" and m.object == ob for m in me_ob.modifiers)
            if not usa:
                continue
            ev = me_ob.evaluated_get(dg)
            me = ev.to_mesh()
            try:
                me.calc_loop_triangles()
                n_tri = len(me.loop_triangles)
                if n_tri == 0:
                    continue
                if n_tri > MAX_TRIANGULOS:
                    avisos.append(T("{}: {} triángulos (Roblox acepta hasta {}). Bájale con Decimate", me_ob.name, n_tri, MAX_TRIANGULOS))
                    continue
                Wm = me_ob.matrix_world
                N3 = Wm.to_3x3().inverted_safe().transposed()
                # a qué huesos pertenece cada punto (los grupos del objeto original: el evaluado los conserva)
                fijo = me_ob.parent_bone if me_ob.parent == ob and me_ob.parent_type == "BONE" else None
                nombres = {g.index: g.name for g in me_ob.vertex_groups}
                puntos, pesos = [], []
                for v in me.vertices:
                    puntos += _v(Wm @ v.co)
                    if fijo:
                        pesos.append([[fijo, 1.0]])
                        continue
                    gs = sorted(((nombres.get(g.group), g.weight) for g in v.groups
                                 if nombres.get(g.group) in deforman and g.weight > 0.001), key=lambda x: -x[1])[:4]
                    t = sum(w for _n, w in gs)
                    pesos.append([[n, round(w / t, 4)] for n, w in gs] if t > 0 else [])
                # puntos sin hueso (la malla solo colgada del Armature): van con el hueso de la raíz
                raiz = next((b.name for b in ob.data.bones if b.name in deforman and not (b.parent and b.parent.name in deforman)), None)
                if raiz:
                    pesos = [p if p else [[raiz, 1.0]] for p in pesos]
                mats = [_color_material(m, me_ob) for m in me.materials] or [list(me_ob.color[:3])]
                tris, normales, colores = [], [], []
                for lt in me.loop_triangles:
                    tris += list(lt.vertices)
                    for li in lt.loops:
                        nn = (N3 @ me.corner_normals[li].vector).normalized() if hasattr(me, "corner_normals") else (N3 @ me.loops[li].normal).normalized()
                        normales += [round(x, 4) for x in (K @ nn)]
                    colores.append(min(lt.material_index, len(mats) - 1))
                tx = None
                try:
                    tx = _textura(me, texturas)
                except Exception as e:  # noqa: BLE001 (sin textura, la malla llega con sus colores)
                    avisos.append(T("{}: no pude leer su textura ({})", me_ob.name, e))
                if tx:
                    for i in tx[2]:
                        mats[i] = [1.0, 1.0, 1.0]
                    if tx[3]:
                        avisos.append(T("{}: una de sus texturas se repite y lleva varias. Para verla igual, hornéala en una sola (Bake)", me_ob.name))
                salida.append({"nombre": me_ob.name, "puntos": [round(x, 5) for x in puntos], "pesos": pesos,
                               "tris": tris, "normales": normales, "color": colores,
                               "materiales": [[round(c, 4) for c in m] for m in mats],
                               **({"textura": tx[0], "uvs": tx[1]} if tx else {})})
            finally:
                ev.to_mesh_clear()
    finally:
        ob.data.pose_position = antes
        bpy.context.view_layer.update()
    if not salida and not avisos:
        avisos.append(T("Ese Armature no mueve ninguna malla"))
    return {"armadura": ob.name, "huesos": huesos, "mallas": salida, "avisos": avisos,
            "texturas": [{k: v for k, v in t.items() if k != "_clave"} for t in texturas]}
