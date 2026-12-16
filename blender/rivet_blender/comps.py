# rivet · los Comportamientos y el Movimiento de un rig hecho en rivet, armados en Blender (rivet -> Blender).
# rivet manda en cada personaje entrada.comps = [ {t, hueso, ...}, ... ]:
#   · placa  {obj, n, w, color, tam, dib}: las n piezas de arriba de `hueso` se doblan (IK) para que su articulación
#     llegue a la cabeza del hueso `obj` (la placa), y `hueso` gira como la placa;
#   · ik     {obj, n, punta, w}: la punta de `hueso` llega a la cabeza de `obj` (cadena de n huesos, él incluido);
#   · mirar  {obj, punta, w}: el largo de `hueso` (de su articulación a su punta) apunta a la cabeza de `obj`;
#   · copiar {de, ejes, inv, espejo, k, w}: copia el giro de `de` (en local, sumado);
#   · mov    {lib, lim, orden}: por qué ejes gira y hasta dónde (Limit Rotation).
# Como el IK de las piernas (animacion.poner_ik_r15): la cadena que se dobla es una cadena escondida con sus huesos
# de articulación a articulación, y los huesos de rivet se pegan a ella. Así las claves que van y vienen siguen
# siendo las de los Motor6D. Todo lo que pone este archivo se llama "rivet c…" y se rehace cuando cambia.
import json
import bpy
from mathutils import Vector
from .conversion import K, de_roblox, ejes, eje_hueso, orden_hueso

PREF_CAD = "rivet c· "      # cadena escondida (de articulación a articulación)
PREF_BLQ = "rivet cb· "     # el hueso de rivet pegado a la cadena
PREF_GIRO = "rivet cg· "    # la punta girando como su placa
PREF_POLO = "rivet cp· "    # hacia dónde se dobla la rodilla (enfrente; cadenas de 2)
RESTR = "rivet comp"        # nombre de las restricciones de aquí

# ejes de rivet (Studio) -> ejes del hueso en Blender (al revés de BlenderVivo.compDeBlender)
EJE = {"X": "x", "Y": "z", "Z": "y"}


def _es_mio(nombre):
    return any(nombre.startswith(x) for x in (PREF_CAD, PREF_BLQ, PREF_GIRO, PREF_POLO))


def _orden(o):
    """Orden de giros de rivet -> el de Blender (BlenderVivo.ordenDeB al revés)."""
    if not isinstance(o, str) or len(o) != 3 or any(c not in "XYZ" for c in o):
        return "XYZ"
    return "".join({"X": "X", "Y": "Z", "Z": "Y"}[c] for c in o)[::-1]


def quitar(ob):
    """Quita lo que puso este archivo (restricciones y huesos)."""
    for pb in ob.pose.bones:
        for k in [k for k in pb.constraints if k.name.startswith(RESTR)]:
            pb.constraints.remove(k)
    her = json.loads(ob.get("rivet_comps_heredar") or "[]")
    if any(_es_mio(b.name) for b in ob.data.bones) or her:
        bpy.ops.object.mode_set(mode="EDIT")
        eb = ob.data.edit_bones
        for b in [b for b in eb if _es_mio(b.name)]:
            eb.remove(b)
        for n in her:
            if n in eb:
                eb[n].use_inherit_rotation = True
        bpy.ops.object.mode_set(mode="OBJECT")
        ob["rivet_comps_heredar"] = "[]"


def _cadena(eb, tip, n):
    """La pieza `tip` y sus n-1 papás (de arriba a abajo)."""
    xs = []
    b = eb.get(tip)
    while b is not None and len(xs) < n and not b.name.startswith("rivet "):
        xs.insert(0, b.name)
        b = b.parent
    return xs


def _hacer_cadena(eb, reales, cola, frente):
    """Cadena escondida: un hueso por pieza, de su articulación a la siguiente (el último hasta `cola`).
    Regresa el nombre del último."""
    pts = [eb[r].head.copy() for r in reales] + [cola]
    # derecha del todo: las articulaciones de en medio un pelito al frente (si no, el IK no sabe a dónde doblar)
    if len(reales) >= 2:
        u = (pts[-1] - pts[0])
        if u.length > 1e-6:
            u.normalize()
            if all(((p - pts[0]) - u * (p - pts[0]).dot(u)).length < 0.01 for p in pts[1:-1]):
                for i in range(1, len(pts) - 1):
                    pts[i] = pts[i] + frente * 0.01
    papa = eb[reales[0]].parent
    ultimo = None
    for i, r in enumerate(reales):
        c = eb.new(PREF_CAD + r)
        c.head, c.tail = pts[i], pts[i + 1]
        if (c.tail - c.head).length < 1e-4:
            c.tail = c.head + Vector((0, 0, 0.05))
        c.parent = papa
        c.use_connect = False
        c.use_deform = False
        bl = eb.new(PREF_BLQ + r)
        bl.head, bl.tail, bl.roll = eb[r].head.copy(), eb[r].tail.copy(), eb[r].roll
        bl.parent = c
        bl.use_deform = False
        papa = c
        ultimo = c.name
    return ultimo


def _polo(eb, reales, cola, frente, papa, h):
    """La rodilla se dobla hacia enfrente (como rivet): un polo 1.5 enfrente de la pierna, hijo de la placa."""
    a = eb[reales[0]].head
    po = eb.new(PREF_POLO + h)
    po.head = (a + cola) / 2 + frente * 1.5
    po.tail = po.head + frente * 0.3
    po.parent = papa
    po.use_deform = False
    return po.name


def _rodilla_enfrente(ob, k, obj, reales, frente):
    """El ángulo del polo con el que la rodilla queda enfrente al doblar (rivet voltea la pierna si la rodilla
    queda atrás). Se prueba con la placa un poco arriba y luego se regresa."""
    pl = ob.pose.bones[obj]
    antes = pl.matrix_basis.copy()
    mu, es = ob.pose.bones[PREF_CAD + reales[0]], ob.pose.bones[PREF_CAD + reales[1]]
    largo = (mu.bone.length + es.bone.length)
    pl.location = pl.location + pl.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, largo * 0.3))
    import math

    def enfrente(ang):
        k.pole_angle = ang
        bpy.context.view_layer.update()
        H, Kn, T = mu.head, mu.tail, es.tail
        u = T - H
        if u.length < 1e-6:
            return 0.0
        u.normalize()
        off = (Kn - H) - u * (Kn - H).dot(u)
        return off.dot(frente) - 0.2 * abs(off.cross(frente).dot(u))
    mejor = max((enfrente(a), a) for a in [i * math.pi / 18 - math.pi for i in range(36)])
    paso = math.pi / 36
    while paso > 1e-3:
        mejor = max(mejor, (enfrente(mejor[1] - paso), mejor[1] - paso), (enfrente(mejor[1] + paso), mejor[1] + paso))
        paso /= 2
    k.pole_angle = mejor[1]
    pl.matrix_basis = antes
    bpy.context.view_layer.update()


def _esconder(ob, n):
    b = ob.data.bones.get(n)
    if b is not None:
        b.hide = True
    pb = ob.pose.bones.get(n)
    if pb is not None and hasattr(pb, "hide"):
        pb.hide = True


_TIPOS_B = {"mov": ("LIMIT_ROTATION",), "copiar": ("COPY_ROTATION",), "ik": ("IK",), "placa": ("IK",),
            "mirar": ("DAMPED_TRACK", "TRACK_TO", "LOCKED_TRACK", "STRETCH_TO"), "lugar": ("COPY_LOCATION",),
            "curva": ("SPLINE_IK",)}


def _ya_tuyo(ob, it):
    pb = ob.pose.bones.get(it.get("hueso"))
    tipos = _TIPOS_B.get(it.get("t"))
    if pb is None or not tipos:
        return False
    return any(c.type in tipos and not c.name.startswith("rivet") for c in pb.constraints)


def poner(ob, items):
    """Arma en el Armature `ob` lo que rivet dice (items = entrada.comps). Si ya está igual, no hace nada.
    Regresa True si lo rehizo."""
    items = [x for x in (items or []) if isinstance(x, dict) and x.get("hueso") in ob.data.bones]
    # lo que ya pusiste tú en Blender manda: rivet no le pone encima el suyo (si no, quedarían dos)
    items = [x for x in items if not _ya_tuyo(ob, x)]
    js = json.dumps(items, sort_keys=True)
    hechos = json.loads(ob.get("rivet_comps_huesos") or "[]")
    if ob.get("rivet_comps") == js and all(h in ob.data.bones for h in hechos):
        return False
    activo = bpy.context.view_layer.objects.active
    modo = ob.mode
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    oculto = ob.hide_get()
    ob.hide_set(False)
    quitar(ob)
    try:
        r0 = de_roblox(json.loads(ob["rivet_raiz0"])) if ob.get("rivet_raiz0") else ob.matrix_world.copy()
    except (ValueError, KeyError):
        r0 = ob.matrix_world.copy()
    inv0 = r0.inverted()
    frente = Vector((0, -1, 0))  # el frente de la raíz (el Armature está donde la raíz en descanso)

    def a_arm(p):
        return inv0 @ (K @ Vector(p))

    plan = []  # (item, cadena real, último hueso escondido)
    hechos = []
    heredar = []
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ob.data.edit_bones
    for it in items:
        t, h = it.get("t"), it["hueso"]
        obj = it.get("obj")
        if t in ("placa", "ik", "mirar") and (obj not in eb or obj == h):
            continue
        if t == "placa":
            papa = eb[h].parent
            if papa is None or papa.name.startswith("rivet "):
                continue
            reales = _cadena(eb, papa.name, max(1, int(it.get("n") or 2)))
            if not reales:
                continue
            ult = _hacer_cadena(eb, reales, eb[h].head.copy(), frente)
            if len(reales) == 2:
                hechos.append(_polo(eb, reales, eb[h].head.copy(), frente, eb[obj], h))
            # cuánto gira la placa desde su descanso (un hueso derecho, sin giro, colgado de la placa)
            g = eb.new(PREF_GIRO + h)
            g.head = eb[obj].head.copy()
            g.tail = g.head + Vector((0, 0.2, 0))
            g.roll = 0
            g.parent = eb[obj]
            g.use_deform = False
            # la punta no hereda el giro de la pierna: gira como la placa y encima lo que la giraste tú (como rivet)
            if eb[h].use_inherit_rotation:
                eb[h].use_inherit_rotation = False
                heredar.append(h)
            hechos += [PREF_CAD + r for r in reales] + [PREF_BLQ + r for r in reales] + [g.name]
            plan.append((it, reales, ult))
        elif t in ("ik", "mirar"):
            if not it.get("punta"):
                continue
            reales = _cadena(eb, h, 1 if t == "mirar" else max(1, int(it.get("n") or 2)))
            if not reales:
                continue
            ult = _hacer_cadena(eb, reales, a_arm(it["punta"]), frente)
            if t == "ik" and len(reales) == 2:
                hechos.append(_polo(eb, reales, a_arm(it["punta"]), frente, eb[obj], h))
            hechos += [PREF_CAD + r for r in reales] + [PREF_BLQ + r for r in reales]
            plan.append((it, reales, ult))
        else:
            plan.append((it, None, None))
    bpy.ops.object.mode_set(mode="POSE")
    pbs = ob.pose.bones
    # los límites de giro al final: si no, lo que sigue a la cadena se los salta
    plan.sort(key=lambda x: x[0].get("t") == "mov")
    E = ejes(ob)

    def eje_b(n, b):
        """Eje (x/y/z) del marco de rivet en Blender -> el del hueso (puede ir girado a lo largo de su pieza), y signo."""
        i, sg = eje_hueso(E, n, "xyz".index(b))
        return "xyz"[i], sg
    for it, reales, ult in plan:
        t, h = it.get("t"), it["hueso"]
        w = max(0.0, min(1.0, float(it.get("w") or 1.0)))
        if t in ("placa", "ik", "mirar"):
            if t == "mirar":
                k = pbs[ult].constraints.new("DAMPED_TRACK")
                k.track_axis = "TRACK_Y"
            else:
                k = pbs[ult].constraints.new("IK")
                k.chain_count = len(reales)
                k.use_tail = True
                k.use_stretch = False
                for r in reales:
                    pbs[PREF_CAD + r].ik_stretch = 0
                if PREF_POLO + h in pbs:
                    k.pole_target = ob
                    k.pole_subtarget = PREF_POLO + h
                    _esconder(ob, PREF_POLO + h)
            k.name = RESTR + " " + t
            k.target = ob
            k.subtarget = it["obj"]
            k.influence = w
            for r in reales:
                ct = pbs[r].constraints.new("COPY_TRANSFORMS")
                ct.name = RESTR + " sigue"
                ct.target = ob
                ct.subtarget = PREF_BLQ + r
                _esconder(ob, PREF_CAD + r)
                _esconder(ob, PREF_BLQ + r)
            if k.type == "IK" and PREF_POLO + h in pbs:
                _rodilla_enfrente(ob, k, it["obj"], reales, frente)
            if t == "placa":
                cr = pbs[h].constraints.new("COPY_ROTATION")
                cr.name = RESTR + " gira"
                cr.target = ob
                cr.subtarget = PREF_GIRO + h
                cr.target_space = "POSE"
                cr.owner_space = "POSE"
                cr.mix_mode = "BEFORE"
                cr.influence = w
                _esconder(ob, PREF_GIRO + h)
                _forma_placa(ob, it)
        elif t == "copiar":
            de = it.get("de")
            if de not in pbs or de == h:
                continue
            k = pbs[h].constraints.new("COPY_ROTATION")
            k.name = RESTR + " copiar"
            k.target = ob
            k.subtarget = de
            k.mix_mode = "ADD"
            k.target_space = "LOCAL"
            k.owner_space = "LOCAL"
            ejes = it.get("ejes") or "XYZ"
            inv = it.get("inv") or ""
            if it.get("espejo"):
                inv += "YZ"
            for e in "XYZ":
                b, _ = eje_b(h, EJE[e])
                setattr(k, "use_" + b, e in ejes)
                setattr(k, "invert_" + b, e in inv)
            k.influence = max(0.0, min(1.0, float(it.get("k") or 1.0) * w))
        elif t == "mov":
            lib = it.get("lib")
            lim = it.get("lim") or {}
            if not isinstance(lib, str):
                continue
            if all(e in lib for e in "XYZ") and not lim:
                continue
            k = pbs[h].constraints.new("LIMIT_ROTATION")
            k.name = RESTR + " movimiento"
            k.owner_space = "LOCAL"
            try:
                k.euler_order = orden_hueso(E, h, _orden(it.get("orden")))
            except (AttributeError, TypeError):
                pass
            for e in "XYZ":
                b, sg = eje_b(h, EJE[e])
                l = lim.get(e)
                if e not in lib:
                    mn, mx = 0.0, 0.0
                elif l:
                    mn, mx = float(l[0]), float(l[1])
                else:
                    continue
                if e == "X":
                    mn, mx = -mx, -mn
                if sg < 0:
                    mn, mx = -mx, -mn
                setattr(k, "use_limit_" + b, True)
                setattr(k, "min_" + b, mn * 3.141592653589793 / 180)
                setattr(k, "max_" + b, mx * 3.141592653589793 / 180)
    ob["rivet_comps"] = js
    ob["rivet_comps_huesos"] = json.dumps(hechos)
    ob["rivet_comps_heredar"] = json.dumps(heredar)
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.hide_set(oculto)
    if modo != "OBJECT":
        bpy.ops.object.mode_set(mode=modo)
    elif activo is not None and activo != ob:
        ob.select_set(False)
        bpy.context.view_layer.objects.active = activo
        activo.select_set(True)
    return True


def _forma_placa(ob, it):
    """La placa se ve como en rivet: plana, abajo de su pieza, de su color."""
    from .animacion import _forma_ctrl, _placa_ik
    n = it["obj"]
    tam = it.get("tam") or [1, 0.14, 1]
    dib = it.get("dib") or [0, 0, 0]
    # el centro de la placa en el espacio de la pieza placa (Roblox) -> en el del hueso (Blender): K
    c = K @ Vector((dib[0], dib[1], dib[2]))
    vs, cs = _placa_ik(c.x, c.y, c.z, tam[0] / 2, tam[2] / 2, max(0.05, tam[1] / 2))
    try:
        _forma_ctrl(ob, n, vs, [], cs)
    except Exception as e:  # noqa: BLE001 — sin forma, se queda como hueso
        print("rivet: forma de placa", e)
        return
    col = it.get("color")
    pb = ob.pose.bones.get(n)
    if pb is not None and isinstance(col, list) and len(col) == 3:
        try:
            pb.color.palette = "CUSTOM"
            pb.color.custom.normal = col
            pb.color.custom.select = [min(1.0, x * 1.3 + 0.1) for x in col]
            pb.color.custom.active = [min(1.0, x * 1.5 + 0.2) for x in col]
        except AttributeError:
            pass
