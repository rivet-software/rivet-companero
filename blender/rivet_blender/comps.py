# rivet · los Comportamientos y el Movimiento de un rig hecho en rivet, armados en Blender (rivet -> Blender).
# rivet manda en cada personaje entrada.comps = [ {t, hueso, ...}, ... ]:
#   · placa  {obj, n, w, color, tam, dib}: las n piezas de arriba de `hueso` se doblan (IK) para que su articulación
#     llegue a la cabeza del hueso `obj` (la placa), y `hueso` gira como la placa;
#   · ik     {obj, n, punta, w}: la punta de `hueso` llega a la cabeza de `obj` (cadena de n huesos, él incluido);
#   · mirar  {obj, punta, meta, w}: el largo de `hueso` (de su articulación a su punta) apunta a la cabeza de `obj`, o al
#     punto `meta` (en el mundo de Roblox, en descanso), que cuelga de `obj` (el Head/Tail de Blender);
#   · copiar {de, ejes, inv, espejo, k, w}: copia el giro de `de` (en local, sumado);
#   · mov    {lib, lim, orden}: por qué ejes gira y hasta dónde (Limit Rotation);
#   · curva  {pts, n, res, parejo, fija, ajustar}: Spline IK; pts en el mundo de Roblox (en descanso), cada uno con
#     el hueso del que cuelga (h, con un Hook) o de la raíz;
#   · lugar  {de, ejes, inv, suma, mundo, k}: copia la posición de `de` (Copy Location);
#   · formula {de, cantidad, eje, expr}: gira `hueso` según una fórmula de cuánto se movió `de` (un driver);
#   · ik {…, polo}: el hueso polo (Pole Target) dice hacia dónde se dobla la cadena;
#   · hijo {de, w}: se mueve con `de` (Child Of, con su inverso en descanso);
#   · piso {de | y, alto, w}: la cabeza no baja de la cabeza de `de` (Floor) o de la altura y (Limit Location);
#   · distancia {de, r, modo, w}: la cabeza dentro / fuera / en el borde de una esfera en `de` (Limit Distance).
# Lo que hiciste tú en Blender rivet también lo manda: en otro .blend (el de una toma, el del taller) no existe y
# aquí se arma igual, como de rivet. En su .blend de siempre ya está tuyo y no se le pone otro encima.
# Como el IK de las piernas (animacion.poner_ik_r15): la cadena que se dobla es una cadena escondida con sus huesos
# de articulación a articulación, y los huesos de rivet se pegan a ella. Así las claves que van y vienen siguen
# siendo las de los Motor6D. Todo lo que pone este archivo se llama "rivet c…" y se rehace cuando cambia.
import json
import bpy
import math
from mathutils import Quaternion, Vector
from .conversion import K, de_roblox, ejes, eje_hueso, orden_hueso

PREF_CAD = "rivet c· "      # cadena escondida (de articulación a articulación)
PREF_BLQ = "rivet cb· "     # el hueso de rivet pegado a la cadena
PREF_GIRO = "rivet cg· "    # la punta girando como su placa
PREF_POLO = "rivet cp· "    # hacia dónde se dobla la rodilla (enfrente; cadenas de 2)
PREF_META = "rivet cm· "    # el punto al que mira, si no es la cabeza de un hueso
PREF_FORM = "rivet cf· "    # el giro que pone una fórmula (se suma al hueso, como en rivet)
PREF_FIS = "rivet cfis· "   # el rebote de la física (fisica.py le pone sus claves; se suma al hueso)
PREF_CURVA = "rivet curva · "  # el objeto curva de un Spline IK
VAR = "rivet"               # la variable de los drivers de aquí (así no se leen como tuyos)
RESTR = "rivet comp"        # nombre de las restricciones de aquí

# ejes de rivet (Studio) -> ejes del hueso en Blender (al revés de BlenderVivo.compDeBlender)
EJE = {"X": "x", "Y": "z", "Z": "y"}


def _es_mio(nombre):
    return any(nombre.startswith(x) for x in (PREF_CAD, PREF_BLQ, PREF_GIRO, PREF_POLO, PREF_FORM, PREF_META, PREF_FIS))


def es_driver_mio(fc):
    """Un driver que puso rivet (su variable se llama "rivet")."""
    try:
        return any(v.name.startswith(VAR) for v in fc.driver.variables)
    except AttributeError:
        return False


def _orden(o):
    """Orden de giros de rivet -> el de Blender (BlenderVivo.ordenDeB al revés)."""
    if not isinstance(o, str) or len(o) != 3 or any(c not in "XYZ" for c in o):
        return "XYZ"
    return "".join({"X": "X", "Y": "Z", "Z": "Y"}[c] for c in o)[::-1]


def quitar(ob):
    """Quita lo que puso este archivo (restricciones, drivers, curvas y huesos)."""
    for pb in ob.pose.bones:
        for k in [k for k in pb.constraints if k.name.startswith(RESTR)]:
            pb.constraints.remove(k)
    ad = ob.animation_data
    if ad:
        for fc in [fc for fc in ad.drivers if es_driver_mio(fc)]:
            ad.drivers.remove(fc)
    for n in json.loads(ob.get("rivet_comps_objs") or "[]"):
        o = bpy.data.objects.get(n)
        if o is not None and o.name.startswith(PREF_CURVA):
            dat = o.data
            bpy.data.objects.remove(o)
            if dat is not None and dat.users == 0:
                bpy.data.curves.remove(dat)
    ob["rivet_comps_objs"] = "[]"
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


# al cambiar cómo se arma, sube: los personajes que ya estaban se vuelven a armar
_VERSION = 6


def _raiz(b):
    """La pieza que cuelga del HumanoidRootPart y es el cuerpo (R.esRaiz de rivet)."""
    if b.parent is not None and not b.parent.name.startswith("rivet"):
        return False
    return b.get("rivet_tipo") == "torso" or b.name in ("Torso", "LowerTorso")


def _cadena(eb, tip, n):
    """La pieza `tip` y sus n-1 papás (de arriba a abajo), sin llegar al cuerpo: como R.cadenaLargo de rivet. Antes la
    raíz contaba, y al jalar una placa Blender movía todo el personaje."""
    xs = []
    b = eb.get(tip)
    while b is not None and len(xs) < n and not b.name.startswith("rivet "):
        if xs and _raiz(b):
            break
        xs.insert(0, b.name)
        b = b.parent
    return xs


def _doblada(pts):
    """¿La cadena ya viene doblada en descanso? (recta del todo, el IK de Blender no sabe a dónde doblarla)"""
    u = pts[-1] - pts[0]
    largo = sum((b - a).length for a, b in zip(pts, pts[1:]))
    if u.length < 1e-6 or largo < 1e-6:
        return False
    u = u.normalized()
    return max((((p - pts[0]) - u * (p - pts[0]).dot(u)).length for p in pts[1:-1]), default=0) > largo * 0.01


def _directa(eb, reales, cola):
    """¿Los huesos de verdad ya son la cadena (cada uno acaba donde empieza el que sigue)? Es lo normal en un rig hecho
    en Blender: ahí el IK va en ellos, como en el rig de donde vino, y lo que doblas a mano también cuenta."""
    if len(reales) < 2:
        return False
    pts = [eb[r].head.copy() for r in reales] + [cola]
    tol = max(1e-4, 0.002 * sum((b - a).length for a, b in zip(pts, pts[1:])))
    return _doblada(pts) and all((eb[r].tail - pts[i + 1]).length < tol for i, r in enumerate(reales))


def _eje_que_mira(b, cola):
    """¿`cola` (hacia dónde mira, en descanso) queda justo en un eje del hueso? Es lo normal (la punta del hueso). Ahí el
    «Mirar» va directo en tu hueso, como en el rig de donde vino: lo que lo giras a mano se ve y cuenta."""
    v = cola - b.head
    if v.length < 1e-4:
        return None
    v = b.matrix.to_3x3().normalized().transposed() @ v.normalized()
    i = max(range(3), key=lambda j: abs(v[j]))
    otros = math.hypot(*[v[j] for j in range(3) if j != i])
    if otros > 0.0015:  # (menos de una décima de grado)
        return None
    return ("TRACK_" if v[i] > 0 else "TRACK_NEGATIVE_") + "XYZ"[i]


def _hacer_cadena(eb, reales, cola, frente):
    """Cadena escondida: un hueso por pieza, de su articulación a la siguiente (el último hasta `cola`).
    Regresa el nombre del último."""
    pts = [eb[r].head.copy() for r in reales] + [cola]
    # cadenas de 3 o más (sin polo), derechas del todo: las articulaciones de en medio un pelito al frente (si no, el
    # IK no sabe a dónde doblar). Las de 2 (placa con polo) van justo por tus articulaciones: si se recorren, la
    # pieza de abajo se separa de la de arriba al doblar. A esas las dobla _doblar_poquito en la pose
    if len(reales) >= 3:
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


def _polo_descanso(ob, k, reales, h, polo=None, pd=None):
    """El ángulo del polo con el que, en descanso, la cadena queda tal cual (sin girar sobre sí misma): la rodilla
    va del mismo lado que en descanso respecto al polo, como en rivet. Antes se buscaba probando el ángulo con la
    rodilla más al frente; con la pierna casi recta eso no da un ángulo exacto y la pierna quedaba un poco chueca."""
    B = ob.data.bones
    base, ult, po = (B.get(PREF_CAD + reales[0]) or B.get(reales[0]), B.get(PREF_CAD + reales[-1]) or B.get(reales[-1]),
                     B.get(polo or (PREF_POLO + h)))
    if base is None or ult is None or po is None:
        return
    eje = base.tail_local - base.head_local
    n = (ult.tail_local - base.head_local).cross(po.head_local - base.head_local)
    hacia = n.cross(eje)
    if isinstance(pd, list) and len(pd) == 3 and B.get(reales[0]) is not None:
        # el Pole Angle del rig de donde vino (en los ejes de rivet de ese hueso)
        v = Vector((-pd[0], pd[2], pd[1]))
        O = ejes(ob).get(reales[0])
        if O is not None:
            v = O.to_3x3().transposed() @ v
        v = B[reales[0]].matrix_local.to_3x3() @ v
        hacia = v - eje * (v.dot(eje) / max(eje.length_squared, 1e-12))
    x = base.matrix_local.col[0].xyz
    if eje.length < 1e-6 or hacia.length < 1e-6 or x.length < 1e-6:
        return
    a = x.angle(hacia)
    if x.cross(hacia).dot(eje) > 0:
        a = -a
    k.pole_angle = a
    bpy.context.view_layer.update()


def _doblar_poquito(ob, reales, frente):
    """El IK de Blender empieza desde la pose: con la pierna recta o casi recta no sabe a dónde doblar y apunta la
    pierna derecha a la placa (no llega). Por eso la cadena escondida va un poco doblada en la pose, hacia el lado
    al que ya está doblada en descanso (o al frente si está derecha del todo), como rivet. La pose de la cadena
    escondida no mueve tus piezas: las mueve el IK."""
    B, P = ob.data.bones, ob.pose.bones
    mu, es = B.get(PREF_CAD + reales[0]), B.get(PREF_CAD + reales[1])
    if mu is None or es is None:
        return
    H, Kn, T = mu.head_local, es.head_local, es.tail_local
    u = T - H
    if u.length < 1e-6:
        return
    u = u.normalized()
    off = (Kn - H) - u * (Kn - H).dot(u)
    d = off if off.length > 1e-4 else frente - u * frente.dot(u)
    if d.length < 1e-6:
        return
    w = u.cross(d.normalized())
    for b, ang in ((mu, math.radians(10.0)), (es, math.radians(-20.0))):
        pb = P[b.name]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion(b.matrix_local.to_3x3().inverted() @ w, ang)
    bpy.context.view_layer.update()


def _esconder(ob, n):
    b = ob.data.bones.get(n)
    if b is not None:
        b.hide = True
    pb = ob.pose.bones.get(n)
    if pb is not None and hasattr(pb, "hide"):
        pb.hide = True


_TIPOS_B = {"mov": ("LIMIT_ROTATION",), "copiar": ("COPY_ROTATION", "TRANSFORM"), "ik": ("IK",), "placa": ("IK",),
            "mirar": ("DAMPED_TRACK", "TRACK_TO", "LOCKED_TRACK", "STRETCH_TO"), "lugar": ("COPY_LOCATION",),
            "curva": ("SPLINE_IK",), "hijo": ("CHILD_OF",), "piso": ("FLOOR", "LIMIT_LOCATION"),
            "distancia": ("LIMIT_DISTANCE",)}


def _ya_tuyo(ob, it):
    pb = ob.pose.bones.get(it.get("hueso"))
    if pb is None:
        return False
    if it.get("t") == "formula":
        # un driver tuyo que ya gira ese hueso
        ad = ob.animation_data
        ruta = 'pose.bones["%s"].rotation_euler' % pb.name
        return bool(ad) and any(fc.data_path == ruta and not es_driver_mio(fc) for fc in ad.drivers)
    tipos = _TIPOS_B.get(it.get("t"))
    if not tipos:
        return False
    return any(c.type in tipos and not c.name.startswith("rivet") for c in pb.constraints)


# ---------------------------------------------------------------- fórmulas de rivet -> expresión de un driver
# rivet: números, x (lo que mide), f (el frame), pi, + - * / % ^, paréntesis y sin cos tan (en grados), abs sqrt
# floor ceil round sign min max clamp lerp suave. Se lee igual que Restricciones.compilar y sale con todos sus
# paréntesis, en lo que entiende Blender sin Python (sus expresiones sencillas: sin ** ni %).
_TOK = None


def _a_python(txt, x):
    """La fórmula de rivet como expresión de Blender (x: lo que va en lugar de la x). None si no se puede."""
    import re
    global _TOK
    if _TOK is None:
        _TOK = re.compile(r"\s*(?:(\d*\.?\d+|\d+\.?)|([A-Za-z_][A-Za-z0-9_]*)|([-+*/^%(),]))")
    if not isinstance(txt, str) or not txt or len(txt) > 200:
        return None
    toks, i = [], 0
    while i < len(txt):
        if txt[i].isspace():
            i += 1
            continue
        m = _TOK.match(txt, i)
        if not m or m.end() == i:
            return None
        i = m.end()
        num, nom, op = m.groups()
        toks.append(("num", num) if num is not None else ("id", nom.lower()) if nom is not None else (op, op))
    pos = [0]

    def ver():
        return toks[pos[0]][0] if pos[0] < len(toks) else None

    def tomar(t):
        if ver() == t:
            pos[0] += 1
            return True
        return False

    def primario():
        k = ver()
        if k is None:
            raise ValueError
        tipo, v = toks[pos[0]]
        if tipo == "num":
            pos[0] += 1
            return "(%r)" % float(v)
        if tipo == "(":
            pos[0] += 1
            e = expr()
            if not tomar(")"):
                raise ValueError
            return "(%s)" % e
        if tipo == "-":
            pos[0] += 1
            return "(-%s)" % primario()
        if tipo == "id":
            pos[0] += 1
            if tomar("("):
                args = []
                if not tomar(")"):
                    while True:
                        args.append(expr())
                        if not tomar(","):
                            break
                    if not tomar(")"):
                        raise ValueError
                return _funcion(v, args)
            if v == "pi":
                return "(pi)"
            if v == "x":
                return "(%s)" % x
            if v == "f":
                return "(frame)"
            raise ValueError
        raise ValueError

    def potencia():
        a = primario()
        if tomar("^"):
            return "pow(%s, %s)" % (a, potencia())
        return a

    def termino():
        a = potencia()
        while ver() in ("*", "/", "%"):
            op = ver()
            pos[0] += 1
            b = potencia()
            if op == "*":
                a = "(%s*%s)" % (a, b)
            elif op == "/":
                # (rivet: entre 0 da 0)
                a = "((%s/%s) if %s != 0 else 0.0)" % (a, b, b)
            else:
                # el % de rivet (como el de Lua) redondea hacia abajo; Blender sin Python no tiene %
                a = "((%s - floor(%s/%s)*%s) if %s != 0 else 0.0)" % (a, a, b, b, b)
        return a

    def expr():
        a = termino()
        while ver() in ("+", "-"):
            op = ver()
            pos[0] += 1
            a = "(%s%s%s)" % (a, op, termino())
        return a
    try:
        e = expr()
    except (ValueError, IndexError):
        return None
    if pos[0] != len(toks):
        return None
    # sin paréntesis ni decimales de más: varias conexiones en un eje van en una sola fórmula, y Blender acepta 255 letras
    e = re.sub(r"(?<![A-Za-z0-9_])\((\d+(?:\.\d+)?|[A-Za-z_]\w*)\)", r"\1", e)
    return re.sub(r"(?<=\d)\.0(?!\d)", "", e)


def _funcion(nombre, a):
    uno = {"abs": "abs(%s)", "floor": "floor(%s)", "ceil": "ceil(%s)", "round": "round(%s)",
           "sin": "sin(radians(%s))", "cos": "cos(radians(%s))", "tan": "tan(radians(%s))",
           "sqrt": "sqrt(max(%s, 0.0))", "suave": "smoothstep(0.0, 1.0, %s)",
           "sign": "(1.0 if %s > 0 else (-1.0 if %s < 0 else 0.0))"}
    if nombre in uno and len(a) == 1:
        return "(" + uno[nombre].replace("%s", a[0]) + ")"
    if nombre in ("min", "max") and len(a) >= 1:
        return "(%s(%s))" % (nombre, ", ".join(a))
    if nombre == "clamp" and len(a) == 3:
        return "(clamp(%s, min(%s, %s), max(%s, %s)))" % (a[0], a[1], a[2], a[1], a[2])
    if nombre == "lerp" and len(a) == 3:
        return "(lerp(%s, %s, %s))" % (a[0], a[1], a[2])
    raise ValueError


# rivet (cantidad que mide) -> (ROT/LOC, eje del marco de rivet, signo): al revés de rig.TIPO_A_RIVET
_CANTIDAD = {"giroX": ("ROT", 0, -1.0), "giroZ": ("ROT", 1, 1.0), "giroY": ("ROT", 2, 1.0),
             "posX": ("LOC", 0, -1.0), "posZ": ("LOC", 1, 1.0), "posY": ("LOC", 2, 1.0)}
# eje de rivet que gira -> (eje del marco de rivet, signo): al revés de rig.EJE_A_RIVET
_EJE_GIRA = {"X": (0, -1.0), "Z": (1, 1.0), "Y": (2, 1.0)}


_no_se_pudo = set()


def al_dia(ob):
    """Un .blend hecho con un addon anterior: rivet solo manda la toma si algo es distinto, así que lo que ya está armado
    con las cadenas de antes se vuelve a armar aquí, con lo mismo que rivet mandó. Regresa True si lo rehizo."""
    if not ob.get("rivet_comps") or ob.get("rivet_comps_v") == _VERSION or ob.mode == "EDIT" or ob.name in _no_se_pudo:
        return False
    if ob.name not in bpy.context.view_layer.objects:
        return False
    try:
        return poner(ob, json.loads(ob["rivet_comps"]))
    except Exception as e:  # noqa: BLE001
        _no_se_pudo.add(ob.name)  # (no se intenta cada ratito; al llegar la toma de rivet se rehace)
        print("rivet: comportamientos al día", e)
        return False


def poner(ob, items):
    """Arma en el Armature `ob` lo que rivet dice (items = entrada.comps). Si ya está igual, no hace nada.
    Regresa True si lo rehizo."""
    items = [x for x in (items or []) if isinstance(x, dict) and x.get("hueso") in ob.data.bones]
    # lo que ya pusiste tú en Blender manda: rivet no le pone encima el suyo (si no, quedarían dos)
    items = [x for x in items if not _ya_tuyo(ob, x)]
    js = json.dumps(items, sort_keys=True)
    hechos = json.loads(ob.get("rivet_comps_huesos") or "[]")
    if ob.get("rivet_comps") == js and ob.get("rivet_comps_v") == _VERSION and all(h in ob.data.bones for h in hechos):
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
    objs = []  # las curvas que se hicieron aquí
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
            cola = a_arm(it["punta"])
            if t == "ik" and _directa(eb, reales, cola):
                plan.append((it, reales, None))
                continue
            directo = _eje_que_mira(eb[h], cola) if t == "mirar" else None
            ult = directo or _hacer_cadena(eb, reales, cola, frente)
            con_polo = isinstance(it.get("polo"), str) and it["polo"] in eb and it["polo"] != h
            # (sin polo y ya doblada, se dobla como en Blender sin polo; recta, hacia el frente)
            if t == "ik" and len(reales) == 2 and not con_polo and not _doblada([eb[r].head.copy() for r in reales] + [cola]):
                hechos.append(_polo(eb, reales, a_arm(it["punta"]), frente, eb[obj], h))
            if t == "mirar" and it.get("meta"):
                g = eb.new(PREF_META + h)
                g.head = a_arm(it["meta"])
                g.tail = g.head + Vector((0, 0, 0.1))
                g.parent = eb[obj]
                g.use_deform = False
                hechos.append(g.name)
            if directo:
                reales = []
            hechos += [PREF_CAD + r for r in reales] + [PREF_BLQ + r for r in reales]
            plan.append((it, reales, ult))
        elif t == "formula":
            # un hueso escondido igual que `hueso` (mismo descanso y ejes): el driver lo gira y `hueso` le suma ese giro.
            # Varias conexiones en un hueso comparten su hueso escondido, cada una en su eje (como en rivet, en orden)
            if it.get("de") not in eb or it.get("de") == h:
                continue
            if (PREF_FORM + h) not in eb:
                f = eb.new(PREF_FORM + h)
                f.head, f.tail, f.roll = eb[h].head.copy(), eb[h].tail.copy(), eb[h].roll
                f.parent = eb[h].parent
                f.use_deform = False
                hechos.append(f.name)
            plan.append((it, None, PREF_FORM + h))
        elif t == "fisica":
            # un hueso escondido igual que `hueso`: fisica.py le pone el rebote en claves y `hueso` se lo suma al final
            f = eb.new(PREF_FIS + h)
            f.head, f.tail, f.roll = eb[h].head.copy(), eb[h].tail.copy(), eb[h].roll
            f.parent = eb[h].parent
            f.use_deform = False
            hechos.append(f.name)
            plan.append((it, None, PREF_FIS + h))
        else:
            plan.append((it, None, None))
    bpy.ops.object.mode_set(mode="POSE")
    pbs = ob.pose.bones
    # los límites de giro al final: si no, lo que sigue a la cadena se los salta
    # (y la física al último de todo: rebota sobre lo que ya hicieron las demás)
    plan.sort(key=lambda x: {"mov": 1, "fisica": 2}.get(x[0].get("t"), 0))
    fisica_l = []
    E = ejes(ob)

    def eje_b(n, b):
        """Eje (x/y/z) del marco de rivet en Blender -> el del hueso (puede ir girado a lo largo de su pieza), y signo."""
        i, sg = eje_hueso(E, n, "xyz".index(b))
        return "xyz"[i], sg
    for it, reales, ult in plan:
        t, h = it.get("t"), it["hueso"]
        w = max(0.0, min(1.0, float(it.get("w") or 1.0)))
        if t == "ik" and ult is None and reales:
            k = pbs[reales[-1]].constraints.new("IK")
            k.name = RESTR + " ik"
            k.chain_count = len(reales)
            k.use_tail = True
            k.use_stretch = False
            k.target = ob
            k.subtarget = it["obj"]
            k.influence = w
            polo = it.get("polo")
            if isinstance(polo, str) and polo in pbs and polo != h:
                k.pole_target = ob
                k.pole_subtarget = polo
                _polo_descanso(ob, k, reales, h, polo, it.get("pd"))
        elif t in ("placa", "ik", "mirar"):
            if t == "mirar":
                k = pbs[ult if reales else h].constraints.new("DAMPED_TRACK")
                k.track_axis = "TRACK_Y" if reales else ult
            else:
                k = pbs[ult].constraints.new("IK")
                k.chain_count = len(reales)
                k.use_tail = True
                k.use_stretch = False
                for r in reales:
                    pbs[PREF_CAD + r].ik_stretch = 0
                polo = it.get("polo") if t == "ik" else None
                if isinstance(polo, str) and polo in pbs and polo != h:
                    # el polo que eligió el usuario (un hueso suyo)
                    k.pole_target = ob
                    k.pole_subtarget = polo
                elif PREF_POLO + h in pbs:
                    k.pole_target = ob
                    k.pole_subtarget = PREF_POLO + h
                    _esconder(ob, PREF_POLO + h)
            k.name = RESTR + " " + t
            k.target = ob
            k.subtarget = it["obj"]
            if t == "mirar" and PREF_META + h in pbs:
                k.subtarget = PREF_META + h
                _esconder(ob, PREF_META + h)
            k.influence = w
            for r in reales:
                ct = pbs[r].constraints.new("COPY_TRANSFORMS")
                ct.name = RESTR + " sigue"
                ct.target = ob
                ct.subtarget = PREF_BLQ + r
                _esconder(ob, PREF_CAD + r)
                _esconder(ob, PREF_BLQ + r)
            if k.type == "IK" and k.pole_subtarget and k.pole_subtarget != PREF_POLO + h:
                if len(reales) == 2:
                    _doblar_poquito(ob, reales, frente)
                _polo_descanso(ob, k, reales, h, k.pole_subtarget, it.get("pd"))
            elif k.type == "IK" and PREF_POLO + h in pbs:
                _doblar_poquito(ob, reales, frente)
                _polo_descanso(ob, k, reales, h)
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
            # como rivet: el giro de `de` (desde su descanso, en los ejes de SU pieza) se pone en los ejes de la pieza
            # de `h`. Los huesos no tienen sus ejes igual que sus piezas (cada uno va a lo largo de su pieza), así que
            # un Copy Rotation pasaría el giro a otros ejes: un Transformation de giro a giro pasa cada eje de rivet
            # de un hueso al otro, con su signo, en el orden de rivet (primero Z, luego Y, luego X)
            k = pbs[h].constraints.new("TRANSFORM")
            k.name = RESTR + " copiar"
            k.target = ob
            k.subtarget = de
            k.target_space = "LOCAL"
            k.owner_space = "LOCAL"
            k.map_from = "ROTATION"
            k.map_to = "ROTATION"
            k.mix_mode_rot = "AFTER"
            k.use_motion_extrapolate = True
            usa = it.get("ejes") or "XYZ"
            inv = it.get("inv") or ""
            if it.get("espejo"):
                inv += "YZ"
            od = "".join(eje_b(de, EJE[e])[0].upper() for e in "ZYX")
            oh = "".join(eje_b(h, EJE[e])[0].upper() for e in "ZYX")
            if od in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"):
                k.from_rotation_mode = od
            if oh in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"):
                k.to_euler_order = oh
            pi = 3.141592653589793
            for e in "XYZ":
                bd, sd = eje_b(de, EJE[e])
                bh, sh = eje_b(h, EJE[e])
                setattr(k, "from_min_" + bd + "_rot", -pi)
                setattr(k, "from_max_" + bd + "_rot", pi)
                setattr(k, "map_to_" + bh + "_from", bd.upper())
                sg = sd * sh * (-1.0 if e in inv else 1.0)
                if e not in usa:
                    sg = 0.0
                setattr(k, "to_min_" + bh + "_rot", -pi * sg)
                setattr(k, "to_max_" + bh + "_rot", pi * sg)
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
        elif t == "lugar":
            de = it.get("de")
            if de not in pbs or de == h:
                continue
            k = pbs[h].constraints.new("COPY_LOCATION")
            k.name = RESTR + " lugar"
            k.target = ob
            k.subtarget = de
            k.use_offset = bool(it.get("suma"))
            usa = it.get("ejes") or "XYZ"
            inv = it.get("inv") or ""
            if it.get("mundo"):
                # en el mundo (rivet lo mide desde la raíz): los ejes de Roblox -> los del mundo de Blender
                k.target_space = "WORLD"
                k.owner_space = "WORLD"
                for b, e in (("x", "X"), ("y", "Z"), ("z", "Y")):
                    setattr(k, "use_" + b, e in usa)
                    setattr(k, "invert_" + b, e in inv)
            else:
                k.target_space = "LOCAL"
                k.owner_space = "LOCAL"
                for e in "XYZ":
                    b, _ = eje_b(h, EJE[e])
                    setattr(k, "use_" + b, e in usa)
                    setattr(k, "invert_" + b, e in inv)
            k.influence = max(0.0, min(1.0, float(it.get("k") or 1.0) * w))
        elif t == "hijo":
            de = it.get("de")
            if de not in pbs or de == h:
                continue
            # ya cuelga de `de` (es su papá o su abuelo): ya lo sigue; un Child Of encima lo movía dos veces
            # (la antena salía de lado). En rivet tampoco cambia nada
            x = pbs[h].parent
            while x is not None and x.name != de:
                x = x.parent
            if x is not None:
                continue
            k = pbs[h].constraints.new("CHILD_OF")
            k.name = RESTR + " agarrado"
            k.target = ob
            k.subtarget = de
            # «Set Inverse» en descanso, como lo hace Blender: lo que `de` se mueve desde su descanso se le pone encima
            # (como rivet). El Armature está donde la raíz en descanso; se rehace cada vez que rivet lo manda
            k.owner_space = "WORLD"
            k.target_space = "WORLD"
            k.inverse_matrix = (ob.matrix_world @ ob.data.bones[de].matrix_local).inverted()
            k.influence = w
        elif t == "piso":
            de = it.get("de")
            alto = float(it.get("alto") or 0.0)
            if isinstance(de, str) and de in pbs and de != h:
                k = pbs[h].constraints.new("FLOOR")
                k.target = ob
                k.subtarget = de
                k.floor_location = "FLOOR_Z"
                k.offset = alto
                k.use_rotation = False
            elif isinstance(it.get("y"), (int, float)):
                # sin pieza: una altura fija en el espacio del Armature (la raíz en descanso, como rivet)
                k = pbs[h].constraints.new("LIMIT_LOCATION")
                k.use_min_z = True
                k.min_z = float(it["y"]) + alto
                k.use_transform_limit = False
            else:
                continue
            for a in ("owner_space", "target_space"):
                try:
                    setattr(k, a, "POSE")
                except (AttributeError, TypeError):
                    pass
            k.name = RESTR + " piso"
            k.influence = w
        elif t == "distancia":
            de = it.get("de")
            if de not in pbs or de == h:
                continue
            k = pbs[h].constraints.new("LIMIT_DISTANCE")
            k.name = RESTR + " distancia"
            k.target = ob
            k.subtarget = de
            k.distance = max(0.0, float(it.get("r") or 0.0))
            k.limit_mode = {"fuera": "LIMITDIST_OUTSIDE", "borde": "LIMITDIST_ONSURFACE"}.get(it.get("modo"), "LIMITDIST_INSIDE")
            k.use_transform_limit = False
            k.influence = w
        elif t == "curva":
            co = _hacer_curva(ob, it, a_arm)
            if co is None:
                continue
            objs.append(co.name)
            k = pbs[h].constraints.new("SPLINE_IK")
            k.name = RESTR + " curva"
            k.target = co
            k.chain_count = max(1, len(_cadena(ob.data.bones, h, max(1, int(it.get("n") or 2)))))
            k.use_even_divisions = bool(it.get("parejo"))
            k.use_chain_offset = bool(it.get("fija"))
            k.y_scale_mode = "FIT_CURVE" if it.get("ajustar") else "NONE"
            k.xz_scale_mode = "NONE"
            k.influence = w
        elif t == "desl":
            # deslizador: solo se mueve de lado, de 0 a 1 (Limit Location, en sus ejes), y no gira
            k = pbs[h].constraints.new("LIMIT_LOCATION")
            k.name = RESTR + " deslizador"
            k.owner_space = "LOCAL"
            k.use_transform_limit = True
            for e in "XYZ":
                b, sg = eje_b(h, EJE[e])
                mn, mx = (0.0, 1.0) if e == "X" else (0.0, 0.0)
                if e == "X":
                    mn, mx = -mx, -mn
                if sg < 0:
                    mn, mx = -mx, -mn
                setattr(k, "use_min_" + b, True)
                setattr(k, "use_max_" + b, True)
                setattr(k, "min_" + b, mn)
                setattr(k, "max_" + b, mx)
            pbs[h].lock_rotation = (True, True, True)
            pbs[h].lock_rotation_w = True
        elif t == "fisica" and ult in pbs:
            from .fisica import RESTR as RF
            pbs[ult].rotation_mode = "QUATERNION"
            cr = pbs[h].constraints.new("COPY_ROTATION")
            cr.name = RF
            cr.target = ob
            cr.subtarget = ult
            cr.mix_mode = "AFTER"
            cr.target_space = "LOCAL"
            cr.owner_space = "LOCAL"
            _esconder(ob, ult)
            fisica_l.append({"h": h, "modo": it.get("modo") or "normal", "w": w, "cae": bool(it.get("cae"))})
        elif t == "formula" and ult in pbs:
            if not _hacer_formula(ob, it, ult, E, w):
                continue
            if any(c.name == RESTR + " formula" for c in pbs[h].constraints):
                continue
            cr = pbs[h].constraints.new("COPY_ROTATION")
            cr.name = RESTR + " formula"
            cr.target = ob
            cr.subtarget = ult
            cr.mix_mode = "ADD"
            cr.target_space = "LOCAL"
            cr.owner_space = "LOCAL"
            _esconder(ob, ult)
    ob["rivet_comps_objs"] = json.dumps(objs)
    ob["rivet_fisica"] = json.dumps(fisica_l)
    if "rivet_fisica_firma" in ob:
        del ob["rivet_fisica_firma"]
    ob["rivet_comps"] = js
    ob["rivet_comps_v"] = _VERSION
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


def _hacer_curva(ob, it, a_arm):
    """La curva de un Spline IK: colgada del Armature (los puntos sin hueso van con la raíz, como en rivet) y con un
    Hook a su hueso para los que cuelgan de uno."""
    from mathutils import Matrix
    pts = [q for q in (it.get("pts") or []) if isinstance(q, dict) and isinstance(q.get("p"), list) and len(q["p"]) == 3]
    if len(pts) < 2:
        return None
    nombre = PREF_CURVA + it["hueso"]
    cu = bpy.data.curves.new(nombre, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = max(1, min(64, int(it.get("res") or 12)))
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)

    def v(t, otro):
        return a_arm(t) if isinstance(t, list) and len(t) == 3 else otro.copy()
    for bp, q in zip(sp.bezier_points, pts):
        p = a_arm(q["p"])
        bp.handle_left_type = "FREE"
        bp.handle_right_type = "FREE"
        bp.co = p
        bp.handle_left = v(q.get("a"), p)
        bp.handle_right = v(q.get("b"), p)
    # las manijas AUTO y VECTOR: Blender las calcula (igual que rivet), ya con todos los puntos puestos
    tipo = {"a": "AUTO", "v": "VECTOR"}
    for bp, q in zip(sp.bezier_points, pts):
        if q.get("ta") in tipo:
            bp.handle_left_type = tipo[q["ta"]]
        if q.get("tb") in tipo:
            bp.handle_right_type = tipo[q["tb"]]
    co = bpy.data.objects.new(nombre, cu)
    cols = list(ob.users_collection) or [bpy.context.scene.collection]
    cols[0].objects.link(co)
    co.parent = ob
    co.matrix_parent_inverse = Matrix.Identity(4)
    co.matrix_basis = Matrix.Identity(4)
    co.hide_select = True
    # cada punto con hueso: un Hook a ese hueso, que en descanso no lo mueve
    por = {}
    for i, q in enumerate(pts):
        hb = q.get("h")
        if isinstance(hb, str) and hb in ob.data.bones:
            por.setdefault(hb, []).extend([i * 3, i * 3 + 1, i * 3 + 2])
    for hb, idx in por.items():
        md = co.modifiers.new("rivet " + hb, "HOOK")
        md.object = ob
        md.subtarget = hb
        md.falloff_type = "NONE"
        md.strength = 1.0
        md.vertex_indices_set(idx)
        # (el Hook mueve con: curva⁻¹ · Armature · hueso en pose · esto; la curva va con el Armature)
        md.matrix_inverse = ob.data.bones[hb].matrix_local.inverted()
    return co


def _hacer_formula(ob, it, ayuda, E, w):
    """El driver que gira el hueso escondido `ayuda` según la fórmula (en el marco de rivet, como rig.py la lee)."""
    from .conversion import eje_hueso as eh
    h, de = it["hueso"], it.get("de")
    med = _CANTIDAD.get(it.get("cantidad") or "giroY")
    gira = _EJE_GIRA.get(it.get("eje") or "Y")
    if med is None or gira is None:
        return False
    tipo, j, sf = med
    i_de, sgf = eh(E, de, j)
    k = sf * sgf * (0.017453292519943295 if tipo == "ROT" else 1.0)
    jh, sd0 = gira
    i_h, sgh = eh(E, h, jh)
    sd = sd0 * sgh
    pb = ob.pose.bones[ayuda]
    ruta = 'pose.bones["%s"].rotation_euler' % pb.name
    ad = ob.animation_data
    fc = next((x for x in ad.drivers if x.data_path == ruta and x.array_index == i_h), None) if ad else None
    variables = list(fc.driver.variables) if fc else []
    transf = "%s_%s" % (tipo, "XYZ"[i_de])
    # (si otra conexión de este eje ya lee lo mismo, se usa su variable)
    va = next((v for v in variables if v.targets[0].bone_target == de and v.targets[0].transform_type == transf), None)
    nombre = va.name if va else VAR + (str(len(variables)) if variables else "")
    cuerpo = _a_python(it.get("expr"), nombre if k == 1.0 else "-" + nombre if k == -1.0 else "%s/%r" % (nombre, k))
    if cuerpo is None:
        print("rivet: fórmula que Blender no puede usar:", it.get("expr"))
        return False
    # (rivet: grados, girando por su eje; Blender: radianes por el eje del hueso)
    escala = ")*%.10g" % (w * 0.017453292519943295 / sd)
    texto = "(" + cuerpo + escala
    if fc:
        # varias conexiones que giran el mismo eje (la barrita de todos y la de uno solo): se suman, como en rivet.
        # Antes solo valía la primera y las demás barritas no hacían nada en Blender
        antes = fc.driver.expression
        if antes.endswith(escala) and antes.count(")*0.01745") + antes.count(")*-0.01745") == 1:
            texto = antes[:-len(escala)] + "+" + cuerpo + escala  # misma escala: un solo factor al final
        else:
            texto = "%s+%s" % (antes, texto)
        if len(texto.encode()) > 255:
            print("rivet: demasiadas conexiones en el mismo eje de", h, "(Blender no acepta una fórmula tan larga)")
            return False
    else:
        # cada eje en el orden de rivet (la primera conexión, primero)
        letra = "XYZ"[i_h]
        ya = (pb.get("rivet_orden") or "") + letra
        pb["rivet_orden"] = ya
        pb.rotation_mode = ya + "".join(c for c in "XYZ" if c not in ya)
        fc = pb.driver_add("rotation_euler", i_h)
    dr = fc.driver
    dr.type = "SCRIPTED"
    if va is None:
        va = dr.variables.new()
        va.name = nombre
        va.type = "TRANSFORMS"
        t = va.targets[0]
        t.id = ob
        t.bone_target = de
        t.transform_type = transf
        t.transform_space = "LOCAL_SPACE"
        try:
            t.rotation_mode = "AUTO"
        except (AttributeError, TypeError):
            pass
    dr.expression = texto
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
