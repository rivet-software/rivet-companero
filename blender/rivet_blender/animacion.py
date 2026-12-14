# rivet · animación: recibir una toma de rivet y regresarla.
#  recibir(datos): arma (o reusa) un Armature por personaje y le pone las claves como una acción NUEVA
#                  (la acción de antes se queda guardada). Las cámaras y partes sueltas van como objetos.
#  traer(nombre, hornear): lee la acción del Armature y la regresa con los mismos huesos y curvas.
import bpy
import json
from mathutils import Matrix, Vector
import math
from .conversion import K, de_roblox, a_roblox, curva_a_rivet, cf, lista_cf

INTERP_OK = {"LINEAR", "CONSTANT", "SINE", "QUAD", "CUBIC", "QUART", "QUINT", "EXPO", "CIRC", "BACK", "BOUNCE"}


# ---------------------------------------------------------------- curvas de una acción (Blender 4.4+ y anteriores)
def curvas_de(ob):
    ad = ob.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    try:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
        if cb:
            return list(cb.fcurves)
    except Exception:
        pass
    try:
        return list(act.fcurves)
    except Exception:
        return []


def poner_curvas(ob, tabla):
    for fc in curvas_de(ob):
        for kp in fc.keyframe_points:
            x = tabla.get((fc.data_path, int(round(kp.co.x))))
            if x:
                kp.interpolation = x[0]
                if x[0] == "BEZIER":
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"
                elif x[1] != "AUTO":
                    kp.easing = x[1]
        fc.update()


def accion_nueva(ob, nombre):
    """Una acción nueva para el objeto; la de antes se queda guardada (con usuario falso)."""
    ad = ob.animation_data or ob.animation_data_create()
    vieja = ad.action
    if vieja:
        vieja.use_fake_user = True
    act = bpy.data.actions.new(nombre)
    ad.action = act
    return act


# ---------------------------------------------------------------- piezas
def material(nombre, c):
    mt = bpy.data.materials.get(nombre) or bpy.data.materials.new(nombre)
    mt.diffuse_color = (c[0], c[1], c[2], 1)
    return mt


def _cilindro(rx, ry, h, eje, lados=20):
    """Cilindro con su eje en 'eje' ('Z' arriba en Blender = Y de Roblox, 'X' = X de Roblox)."""
    import math as _m
    v, f = [], []
    for i in range(lados):
        a = 2 * _m.pi * i / lados
        c, s_ = _m.cos(a) * rx, _m.sin(a) * ry
        for zz in (-h / 2, h / 2):
            v.append((zz, c, s_) if eje == "X" else (c, s_, zz))
    for i in range(lados):
        j = (i + 1) % lados
        f.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    f.append(tuple(2 * i for i in range(lados))[::-1])
    f.append(tuple(2 * i + 1 for i in range(lados)))
    return v, f


def _esfera(rx, ry, rz, n=12):
    import math as _m
    v, f = [], []
    for i in range(n + 1):
        th = _m.pi * i / n
        for j in range(2 * n):
            ph = 2 * _m.pi * j / (2 * n)
            v.append((rx * _m.sin(th) * _m.cos(ph), ry * _m.sin(th) * _m.sin(ph), rz * _m.cos(th)))
    for i in range(n):
        for j in range(2 * n):
            a, b = i * 2 * n + j, i * 2 * n + (j + 1) % (2 * n)
            f.append((a, b, b + 2 * n, a + 2 * n))
    return v, f


def caja(nombre, t, color, forma=None):
    """Una pieza de Roblox: caja, o la forma que tenga (Head, Ball/Sphere, Cylinder, Wedge). t en studs (X, Y, Z de Roblox)."""
    me = bpy.data.meshes.new(nombre)
    x, y, z = t[0] / 2, t[2] / 2, t[1] / 2
    if forma == "Head":
        v, f = _cilindro(x, y, t[1], "Z")
    elif forma in ("Ball", "Sphere"):
        v, f = _esfera(x, y, z)
    elif forma == "Cylinder":
        v, f = _cilindro(y, z, t[0], "X")
    elif forma == "Wedge":
        # cuña de Roblox: alta atrás (+Z de Roblox = -Y aquí... frente de Roblox es -Z) y baja al frente
        v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, y, z), (x, y, z)]
        f = [(0, 3, 2, 1), (3, 4, 5, 2), (0, 1, 5, 4), (0, 4, 3), (1, 2, 5)]
    else:
        v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
        f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me.from_pydata(v, [], f)
    me.update()
    ob = bpy.data.objects.new(nombre, me)
    ob.color = (color[0], color[1], color[2], 1)
    me.materials.append(material("rivet " + nombre, color))
    return ob


# colores de guía por lado (como las texturas de prueba de los rigs): así se ve a dónde mira cada parte
GUIA = [  # (normal en el espacio de la pieza, nombre, color)
    ((0, -1, 0), "frente", (0.89, 0.15, 0.11)),
    ((0, 1, 0), "atras", (0.0, 0.45, 0.75)),
    ((1, 0, 0), "izquierda", (0.96, 0.72, 0.0)),
    ((-1, 0, 0), "derecha", (0.0, 0.72, 0.33)),
    ((0, 0, 1), "arriba", (0.0, 0.64, 1.0)),
    ((0, 0, -1), "abajo", (0.97, 0.55, 0.0)),
]


def poner_guia(ob):
    """Pinta cada cara de una caja según hacia dónde mira (frente rojo, atrás azul, izquierda amarillo,
    derecha verde, arriba celeste, abajo naranja). Solo cajas: la cabeza y las mallas se quedan con su color."""
    me = ob.data
    if len(me.polygons) != 6:
        return False
    if len(me.materials) < len(GUIA):
        me.materials.clear()
        for _, nombre, c in GUIA:
            me.materials.append(material("rivet guía " + nombre, c))
    for pol in me.polygons:
        n = pol.normal
        mejor = max(range(len(GUIA)), key=lambda i: n.dot(Vector(GUIA[i][0])))
        pol.material_index = mejor
    me.update()
    return True


def coleccion(nombre):
    sc = bpy.context.scene
    col = bpy.data.collections.get(nombre)
    if not col:
        col = bpy.data.collections.new(nombre)
    if col.name not in sc.collection.children:
        try:
            sc.collection.children.link(col)
        except RuntimeError:
            pass
    return col


def modo_objeto():
    ob = bpy.context.view_layer.objects.active
    if ob and ob.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def armadura_de(nombre_actor):
    """El Armature emparejado con un personaje de rivet (o None)."""
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE" and ob.get("rivet_actor") == nombre_actor:
            return ob
    return None


def armar(a, col):
    arm = bpy.data.armatures.new(a["nombre"])
    ob = bpy.data.objects.new(a["nombre"], arm)
    col.objects.link(ob)
    ob.show_in_front = True
    ob["rivet_actor"] = a["nombre"]
    if a.get("raiz0"):
        ob.matrix_world = de_roblox(a["raiz0"])
        ob["rivet_raiz0"] = json.dumps(a["raiz0"])
    inv = ob.matrix_world.inverted()
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    largo = {h["n"]: 0.4 for h in a["huesos"]}
    for c in a.get("cajas", []):
        if c["hueso"] in largo:
            largo[c["hueso"]] = max(0.2, max(c["t"]) * 0.5)
    for h in a["huesos"]:
        eb = arm.edit_bones.new(h["n"])
        eb.head = (0, 0, 0)
        eb.tail = (0, largo[h["n"]], 0)
        eb.matrix = inv @ de_roblox(h["B"])
    for h in a["huesos"]:
        if h.get("papa"):
            eb = arm.edit_bones[h["n"]]
            eb.parent = arm.edit_bones[h["papa"]]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    ob["rivet_cajas"] = json.dumps([{"n": c["n"], "hueso": c["hueso"], "cf": c["cf"], "t": c["t"]} for c in a.get("cajas", [])])
    for c in a.get("cajas", []):
        cj = caja(c["n"], c["t"], c["c"], c.get("f"))
        cj["rivet_pieza"] = True
        if not c.get("f") and not c.get("tr"):
            poner_guia(cj)
        if c.get("tr"):
            cj.color[3] = 1 - c["tr"]
            for mt in cj.data.materials:
                mt.diffuse_color[3] = 1 - c["tr"]
                try:
                    mt.surface_render_method = "BLENDED"
                except AttributeError:
                    mt.blend_method = "BLEND"
        col.objects.link(cj)
        cj.parent = ob
        cj.parent_type = "BONE"
        cj.parent_bone = c["hueso"]
        bpy.context.view_layer.update()
        cj.matrix_world = de_roblox(c["cf"])
    # que el cuerpo no se pueda elegir por error: en la vista solo se agarran los controles
    for o in col.objects:
        if o.get("rivet_pieza") and o.parent == ob:
            o.hide_select = True
    try:
        poner_formas(ob)
    except Exception as e:  # noqa: BLE001 — si algo falla, se queda con los palitos de siempre
        print("rivet: formas", e)
    return ob


# ---------------------------------------------------------------- controles bonitos
_ARISTAS = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]


def _lado(nombre):
    n = nombre.lower()
    if "left" in n or n.endswith(".l") or n.endswith("_l") or "izq" in n:
        return "THEME04"  # azul
    if "right" in n or n.endswith(".r") or n.endswith("_r") or "der" in n:
        return "THEME01"  # rojo
    return "THEME09"  # amarillo: el centro (torso, cabeza)


def poner_formas(ob):
    """Cada hueso se ve como una caja de alambre que abraza su parte (como los rigs hechos a mano), de color
    según el lado, en vez del palito. Se agarra dando clic en sus orillas. Solo cambia cómo se ve."""
    try:
        cajas = json.loads(ob.get("rivet_cajas") or "[]")
    except ValueError:
        cajas = []
    try:
        r0 = de_roblox(json.loads(ob["rivet_raiz0"])) if ob.get("rivet_raiz0") else ob.matrix_world.copy()
    except (ValueError, KeyError):
        r0 = ob.matrix_world.copy()
    # la caja más grande de cada hueso es su parte
    mejor = {}
    for c in cajas:
        v = c["t"][0] * c["t"][1] * c["t"][2]
        if c["hueso"] not in mejor or v > mejor[c["hueso"]][0]:
            mejor[c["hueso"]] = (v, c)
    hechas = 0
    for pb in ob.pose.bones:
        try:
            pb.color.palette = _lado(pb.name)
        except AttributeError:
            pass
        if pb.name not in mejor:
            continue
        c = mejor[pb.name][1]
        P = de_roblox(c["cf"])  # la parte en el mundo de descanso; sus ejes: X ancho, Y fondo, Z alto
        ext = [c["t"][0] / 2, c["t"][2] / 2, c["t"][1] / 2]
        # dónde está la articulación, vista desde la parte
        J = P.inverted() @ (r0 @ pb.bone.head_local)
        L = max(range(3), key=lambda i: ext[i] + (0.01 if i == 2 else 0))  # el eje largo (si empatan, el alto)
        otros = [i for i in range(3) if i != L]
        verts, aristas = [], []
        if "head" in pb.name.lower() or "cabeza" in pb.name.lower():
            # la cabeza: un aro alrededor
            r = max(ext[otros[0]], ext[otros[1]]) * 1.35 + 0.1
            for k in range(24):
                v = [0.0, 0.0, 0.0]
                v[otros[0]] = r * math.cos(k / 24 * math.tau)
                v[otros[1]] = r * math.sin(k / 24 * math.tau)
                v[L] = -ext[L] * 0.15
                verts.append(v)
                aristas.append((k, (k + 1) % 24))
        else:
            # brazos, piernas y torso: una banda alrededor, del lado de su articulación (como en los rigs a mano)
            centro = 0.0
            if abs(J[L]) > ext[L] * 0.3:
                lado = 1.0 if J[L] > 0 else -1.0
                centro = lado * max(0.0, ext[L] - min(0.45, ext[L] * 0.35))
            h = min(0.16, ext[L] * 0.3)
            a0, a1 = ext[otros[0]] * 1.25 + 0.06, ext[otros[1]] * 1.25 + 0.06
            for (sl, s0, s1) in [(-1, -1, -1), (-1, 1, -1), (-1, 1, 1), (-1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]:
                v = [0.0, 0.0, 0.0]
                v[L] = centro + sl * h
                v[otros[0]] = s0 * a0
                v[otros[1]] = s1 * a1
                verts.append(v)
            aristas = list(_ARISTAS)
        # de la parte (en el mundo de descanso) al espacio del hueso en descanso
        m = (r0 @ pb.bone.matrix_local).inverted() @ P
        nombre = "rivet forma · %s · %s" % (ob.name, pb.name)
        me = bpy.data.meshes.get(nombre) or bpy.data.meshes.new(nombre)
        me.clear_geometry()
        me.from_pydata([tuple(m @ Vector(e)) for e in verts], aristas, [])
        me.update()
        fo = bpy.data.objects.get(nombre) or bpy.data.objects.new(nombre, me)
        fo.data = me
        pb.custom_shape = fo
        pb.use_custom_shape_bone_size = False
        try:
            pb.custom_shape_wire_width = 2.5
        except AttributeError:
            pass
        hechas += 1
    ob.data.show_names = False
    ob["rivet_formas"] = 3  # sube este número si cambian las formas: los rigs viejos se ponen al día
    return hechas


def c1_guardados(ob):
    try:
        return json.loads(ob.get("rivet_c1") or "{}")
    except ValueError:
        return {}


def claves_huesos(ob, a):
    """Las claves de rivet vienen como C1clave^-1 * C1descanso (el descanso que rivet usó al mandar).
    Si este Armature se armó con otro descanso, se pasan al suyo: así una toma nueva cae bien en un rig viejo."""
    tabla = {}
    n = 0
    c1s = c1_guardados(ob)
    for h in a["huesos"]:
        pb = ob.pose.bones.get(h["n"])
        if not pb:
            continue
        ajuste = None
        if h.get("c1"):
            if h["n"] not in c1s:
                c1s[h["n"]] = h["c1"]
            elif any(abs(x - y) > 1e-5 for x, y in zip(c1s[h["n"]], h["c1"])):
                ajuste = cf(h["c1"]).inverted() @ cf(c1s[h["n"]])
        pb.rotation_mode = "QUATERNION"
        q0 = None
        for (f, c, ip, ea) in h["k"]:
            if ajuste is not None:
                c = lista_cf(cf(c) @ ajuste)
            m = de_roblox(c)
            q = m.to_quaternion()
            if q0 is not None and q0.dot(q) < 0:
                q.negate()
            q0 = q
            pb.location = m.translation
            pb.rotation_quaternion = q
            pb.keyframe_insert("location", frame=f, group=h["n"])
            pb.keyframe_insert("rotation_quaternion", frame=f, group=h["n"])
            for r in ("location", "rotation_quaternion"):
                tabla[('pose.bones["%s"].%s' % (h["n"], r), f)] = (ip, ea)
            n += 1
    ob["rivet_c1"] = json.dumps(c1s)
    poner_curvas(ob, tabla)
    return n


def claves_objeto(o, ks, camara=False):
    o.rotation_mode = "QUATERNION"
    tabla = {}
    q0 = None
    for (f, c, ip, ea) in ks:
        m = de_roblox(c)
        if camara:
            m = m @ K.to_4x4()  # las dos cámaras ven hacia su -Z: se acomodan los ejes
        q = m.to_quaternion()
        if q0 is not None and q0.dot(q) < 0:
            q.negate()
        q0 = q
        o.location = m.translation
        o.rotation_quaternion = q
        o.keyframe_insert("location", frame=f, group="Objeto")
        o.keyframe_insert("rotation_quaternion", frame=f, group="Objeto")
        tabla[("location", f)] = (ip, ea)
        tabla[("rotation_quaternion", f)] = (ip, ea)
    poner_curvas(o, tabla)
    return len(ks)


def limpiar_claves(ob):
    """Quita todas las claves de la acción actual (en vivo: la misma acción se reescribe, no se junta basura)."""
    for fc in curvas_de(ob):
        fc.keyframe_points.clear()


def asegurar_curvas(ob):
    """Curvas vacías de lugar y giro para cada hueso. Blender 5 trae prendido "Only Insert Available": la
    clave automática solo pone claves en curvas que ya existen, y una toma sin claves no tiene ninguna."""
    ad = ob.animation_data
    act = ad.action if ad else None
    if act is None or not hasattr(act, "fcurve_ensure_for_datablock"):
        return 0
    n = 0
    for pb in ob.pose.bones:
        base = 'pose.bones["%s"].' % pb.name.replace('"', '\\"')
        for prop, k in (("location", 3), ("rotation_quaternion", 4)):
            for i in range(k):
                try:
                    act.fcurve_ensure_for_datablock(ob, base + prop, index=i, group_name=pb.name)
                    n += 1
                except Exception:
                    pass
    return n


def recibir(d):
    """Una toma de rivet (ver rivet: Blender.datos). Regresa un resumen.
    d["vivo"]: viene sola de rivet en vivo; reescribe la acción que ya tiene cada Armature (no hace una nueva)
    y no te saca del modo en que estás si no hace falta armar uno nuevo."""
    vivo = bool(d.get("vivo"))
    hay_que_armar = any(
        armadura_de(a["nombre"]) is None
        or any(h["n"] not in armadura_de(a["nombre"]).data.bones for h in a["huesos"])
        for a in d.get("actores", []))
    if not vivo or hay_que_armar:
        modo_objeto()
    sc = bpy.context.scene
    sc.render.fps = int(d.get("fps") or 60)
    sc.frame_start = 0
    sc.frame_end = max(1, int(d.get("largo") or 1))
    f0 = sc.frame_current
    sc.frame_set(0)
    toma = str(d.get("nombre") or "toma")
    col = coleccion("rivet " + toma)
    res = {"nuevos": [], "emparejados": [], "claves": 0, "sueltos": 0}
    for a in d.get("actores", []):
        ob = armadura_de(a["nombre"])
        faltan = ob is not None and any(h["n"] not in ob.data.bones for h in a["huesos"])
        if ob is None or faltan:
            if ob is not None:
                ob["rivet_actor"] = a["nombre"] + " (viejo)"
            ob = armar(a, col)
            res["nuevos"].append(ob.name)
        else:
            res["emparejados"].append(ob.name)
            if ob.get("rivet_formas") != 3:
                try:
                    poner_formas(ob)
                    for o in ob.children:
                        if o.get("rivet_pieza"):
                            o.hide_select = True
                            if o.type == "MESH" and o.color[3] > 0.99:
                                poner_guia(o)
                except Exception as e:  # noqa: BLE001
                    print("rivet: formas", e)
        ob["rivet_toma"] = toma
        ad = ob.animation_data
        if vivo and ad and ad.action:
            limpiar_claves(ob)
        else:
            accion_nueva(ob, "%s · %s" % (toma, a["nombre"]))
        # las claves van en la pose de descanso de cada hueso: se limpia la pose antes
        for pb in ob.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        if a.get("raiz0") and not a.get("raiz"):
            ob.matrix_world = de_roblox(a["raiz0"])
        res["claves"] += claves_huesos(ob, a)
        asegurar_curvas(ob)
        if a.get("raiz"):
            res["claves"] += claves_objeto(ob, a["raiz"])
    for s in d.get("sueltos", []):
        nombre = "rivet " + s["n"]
        o = bpy.data.objects.get(nombre)
        if o is None:
            if s.get("cam"):
                cd = bpy.data.cameras.new(nombre)
                cd.sensor_fit = "VERTICAL"
                o = bpy.data.objects.new(nombre, cd)
            else:
                o = caja(nombre, s["t"], (0.8, 0.8, 0.8))
            col.objects.link(o)
        o["rivet_suelto"] = s["n"]
        if vivo and o.animation_data and o.animation_data.action:
            limpiar_claves(o)
        else:
            accion_nueva(o, "%s · %s" % (toma, s["n"]))
        claves_objeto(o, s["k"], bool(s.get("cam")))
        if s.get("cam") and o.type == "CAMERA":
            for (f, v, ip, ea) in s.get("fov", []):
                o.data.angle_y = math.radians(v)
                o.data.keyframe_insert("lens", frame=f)
        res["sueltos"] += 1
    sc.frame_set(f0)
    if vivo:
        # que tu Cmd+Z en Blender no se salte lo que llegó de rivet
        try:
            bpy.ops.ed.undo_push(message="rivet en vivo")
        except Exception:
            pass
    return res


# ---------------------------------------------------------------- de regreso a rivet
def _hueso_de(data_path):
    if not data_path.startswith('pose.bones["'):
        return None
    return data_path[len('pose.bones["'):].split('"]', 1)[0]


def traer(nombre=None, hornear=False):
    """La acción de un Armature como claves de rivet. nombre = el personaje de rivet (o el del objeto)."""
    ob = armadura_de(nombre) if nombre else None
    if ob is None and nombre:
        x = bpy.data.objects.get(nombre)
        ob = x if x and x.type == "ARMATURE" else None
    if ob is None:
        x = bpy.context.view_layer.objects.active
        ob = x if x and x.type == "ARMATURE" else None
    if ob is None:
        raise ValueError("no_armadura")
    fcs = curvas_de(ob)
    if not fcs:
        raise ValueError("sin_animacion")
    # frames con clave de cada hueso, y cómo es la curva que sale de cada una
    porHueso = {}
    curva = {}
    RAIZ = "\x00raiz"
    for fc in fcs:
        h = _hueso_de(fc.data_path)
        if h is None and fc.data_path in ("location", "rotation_quaternion", "rotation_euler"):
            h = RAIZ
        if not h or (h != RAIZ and h not in ob.pose.bones):
            continue
        if not len(fc.keyframe_points):
            continue  # curva vacía (las que se ponen para la clave automática)
        fr = porHueso.setdefault(h, set())
        for kp in fc.keyframe_points:
            f = int(round(kp.co.x))
            fr.add(f)
            c = curva_a_rivet(kp)
            # si algún canal tiene una curva que rivet no tiene, ese tramo se hornea (gana el None)
            if c[0] is None or (h, f) not in curva:
                curva[(h, f)] = c
            elif curva[(h, f)][0] is not None and (fc.data_path.endswith("rotation_quaternion") or fc.data_path.endswith("rotation_euler")):
                curva[(h, f)] = c
    if not porHueso:
        raise ValueError("sin_animacion")
    a = min(min(s) for s in porHueso.values())
    b = max(max(s) for s in porHueso.values())
    sc = bpy.context.scene
    f0 = sc.frame_current
    # lo que Blender tiene y rivet no (ELASTIC, Bezier con manijas movidas): se hornea ese tramo
    for h, fr in porHueso.items():
        fl = sorted(fr)
        extra = set()
        for i in range(len(fl) - 1):
            t, _ = curva.get((h, fl[i]), (None, None))
            if hornear or t is None:
                extra.update(range(fl[i] + 1, fl[i + 1]))
                curva[(h, fl[i])] = ("Linear", "In")
                for g in range(fl[i] + 1, fl[i + 1]):
                    curva[(h, g)] = ("Linear", "In")
        fr.update(extra)
    todos = sorted(set().union(*porHueso.values()))
    salida = {h: [] for h in porHueso}
    for f in todos:
        sc.frame_set(f)
        for h, fr in porHueso.items():
            if f in fr:
                m = ob.matrix_world if h == RAIZ else ob.pose.bones[h].matrix_basis
                t, d = curva.get((h, f), ("Linear", "In"))
                salida[h].append([f, a_roblox(m), t or "Linear", d or "In"])
    sc.frame_set(f0)
    raiz = salida.pop(RAIZ, None)
    act = ob.animation_data.action
    return {"raiz": raiz,"armadura": ob.name, "actor": ob.get("rivet_actor") or ob.name, "accion": act.name if act else "",
            "fps": sc.render.fps, "inicio": a, "fin": b, "huesos": salida, "c1": c1_guardados(ob)}


# ---------------------------------------------------------------- en vivo: la pose y el frame de ahorita
def pose_ahora():
    """La pose que se ve ahorita en cada Armature emparejado (aunque no tenga clave) y el frame actual."""
    sc = bpy.context.scene
    actores = []
    for ob in bpy.data.objects:
        if ob.type != "ARMATURE" or not ob.get("rivet_actor"):
            continue
        actores.append({"actor": ob.get("rivet_actor"), "raiz": a_roblox(ob.matrix_world),
                        "huesos": {pb.name: a_roblox(pb.matrix_basis) for pb in ob.pose.bones},
                        "c1": c1_guardados(ob)})
    return {"frame": sc.frame_current, "fps": sc.render.fps, "actores": actores}


def ir_a_frame(f):
    sc = bpy.context.scene
    f = int(f)
    if sc.frame_current != f:
        sc.frame_set(f)
    return sc.frame_current
