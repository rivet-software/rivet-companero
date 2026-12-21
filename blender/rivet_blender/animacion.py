# rivet · animación: recibir una toma de rivet y regresarla.
#  recibir(datos): arma (o reusa) un Armature por personaje y le pone las claves como una acción NUEVA
#                  (la acción de antes se queda guardada). Las cámaras y partes sueltas van como objetos.
#  traer(nombre, hornear): lee la acción del Armature y la regresa con los mismos huesos y curvas.
import bpy
import json
import hashlib
from array import array
from mathutils import Matrix, Vector
import math
from .conversion import K, de_roblox, a_roblox, curva_a_rivet, cf, lista_cf, ejes, a_blender, a_rivet, canales_a_blender, es_permutacion, poner_mundo
from . import r6ik

INTERP_OK = {"LINEAR", "CONSTANT", "SINE", "QUAD", "CUBIC", "QUART", "QUINT", "EXPO", "CIRC", "BACK", "BOUNCE"}


# ---------------------------------------------------------------- curvas de una acción (Blender 4.4+ y anteriores)
def _curvas_id(idb):
    """Las curvas de la acción de cualquier cosa animable (p. ej. los datos de una cámara)."""
    ad = getattr(idb, "animation_data", None)
    if not ad or not ad.action:
        return []
    try:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
        return list(cb.fcurves) if cb else []
    except Exception:  # noqa: BLE001
        return list(getattr(ad.action, "fcurves", []))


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
        mia = False
        for kp in fc.keyframe_points:
            x = tabla.get((fc.data_path, int(round(kp.co.x))))
            if x:
                mia = True
                kp.interpolation = x[0]
                if x[0] == "BEZIER":
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"
                elif x[1] != "AUTO":
                    kp.easing = x[1]
        if mia:
            # manijas automáticas sin suavizado global (el de Blender 5 por omisión): las mismas cuentas que rivet
            try:
                fc.auto_smoothing = "NONE"
            except (AttributeError, TypeError):
                pass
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


def _cabeza(rx, ry, h, lados=32, n=6):
    """La cabeza de Roblox: un cilindro con los bordes de arriba y abajo redondos."""
    rc = min(rx, ry, h / 2) * 0.45
    perfil = [(0.0, -h / 2)]
    for i in range(n + 1):  # borde de abajo
        a = math.pi * 1.5 + (math.pi / 2) * i / n
        perfil.append((1 - rc / max(rx, 1e-6) + rc / max(rx, 1e-6) * math.cos(a), -h / 2 + rc + rc * math.sin(a)))
    for i in range(n + 1):  # borde de arriba
        a = (math.pi / 2) * i / n
        perfil.append((1 - rc / max(rx, 1e-6) + rc / max(rx, 1e-6) * math.cos(a), h / 2 - rc + rc * math.sin(a)))
    perfil.append((0.0, h / 2))
    v, f = [], []
    for k, (r, z) in enumerate(perfil):
        for i in range(lados):
            a = 2 * math.pi * i / lados
            v.append((r * rx * math.cos(a), r * ry * math.sin(a), z))
    for k in range(len(perfil) - 1):
        for i in range(lados):
            j = (i + 1) % lados
            a, b = k * lados + i, k * lados + j
            f.append((a, b, b + lados, a + lados))
    return v, f


def ruta_rbxasset(u):
    """rbxasset://textures/face.png -> el archivo dentro de Roblox Studio en esta compu (o None)."""
    import os
    import glob
    if not u or not u.startswith("rbxasset://"):
        return None
    rel = u[len("rbxasset://"):]
    cands = ["/Applications/RobloxStudio.app/Contents/Resources/content/",
             os.path.expanduser("~/Applications/RobloxStudio.app/Contents/Resources/content/")]
    la = os.environ.get("LOCALAPPDATA")
    if la:
        cands += sorted(glob.glob(os.path.join(la, "Roblox", "Versions", "*", "content", "")), reverse=True)
    for c in cands:
        x = os.path.join(c, rel)
        if os.path.isfile(x):
            return x
    return None


def _imagen_neutra():
    """La cara de las cabezas R15 de rivet (ojos ovalados y boca recta): su textura no se puede leer en Studio."""
    im = bpy.data.images.get("rivet cara neutra")
    if im:
        return im
    n = 128
    im = bpy.data.images.new("rivet cara neutra", n, n, alpha=True)
    px = [0.0] * (n * n * 4)
    for y in range(n):
        for x in range(n):
            u, v = (x + 0.5) / n, (y + 0.5) / n
            ojo = any(((u - cx) / 0.033) ** 2 + ((v - 0.63) / 0.065) ** 2 <= 1 for cx in (0.40, 0.60))
            boca = abs(v - 0.16) <= 0.014 and abs(u - 0.5) <= 0.12
            if ojo or boca:
                i = (y * n + x) * 4
                px[i:i + 4] = [0.02, 0.02, 0.02, 1.0]
    im.pixels[:] = px
    im.pack()
    return im


def poner_cara(ob, textura):
    """La cara clásica como en Roblox: la calcomanía de enfrente, proyectada de frente sobre la cabeza."""
    ruta = None if textura == "rivet:neutra" else ruta_rbxasset(textura)
    if not ruta and textura != "rivet:neutra":
        return None
    me0 = ob.data
    xs = [v.co.x for v in me0.vertices]
    zs = [v.co.z for v in me0.vertices]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    vi, vs, fs = {}, [], []
    for p in me0.polygons:
        if p.normal.y > -0.15:
            continue
        cara = []
        for i in p.vertices:
            if i not in vi:
                co = me0.vertices[i].co
                vi[i] = len(vs)
                vs.append((co.x * 1.004, co.y * 1.004 - 0.001, co.z))
            cara.append(vi[i])
        fs.append(tuple(cara))
    if not fs:
        return None
    me = bpy.data.meshes.new(ob.name + " · cara")
    me.from_pydata(vs, [], fs)
    uv = me.uv_layers.new(name="UVMap")
    for lp in me.loops:
        co = vs[lp.vertex_index]
        # frente de la parte = -Y; la izquierda de la imagen queda a la derecha del personaje (+X de Blender)
        uv.data[lp.index].uv = ((x1 - co[0]) / max(x1 - x0, 1e-6), (co[2] - z0) / max(z1 - z0, 1e-6))
    for p in me.polygons:
        p.use_smooth = True
    nm = "rivet cara" + (" neutra" if not ruta else "")
    mt = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
    if not mt.node_tree or not mt.node_tree.nodes.get("rivet cara"):
        mt.use_nodes = True
        nt = mt.node_tree
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.name = "rivet cara"
        tx.image = bpy.data.images.load(ruta, check_existing=True) if ruta else _imagen_neutra()
        tx.interpolation = "Closest"
        if bs:
            nt.links.new(tx.outputs["Color"], bs.inputs["Base Color"])
            nt.links.new(tx.outputs["Alpha"], bs.inputs["Alpha"])
        try:
            mt.surface_render_method = "BLENDED"
        except AttributeError:
            mt.blend_method = "BLEND"
    mt.diffuse_color = (0.1, 0.1, 0.1, 1)
    me.materials.append(mt)
    o = bpy.data.objects.new(ob.name + " · cara", me)
    o["rivet_pieza"] = True
    return o


# ---------------------------------------------------------------- mallas que se doblan (con piel)
# rivet manda la malla completa una vez, con su huella ("gk"); después, en vivo, solo la huella. Aquí se guarda para
# volver a armarla si el rig se rehace. Si Blender se reinició y ya no la tiene, se le pide otra vez a rivet.
_MALLAS = {}
PIEL = "rivet piel"


def completar_mallas(d):
    """Pone la malla a las piezas que llegaron solo con su huella. False: falta alguna (rivet la manda otra vez)."""
    usadas = set()
    falta = False
    for a in d.get("actores", []):
        for c in a.get("cajas", []):
            gk = c.get("gk")
            if not gk:
                continue
            usadas.add(gk)
            if c.get("g"):
                _MALLAS[gk] = c["g"]
            elif gk in _MALLAS:
                c["g"] = _MALLAS[gk]
            else:
                falta = True
    if usadas and not falta and len(_MALLAS) > len(usadas) + 8:
        for k in [k for k in _MALLAS if k not in usadas]:
            del _MALLAS[k]
    return not falta


def _con_piel(a):
    return any(c.get("gk") for c in a.get("cajas", []))


def _malla_tuya(ob):
    """¿Este Armature ya mueve una malla hecha en Blender (no puesta por rivet)? Entonces la que rivet manda de ese rig
    es la misma: no se encima otra."""
    return any(o.type == "MESH" and not o.get("rivet_pieza")
               and (o.parent == ob or any(m.type == "ARMATURE" and m.object == ob for m in o.modifiers))
               for o in bpy.data.objects)


def _piel_vieja(ob, a):
    """¿La piel que llega es otra que la que está puesta? (la pintaste en el taller de rivet, o antes era una caja)"""
    nuevas = sorted(str(c["gk"]) for c in a.get("cajas", []) if c.get("gk"))
    if not nuevas:
        return False
    return nuevas != sorted(str(o["rivet_gk"]) for o in ob.children if o.get("rivet_gk"))


def _poner_piel(cj, ob, g):
    """Los pesos de cada punto como grupos con el nombre de su hueso y un modificador Armature: se dobla igual que en
    Roblox (hasta 4 huesos por punto, mezcla lineal)."""
    p = g["p"]
    nombres = p["h"]
    grupos = [cj.vertex_groups.new(name=n) for n in nombres]
    q, w = p["q"], p["w"]
    juntos = {}  # (hueso, peso) -> puntos: así Blender recibe pocos llamados
    for i in range(len(q)):
        if w[i] > 0:
            juntos.setdefault((q[i], w[i]), []).append(i // 4)
    n = len(cj.data.vertices)
    for (h, peso), vs in juntos.items():
        grupos[h].add([v for v in vs if v < n], peso / 1000, "REPLACE")
    m = cj.modifiers.new(PIEL, "ARMATURE")
    m.object = ob
    m.use_vertex_groups = True
    m.use_bone_envelopes = False


def pieza_malla(nombre, g, color):
    """Una parte con su malla de verdad (la que se ve en Studio). Los puntos llegan en el espacio de la parte (Roblox)."""
    v = g["v"]
    pts = [tuple(K @ Vector((v[i], v[i + 1], v[i + 2]))) for i in range(0, len(v) - 2, 3)]
    t = g["i"]
    caras = [(t[i], t[i + 1], t[i + 2]) for i in range(0, len(t) - 2, 3)]
    me = bpy.data.meshes.new(nombre)
    me.from_pydata(pts, [], caras)
    me.validate()  # (quita caras repetidas; los puntos se quedan en su orden: los pesos van por punto)
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(40))
    except Exception:  # noqa: BLE001 — Blender viejo: queda liso
        pass
    me.update()
    ob = bpy.data.objects.new(nombre, me)
    ob.color = (color[0], color[1], color[2], 1)
    # el material con el nombre del objeto (único): dos personajes con una parte "Head" no se pisan el color
    me.materials.append(material("rivet " + ob.name, color))
    return ob


def caja(nombre, t, color, forma=None):
    """Una pieza de Roblox: caja, o la forma que tenga (Head, Ball/Sphere, Cylinder, Wedge). t en studs (X, Y, Z de Roblox)."""
    me = bpy.data.meshes.new(nombre)
    x, y, z = t[0] / 2, t[2] / 2, t[1] / 2
    if forma == "Head":
        v, f = _cabeza(x, y, t[1])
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
    # el material con el nombre del objeto (único): dos personajes con una parte "Head" no se pisan el color
    me.materials.append(material("rivet " + ob.name, color))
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


def armadura_de(nombre_actor, actor_id=None):
    """El Armature emparejado con un personaje de rivet (o None). Con su código fijo (rivet 0.707+) se encuentra
    aunque lo hayas renombrado en rivet."""
    if actor_id:
        for ob in bpy.data.objects:
            if (ob.type == "ARMATURE" and ob.get("rivet_actor_id") == str(actor_id)
                    and not str(ob.get("rivet_actor") or "").endswith("(viejo)")):
                return ob
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE" and ob.get("rivet_actor") == nombre_actor:
            return ob
    return None


def ids_de(ob):
    """{nombre del hueso: su código fijo de rivet} (los que lo tienen)."""
    if ob is None or ob.type != "ARMATURE":
        return {}
    return {b.name: str(b["rivet_id"]) for b in ob.data.bones if b.get("rivet_id")}


def _remapear(v, mapa):
    """Cambia nombres viejos de hueso por los nuevos dentro de lo que rivet guardó en el Armature (llaves de
    diccionarios y los campos hueso/papa)."""
    if isinstance(v, dict):
        r = {}
        for k, x in v.items():
            k2 = mapa.get(k, k) if isinstance(k, str) else k
            if k in ("hueso", "papa") and isinstance(x, str):
                r[k2] = mapa.get(x, x)
            else:
                r[k2] = _remapear(x, mapa)
        return r
    if isinstance(v, list):
        return [_remapear(x, mapa) for x in v]
    return v


def _renombrar_huesos(ob, huesos):
    """Los huesos llevan el código fijo de su pieza de rivet. Si aquí uno se llama distinto (lo renombraste en
    rivet, o era «Part.2» y ahora es «Part.3»), se renombra aquí: Blender cambia solo sus claves, grupos y
    restricciones, y aquí se cambian las notas de rivet del Armature. Regresa cuántos cambió."""
    quiere = {str(h["id"]): h["n"] for h in huesos if h.get("id")}
    if not quiere:
        return 0
    por_nombre = {n: i for i, n in quiere.items()}
    edit = ob.mode == "EDIT"
    col = ob.data.edit_bones if edit else ob.data.bones
    # de antes de los códigos (o con uno que rivet ya no tiene, p. ej. una copia de trabajo que no guardaste): el
    # que se llama igual es el mismo
    for b in col:
        if (b.name in por_nombre and str(b.get("rivet_id") or "") not in quiere
                and not any(x.get("rivet_id") == por_nombre[b.name] for x in col)):
            b["rivet_id"] = por_nombre[b.name]
    cambiar = [(b, quiere[str(b["rivet_id"])]) for b in col
               if b.get("rivet_id") and str(b["rivet_id"]) in quiere and b.name != quiere[str(b["rivet_id"])]]
    if not cambiar:
        return 0
    mapa = {}
    # en dos pasos, por si dos se intercambian el nombre
    for i, (b, n) in enumerate(cambiar):
        mapa[b.name] = n
        b.name = "rivet_tmp_%d" % i
    for b, n in cambiar:
        otro = col.get(n)
        if otro is not None and otro != b:
            # uno sin código (hecho aquí) tenía ese nombre: se queda, con otro nombre
            otro.name = n + " (de Blender)"
        b.name = n
    for k in list(ob.keys()):
        if not k.startswith("rivet_") or not isinstance(ob[k], str) or not ob[k][:1] in "[{":
            continue
        try:
            v = json.loads(ob[k])
        except Exception:  # noqa: BLE001
            continue
        ob[k] = json.dumps(_remapear(v, mapa))
    print("rivet: renombré", len(cambiar), "huesos de", ob.name, "como en rivet:", mapa)
    return len(cambiar)


def reconciliar(a):
    """Antes de recibir un personaje de rivet: si ya está aquí con otro nombre (lo renombraste en rivet) o
    algún hueso cambió de nombre, se renombra aquí. Así nada se confunde ni se rehace por un nombre."""
    aid = str(a["id"]) if a.get("id") else None
    ob = armadura_de(a["nombre"], aid)
    if ob is None:
        return 0
    n = 0
    viejo = ob.get("rivet_actor")
    if aid and viejo != a["nombre"]:
        fu = fuente_de(viejo) if viejo else None
        ob["rivet_actor"] = a["nombre"]
        if ob.name == viejo:
            ob.name = a["nombre"]
        if fu is not None:
            fu["rivet_fuente"] = a["nombre"]
        print("rivet:", viejo, "ahora se llama", a["nombre"])
        n += 1
    if aid:
        ob["rivet_actor_id"] = aid
    if not r6ik.es_rig(ob):
        n += _renombrar_huesos(ob, a.get("huesos") or [])
    fu = fuente_de(a["nombre"])
    if fu is not None:
        n += _renombrar_huesos(fu, a.get("huesos") or [])
    return n


def poner_piezas(ob, a, col):
    """El cuerpo que se ve: la malla de verdad de cada parte si Studio la pudo leer; si no, su forma (caja, cabeza...)."""
    for o in list(ob.children):
        if o.get("rivet_pieza"):
            for h in list(o.children):
                bpy.data.objects.remove(h)
            bpy.data.objects.remove(o)
    # las piezas se pegan con el rig en reposo (si ya está animado, la pose no se cuela en el pegado)
    pos0 = ob.data.pose_position
    ob.data.pose_position = "REST"
    bpy.context.view_layer.update()
    try:
        _piezas(ob, a, col)
    finally:
        ob.data.pose_position = pos0
        bpy.context.view_layer.update()


def _piezas(ob, a, col):
    ob["rivet_cajas"] = json.dumps([{"n": c["n"], "hueso": c["hueso"], "cf": c["cf"], "t": c["t"],
                                    **({"piel": 1} if c.get("gk") else {})} for c in a.get("cajas", [])])
    for c in a.get("cajas", []):
        if c.get("g"):
            cj = pieza_malla(c["n"], c["g"], c["c"])
        else:
            cj = caja(c["n"], c["t"], c["c"], c.get("f"))
        cj["rivet_pieza"] = True
        if c.get("f") == "Head":
            for p in cj.data.polygons:
                p.use_smooth = True
        if not c.get("g") and not c.get("f") and not c.get("tr"):
            poner_guia(cj)
        if c.get("tr"):
            if c["tr"] >= 0.99:
                # invisible en Studio (los huesos de rivet, el HumanoidRootPart): tampoco se ve aquí. El hueso del
                # Armature ya lo dibuja; antes salía como una caja gris en el modo de color de material
                cj["rivet_invisible"] = True
                cj.hide_viewport = True
                cj.hide_render = True
            cj.color[3] = 1 - c["tr"]
            for mt in cj.data.materials:
                mt.diffuse_color[3] = 1 - c["tr"]
                try:
                    mt.surface_render_method = "BLENDED"
                except AttributeError:
                    mt.blend_method = "BLEND"
        col.objects.link(cj)
        cj.parent = ob
        piel = bool(c.get("g") and c["g"].get("p"))
        if piel:
            cj["rivet_gk"] = str(c.get("gk") or "")
            # (dn: la malla solo cuelga del rig; ese hueso es uno tuyo y se sigue viendo)
            if not c.get("dn"):
                ob["rivet_hueso_malla"] = c["hueso"]
            elif ob.get("rivet_hueso_malla") == c["hueso"]:
                del ob["rivet_hueso_malla"]
        else:
            cj.parent_type = "BONE"
            cj.parent_bone = c["hueso"]
        bpy.context.view_layer.update()
        cj.matrix_world = de_roblox(c["cf"])
        if piel:
            _poner_piel(cj, ob, c["g"])
        if c.get("cara"):
            try:
                ca = poner_cara(cj, c["cara"])
            except Exception as e:  # noqa: BLE001 — sin cara se ve igual que antes
                print("rivet: cara", e)
                ca = None
            if ca:
                col.objects.link(ca)
                ca.parent = cj
                ca.matrix_parent_inverse = Matrix()
    ob["rivet_mallas"] = 1 if any(c.get("g") or c.get("cara") for c in a.get("cajas", [])) else 0
    for o in col.objects:
        if o.get("rivet_pieza") and o.parent is not None and (o.parent == ob or o.parent.parent == ob):
            o.hide_select = True


def armar(a, col, fuente=False):
    arm = bpy.data.armatures.new(a["nombre"] + (" · datos" if fuente else ""))
    ob = bpy.data.objects.new(a["nombre"] + (" · datos" if fuente else ""), arm)
    col.objects.link(ob)
    # los controles se tapan con el cuerpo, como en los rigs a mano (el círculo del piso se sigue viendo). En una malla de
    # una sola pieza los huesos van por dentro: ahí se ven siempre, si no, no habría de dónde agarrarlos
    ob.show_in_front = _con_piel(a)
    if fuente:
        ob["rivet_fuente"] = a["nombre"]
    else:
        ob["rivet_actor"] = a["nombre"]
    if a.get("id") and not fuente:
        ob["rivet_actor_id"] = str(a["id"])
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
        # (una malla de una sola pieza mide lo que todo el cuerpo: su hueso raíz no puede tapar a los demás)
        if c["hueso"] in largo and not c.get("gk"):
            largo[c["hueso"]] = max(0.2, max(c["t"]) * 0.5)
    giros = {} if fuente else _ejes_de(a, inv)
    for h in a["huesos"]:
        eb = arm.edit_bones.new(h["n"])
        eb.head = (0, 0, 0)
        if h.get("id"):
            eb["rivet_id"] = str(h["id"])
        g = giros.get(h["n"])
        eb.tail = (0, g[1] if g else largo[h["n"]], 0)
        eb.matrix = inv @ de_roblox(h["B"]) @ (g[0] if g else Matrix.Identity(4))
    # (vacío también cuenta: dice que este Armature ya es de los que llevan O)
    ob["rivet_ejes"] = json.dumps({n: [x for fila in g[0].to_3x3() for x in fila] for n, g in giros.items()})
    for h in a["huesos"]:
        if h.get("papa"):
            eb = arm.edit_bones[h["n"]]
            eb.parent = arm.edit_bones[h["papa"]]
            eb.use_connect = False
            # conectado como en rivet (su unión en la punta de su papá); suelto = con la raya punteada de Blender
            if h.get("con") and (eb.head - eb.parent.tail).length < 1e-3:
                eb.use_connect = True
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    # qué es cada hueso según rivet (pierna, cola…): lo ves y lo cambias en la pestaña «rivet hueso»
    for h in a["huesos"]:
        if h.get("tipo") and h["n"] in arm.bones:
            arm.bones[h["n"]]["rivet_tipo"] = str(h["tipo"])
            arm.bones[h["n"]]["rivet_tipo_rivet"] = str(h["tipo"])
    if fuente:
        ob.hide_select = True
        return ob
    poner_piezas(ob, a, col)
    # que el cuerpo no se pueda elegir por error: en la vista solo se agarran los controles
    for o in col.objects:
        if o.get("rivet_pieza") and o.parent == ob:
            o.hide_select = True
    try:
        poner_formas(ob)
    except Exception as e:  # noqa: BLE001 — si algo falla, se queda con los palitos de siempre
        print("rivet: formas", e)
    try:
        poner_vis(ob, a)
    except Exception as e:  # noqa: BLE001
        print("rivet: forma, color y grupo", e)
    return ob  # el IK lo pone recibir (también a los rigs que ya estaban)


# ---------------------------------------------------------------- controles bonitos
_ARISTAS = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
# las caras de esa caja: como el rig R6 IK de Blender, los controles son cajas llenas (no solo alambre)
_CARAS = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
# el ancho de línea de los controles del rig R6 IK
_LINEA = 1.0


def _placa_ik(cx, cy, cz, hx, hy, hz):
    """La placa del pie como el IKTarget del rig R6 IK (caja con un piquito al frente, -Y = frente de la parte).
    Regresa (vértices, caras)."""
    px, py = hx * 0.151, hy * 0.149  # el piquito: ancho y cuánto sale
    v = []
    for z in (-hz, hz):
        v += [(cx - hx, cy + hy, cz + z), (cx + hx, cy + hy, cz + z), (cx + hx, cy - hy, cz + z),
              (cx + px, cy - hy, cz + z), (cx, cy - hy - py, cz + z), (cx - px, cy - hy, cz + z), (cx - hx, cy - hy, cz + z)]
    abajo = tuple(range(6, -1, -1))
    arriba = tuple(range(7, 14))
    lados = [(i, (i + 1) % 7, (i + 1) % 7 + 7, i + 7) for i in range(7)]
    return v, [abajo, arriba] + lados


def _lado(nombre, x=None):
    """El color del control según su lado (por su nombre, como en rivet)."""
    n = nombre.lower()
    if "left" in n or n.endswith(".l") or n.endswith("_l") or n.endswith(" l") or "izq" in n:
        return "THEME04"  # azul
    if "right" in n or n.endswith(".r") or n.endswith("_r") or n.endswith(" r") or "derech" in n or n.endswith(" der"):
        return "THEME01"  # rojo
    return "THEME13"  # el centro (torso, cabeza), como el rig R6 IK


# R15: los mismos controles que rivet en Studio (Vista, R15C): placas planas respecto a su parte.
# y = dónde va la placa (1 = arriba de la parte, -1 = abajo, en mitades de su alto), mas = cuánto más arriba,
# grueso = alto de la placa; aro = la cabeza lleva un aro (radio 1.17 veces su mitad más ancha)
R15C = {
    "LowerTorso": {"y": 1, "grueso": 0.06}, "UpperTorso": {"y": 0.72, "grueso": 0.2},
    "Head": {"aro": True, "y": -0.8},
    "LeftUpperArm": {"y": 0.37, "grueso": 0.2}, "RightUpperArm": {"y": 0.37, "grueso": 0.2},
    "LeftLowerArm": {"y": 0.1, "grueso": 0.2}, "RightLowerArm": {"y": 0.1, "grueso": 0.2},
    "LeftHand": {"y": 0.75, "grueso": 0.06}, "RightHand": {"y": 0.75, "grueso": 0.06},
    "LeftUpperLeg": {"y": 0.4, "grueso": 0.2}, "RightUpperLeg": {"y": 0.4, "grueso": 0.2},
    "LeftLowerLeg": {"y": 0, "grueso": 0.2}, "RightLowerLeg": {"y": 0, "grueso": 0.2},
    "LeftFoot": {"y": 0.3, "grueso": 0.12}, "RightFoot": {"y": 0.3, "grueso": 0.12},
}


def _forma_r15(d, ext):
    """Vértices y aristas (en el espacio de la parte: X ancho, Y fondo, Z alto) del control R15 de una parte."""
    if d.get("aro"):
        r = max(ext[0], ext[1]) * 1.17
        z = ext[2] * d["y"]
        verts = [(r * math.cos(k / 32 * math.tau), r * math.sin(k / 32 * math.tau), z) for k in range(32)]
        return verts, [(k, (k + 1) % 32) for k in range(32)]
    z = ext[2] * d["y"] + d.get("mas", 0)
    return _caja_verts((0, 0, z), (ext[0] + 0.025, ext[1] + 0.025, d["grueso"] / 2)), list(_CARAS)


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
    # (una malla que se dobla no es la parte de ningún hueso: su raíz salía como un bloque que tapaba a todo el personaje)
    mejor = {}
    suyo = ob.get("rivet_hueso_malla")
    for c in cajas:
        if c.get("piel") or c["hueso"] == suyo:
            continue
        v = c["t"][0] * c["t"][1] * c["t"][2]
        if c["hueso"] not in mejor or v > mejor[c["hueso"]][0]:
            mejor[c["hueso"]] = (v, c)
    hechas = 0
    cubos = 0
    r15 = es_r15(ob)
    for pb in ob.pose.bones:
        if pb.name == MAESTRO or es_control(pb.name):
            continue
        try:
            pb.color.palette = _lado(pb.name, pb.bone.head_local.x)
        except AttributeError:
            pass
        if pb.name not in mejor:
            if pb.name == suyo and pb.custom_shape is not None and pb.custom_shape.name.startswith("rivet forma · "):
                pb.custom_shape = None
            continue
        c = mejor[pb.name][1]
        if c.get("n") and c["n"] != pb.name and not r15:
            # el hueso es una parte invisible y lo que se ve son piezas pegadas a él: como en rivet, un cubito
            # chico en su articulación (antes salía una barra del tamaño de la pieza)
            nombre = "rivet forma · %s · %s" % (ob.name, pb.name)
            me = bpy.data.meshes.get(nombre) or bpy.data.meshes.new(nombre)
            me.clear_geometry()
            t = 0.13
            me.from_pydata([(x * t, y * t, z * t) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [],
                           [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
            me.update()
            fo = bpy.data.objects.get(nombre) or bpy.data.objects.new(nombre, me)
            fo.data = me
            pb.custom_shape = fo
            pb.use_custom_shape_bone_size = False
            try:
                pb.custom_shape_wire_width = _LINEA
            except AttributeError:
                pass
            hechas += 1
            cubos += 1
            continue
        P = de_roblox(c["cf"])  # la parte en el mundo de descanso; sus ejes: X ancho, Y fondo, Z alto
        ext = [c["t"][0] / 2, c["t"][2] / 2, c["t"][1] / 2]
        # dónde está la articulación, vista desde la parte
        J = P.inverted() @ (r0 @ pb.bone.head_local)
        es_cabeza = "head" in pb.name.lower() or "cabeza" in pb.name.lower()
        d15 = R15C.get(pb.name) if r15 else None
        # el eje largo (si empatan, el alto); la cabeza siempre de pie (su aro va acostado, como en rivet)
        L = 2 if es_cabeza else max(range(3), key=lambda i: ext[i] + (0.01 if i == 2 else 0))
        otros = [i for i in range(3) if i != L]
        verts, aristas, caras = [], [], None
        if d15:
            verts, aristas = _forma_r15(d15, ext)
            if not d15.get("aro"):
                aristas, caras = [], aristas
        elif es_cabeza:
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
            a0, a1 = ext[otros[0]] + 0.05, ext[otros[1]] + 0.05  # pegada a la parte (como el rig R6 IK)
            for (sl, s0, s1) in [(-1, -1, -1), (-1, 1, -1), (-1, 1, 1), (-1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]:
                v = [0.0, 0.0, 0.0]
                v[L] = centro + sl * h
                v[otros[0]] = s0 * a0
                v[otros[1]] = s1 * a1
                verts.append(v)
            caras = list(_CARAS)
        # de la parte (en el mundo de descanso) al espacio del hueso en descanso
        m = (r0 @ pb.bone.matrix_local).inverted() @ P
        nombre = "rivet forma · %s · %s" % (ob.name, pb.name)
        me = bpy.data.meshes.get(nombre) or bpy.data.meshes.new(nombre)
        me.clear_geometry()
        me.from_pydata([tuple(m @ Vector(e)) for e in verts], aristas, caras or [])
        me.update()
        fo = bpy.data.objects.get(nombre) or bpy.data.objects.new(nombre, me)
        fo.data = me
        pb.custom_shape = fo
        pb.use_custom_shape_bone_size = False
        try:
            pb.custom_shape_wire_width = _LINEA
        except AttributeError:
            pass
        hechas += 1
    ob.data.show_names = False
    # los cubitos van dentro de las piezas: como en rivet, se ven siempre (si no, el cuerpo los tapaba todos)
    if cubos:
        ob.show_in_front = True
    # (lo que rivet le puso a cada control se vuelve a poner encima: poner_vis)
    for b in ob.data.bones:
        if "rivet_vis" in b:
            del b["rivet_vis"]
    ob["rivet_formas"] = 10  # sube este número si cambian las formas: los rigs viejos se ponen al día
    return hechas


def _color_hueso(pb, col):
    """Color del control: el que le pusiste en rivet o, si no, el de su lado (como siempre)."""
    try:
        if isinstance(col, list) and len(col) == 3:
            pb.color.palette = "CUSTOM"
            pb.color.custom.normal = col
            pb.color.custom.select = [min(1.0, x * 1.3 + 0.1) for x in col]
            pb.color.custom.active = [min(1.0, x * 1.5 + 0.2) for x in col]
        else:
            pb.color.palette = _lado(pb.name, pb.bone.head_local.x)
    except AttributeError:
        pass


def poner_vis(ob, a):
    """Cómo se ve cada control según el taller de rivet: su forma (Custom Shape, con lo que le ajustaste), su
    color y su grupo (Bone Collections). Solo rehace lo que cambió, para no pisar lo que hagas aquí sin razón."""
    arm = ob.data
    try:
        r0 = de_roblox(json.loads(ob["rivet_raiz0"])) if ob.get("rivet_raiz0") else ob.matrix_world.copy()
    except (ValueError, KeyError):
        r0 = ob.matrix_world.copy()
    volver = False
    for h in a.get("huesos", []):
        pb = ob.pose.bones.get(h["n"])
        if pb is None:
            continue
        vis = h.get("vis") or {}
        clave = json.dumps(vis, sort_keys=True)
        if pb.bone.get("rivet_vis", "") == clave:
            continue
        antes = pb.bone.get("rivet_vis", "")
        pb.bone["rivet_vis"] = clave
        if vis.get("f"):
            nm = "rivet forma · %s · %s" % (ob.name, pb.name)
            m = (r0 @ pb.bone.matrix_local).inverted()
            if vis.get("v"):
                vs = [tuple(m @ (K @ Vector(v))) for v in vis["v"]]
                aristas = [tuple(x) for x in vis.get("a", [])]
            else:
                # el cubito de rivet: uno chiquito en la articulación
                c = Vector((0, 0, 0))
                vs = _caja_verts((c.x, c.y, c.z), (0.12, 0.12, 0.12))
                aristas = list(_ARISTAS)
            me = bpy.data.meshes.get(nm) or bpy.data.meshes.new(nm)
            me.clear_geometry()
            me.from_pydata(vs, aristas, [])
            me.update()
            fo = bpy.data.objects.get(nm) or bpy.data.objects.new(nm, me)
            fo.data = me
            pb.custom_shape = fo
            pb.use_custom_shape_bone_size = False
            try:
                pb.custom_shape_wire_width = 2.0
            except AttributeError:
                pass
        elif antes and json.loads(antes).get("f"):
            volver = True  # regresó a la forma de siempre
            pb.custom_shape = None
        _color_hueso(pb, vis.get("c"))
        # su grupo: una Bone Collection de rivet (las tuyas no se tocan)
        try:
            for bc in list(pb.bone.collections):
                if bc.get("rivet_grupo") and bc.name != vis.get("g"):
                    bc.unassign(pb.bone)
            if vis.get("g"):
                bc = arm.collections_all.get(vis["g"]) or arm.collections.new(vis["g"])
                bc["rivet_grupo"] = 1
                bc.assign(pb.bone)
        except AttributeError:
            pass
    if volver:
        poner_formas(ob)
        return poner_vis(ob, a)
    # grupos escondidos o no; los de rivet que ya no existen se quitan
    try:
        nombres = {}
        for g in a.get("grupos") or []:
            if isinstance(g, dict) and g.get("n"):
                nombres[g["n"]] = bool(g.get("oculto"))
        for bc in list(arm.collections_all):
            if not bc.get("rivet_grupo"):
                continue
            if bc.name in nombres:
                bc.is_visible = not nombres[bc.name]
            elif len(bc.bones) == 0:
                arm.collections.remove(bc)
    except AttributeError:
        pass


def c1_guardados(ob):
    try:
        return json.loads(ob.get("rivet_c1") or "{}")
    except ValueError:
        return {}


_EULER = ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX")


def claves_huesos(ob, a):
    """Las claves de rivet vienen como C1clave^-1 * C1descanso (el descanso que rivet usó al mandar).
    Si este Armature se armó con otro descanso, se pasan al suyo: así una toma nueva cae bien en un rig viejo.
    Desde la 1.21 cada hueso puede ir girado a lo largo de su pieza (O): la clave se pasa a sus ejes."""
    tabla = {}
    n = 0
    c1s = c1_guardados(ob)
    E = ejes(ob)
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
        # rivet 0.612+: la pista va número por número desde su descanso -> sus canales, en Euler, tal cual
        ch = h.get("ch")
        if ch and len(ch) == len(h["k"]) and ajuste is None and es_permutacion(E.get(h["n"])):
            for (f, c, ip, ea), x in zip(h["k"], ch):
                orden, loc, eul = canales_a_blender(E, h["n"], x)
                if pb.rotation_mode != orden:
                    pb.rotation_mode = orden
                pb.location = loc
                pb.rotation_euler = eul
                pb.keyframe_insert("location", frame=f, group=h["n"])
                pb.keyframe_insert("rotation_euler", frame=f, group=h["n"])
                for r in ("location", "rotation_euler"):
                    tabla[('pose.bones["%s"].%s' % (h["n"], r), f)] = (ip, ea)
                n += 1
            continue
        # el modo de giro que le pusiste en Blender (Euler) se queda: las claves de rivet llegan en ese modo
        eu = pb.rotation_mode if pb.rotation_mode in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX") else None
        if not eu:
            pb.rotation_mode = "QUATERNION"
        rot = "rotation_euler" if eu else "rotation_quaternion"
        q0 = None
        e0 = None
        for (f, c, ip, ea) in h["k"]:
            if ajuste is not None:
                c = lista_cf(cf(c) @ ajuste)
            m = a_blender(E, h["n"], de_roblox(c))
            q = m.to_quaternion()
            if q0 is not None and q0.dot(q) < 0:
                q.negate()
            q0 = q
            pb.location = m.translation
            if eu:
                e0 = q.to_euler(eu, e0) if e0 is not None else q.to_euler(eu)
                pb.rotation_euler = e0
            else:
                pb.rotation_quaternion = q
            pb.keyframe_insert("location", frame=f, group=h["n"])
            pb.keyframe_insert(rot, frame=f, group=h["n"])
            for r in ("location", rot):
                tabla[('pose.bones["%s"].%s' % (h["n"], r), f)] = (ip, ea)
            n += 1
    ob["rivet_c1"] = json.dumps(c1s)
    # los frames que rivet horneó (no son claves tuyas): al regresar a rivet no se mandan como claves
    # (antes, mover algo que se desplaza y gira llenaba la toma de claves en cada frame)
    ob["rivet_hz"] = json.dumps({h["n"]: sorted(h.get("hz") or []) for h in a["huesos"] if h.get("hz")})
    poner_curvas(ob, tabla)
    return n


def claves_objeto(o, ks, camara=False, ch=None):
    tabla = {}
    if ch and not camara and len(ch) == len(ks):
        # rivet 0.612+: el CFrame del mundo número por número (lugar y giro Euler), como lo mezcla rivet
        for (f, c, ip, ea), x in zip(ks, ch):
            orden, loc, eul = canales_a_blender({}, None, x)
            if o.rotation_mode != orden:
                o.rotation_mode = orden
            o.location = loc
            o.rotation_euler = eul
            o.keyframe_insert("location", frame=f, group="Objeto")
            o.keyframe_insert("rotation_euler", frame=f, group="Objeto")
            tabla[("location", f)] = (ip, ea)
            tabla[("rotation_euler", f)] = (ip, ea)
        poner_curvas(o, tabla)
        return len(ks)
    o.rotation_mode = "QUATERNION"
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


# ---------------------------------------------------------------- huesos a lo largo de su pieza
# En rivet cada hueso es el marco de su articulación (el C1 de descanso), que casi siempre está derecho en el mundo:
# en Blender el hueso salía de lado (su Y es el Z de ese marco). Desde la 1.21, al armar un Armature cada hueso se
# gira un cuarto (o media) vuelta, lo que haga falta para que vaya a lo largo de su pieza: O (giro de 90°/180°,
# en el espacio del hueso; v_viejo = O @ v_nuevo). Todo lo que va y viene de rivet pasa por O, así rivet ve lo
# mismo que antes. Los Armatures armados antes no tienen O (se quedan como estaban).
def _giro_eje(d):
    """El cuarto (o media) vuelta que lleva el eje Y del hueso al eje (±X, ±Y, ±Z) más parecido a d (espacio del
    hueso). None si ya va por +Y."""
    i = max(range(3), key=lambda k: abs(d[k]))
    s = 1 if d[i] > 0 else -1
    if i == 1:
        return None if s > 0 else Matrix.Rotation(math.pi, 4, "X")
    if i == 0:
        return Matrix.Rotation(-math.pi / 2 * s, 4, "Z")
    return Matrix.Rotation(math.pi / 2 * s, 4, "X")


def _ejes_de(a, inv):
    """Para cada hueso: (O, largo). Va hacia su hijo, si tiene uno solo lejos de su cabeza; si no, a lo largo del
    lado largo de su pieza, hacia donde queda la pieza. Sin pieza ni hijo (o una pieza cuadrada con la articulación
    en medio) se queda como en rivet."""
    M = {h["n"]: inv @ de_roblox(h["B"]) for h in a["huesos"]}
    hijos = {}
    for h in a["huesos"]:
        if h.get("papa") in M:
            hijos.setdefault(h["papa"], []).append(h["n"])
    cajas = {}
    for c in a.get("cajas", []):
        if c.get("gk"):
            continue  # una malla que se dobla mide lo que todo el cuerpo: no dice el largo de ningún hueso
        v = c["t"][0] * c["t"][1] * c["t"][2]
        if c["hueso"] in M and (c["hueso"] not in cajas or v > cajas[c["hueso"]][0]):
            cajas[c["hueso"]] = (v, c)
    # la punta que dibuja el taller de rivet (si la manda): el hueso va justo así, igual que allá
    colas = {h["n"]: inv @ (K @ Vector(h["cola"])) for h in a["huesos"]
             if isinstance(h.get("cola"), list) and len(h["cola"]) == 3}
    out = {}
    for n, Mh in M.items():
        cab = Mh.translation
        R = Mh.to_3x3().normalized()
        if n in colas and (colas[n] - cab).length > 1e-3:
            d = colas[n] - cab
            O = _giro_eje(R.transposed() @ d)
            out[n] = (O if O is not None else Matrix.Identity(4), d.length)
            continue
        lejos = [M[k].translation - cab for k in hijos.get(n, []) if (M[k].translation - cab).length > 0.05]
        esq = []
        d = None
        if n in cajas:
            c = cajas[n][1]
            P = inv @ de_roblox(c["cf"])
            Rp = P.to_3x3().normalized()
            t = [abs(x) for x in c["t"]]  # tamaño en los ejes de la parte (Roblox): X, Y, Z
            ejesP = [Rp @ (K @ Vector(e)) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
            esq = [P.translation + sum((ejesP[k] * (sg[k] * t[k] / 2) for k in range(3)), Vector())
                   for sg in [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]]
        if len(lejos) == 1:
            d = lejos[0]
        elif esq:
            orden = sorted(range(3), key=lambda k: t[k])
            ax = ejesP[orden[2]]
            ctr = P.translation - cab
            if ctr.dot(ax) < 0:
                ax = -ax
            if t[orden[2]] > 1.2 * t[orden[1]] or abs(ctr.dot(ax)) > 0.15:
                d = ax
            elif ctr.length > 0.15:
                d = ctr
        elif lejos:
            d = sum(lejos, Vector()) / len(lejos)
        if d is None or d.length < 1e-4:
            continue
        O = _giro_eje(R.transposed() @ d)
        if O is None:
            continue
        nuevo = (R @ O.to_3x3() @ Vector((0, 1, 0))).normalized()
        L = d.dot(nuevo) if len(lejos) == 1 else 0.0
        if L <= 0.05 and esq:
            L = max((e - cab).dot(nuevo) for e in esq)
        out[n] = (O, max(0.2, L))
    return out


# ---------------------------------------------------------------- IK de piernas y control maestro
MAESTRO = "rivet maestro"
PIERNAS = ("Left Leg", "Right Leg")  # R6


def es_control(nombre):
    """Huesos que pone el addon (controles y ayudantes): no son de rivet, no se mandan como huesos."""
    return nombre.startswith("rivet ")


def _esconder(ob, n, si):
    """Esconde o muestra un hueso. En Blender 5 el modo pose usa PoseBone.hide (Bone.hide ya no lo esconde ahí):
    se ponen los dos para que funcione en cualquier versión y modo."""
    si = bool(si)
    b = ob.data.bones.get(n)
    if b is not None:
        b.hide = si
    pb = ob.pose.bones.get(n)
    if pb is not None and hasattr(pb, "hide"):
        pb.hide = si


def _pie(n):
    return "rivet pie · " + n


def _punta(n):
    return "rivet punta · " + n


def _muslo(n):
    return "rivet muslo · " + n


def _espinilla(n):
    return "rivet espinilla · " + n


def _bloque(n):
    return "rivet bloque · " + n


def _rodilla(n):
    return "rivet rodilla · " + n


IK_VERSION = 5


def tiene_ik(ob):
    return ob.type == "ARMATURE" and MAESTRO in ob.data.bones and ob.get("rivet_ik") == IK_VERSION


def ik_prendido(ob):
    return tiene_ik(ob) and ob.get("rivet_ik_on", 1) == 1


# R15: cada pierna son tres huesos (muslo, pantorrilla y pie); el pie lo lleva su placa
R15_LADOS = {"LeftFoot": ("LeftUpperLeg", "LeftLowerLeg"), "RightFoot": ("RightUpperLeg", "RightLowerLeg")}


def es_r15(ob):
    b = ob.data.bones
    return "LowerTorso" in b and "UpperTorso" in b and all(p in b and all(x in b for x in xs) for p, xs in R15_LADOS.items())


def patas_de(ob):
    """Las patas con IK de dos huesos: {pie: (cadera, rodilla)}. En un R15 son sus dos piernas; en un rig propio
    (un monstruo de 4 patas…) las que rivet dice que tienen placa (ob["rivet_patas"]). Vacío si no hay."""
    try:
        t = json.loads(ob.get("rivet_patas") or "[]")
    except ValueError:
        t = []
    b = ob.data.bones
    pt = {}
    for x in t:
        if all(x.get(k) in b for k in ("pie", "rodilla", "cadera")):
            pt[x["pie"]] = (x["cadera"], x["rodilla"])
    if pt:
        return pt
    return dict(R15_LADOS) if es_r15(ob) else {}


def pata_atras(ob, pie):
    """¿Esta pata dobla la rodilla hacia atrás (como la de un perro o un pájaro)?"""
    try:
        return any(x.get("pie") == pie and x.get("atras") for x in json.loads(ob.get("rivet_patas") or "[]"))
    except ValueError:
        return False


def piernas_de(ob):
    """Los huesos de rivet que mueve el IK de las piernas (los que se hornean al apagarlo o al regresar a rivet)."""
    if ob.get("rivet_ik_r15"):
        return [x for p, xs in patas_de(ob).items() for x in xs + (p,)]
    return list(PIERNAS)


def placas_de(ob):
    """Los huesos de rivet que tienen placa (el pie en R15 y rigs propios, la pierna en R6)."""
    return list(patas_de(ob)) if ob.get("rivet_ik_r15") else list(PIERNAS)


def _influencia(ob, v):
    for pb in ob.pose.bones:
        for k in pb.constraints:
            if k.name in ("rivet sigue", "rivet gira"):
                k.influence = v


def _frames_con_clave(ob):
    fr = set()
    for fc in curvas_de(ob):
        h = _hueso_de(fc.data_path)
        if h and es_control(h):
            continue
        for kp in fc.keyframe_points:
            fr.add(int(round(kp.co.x)))
    return sorted(fr) or [bpy.context.scene.frame_current]


def cambiar_ik(ob, si):
    """Prende o apaga el IK de las piernas sin que cambie la pose: al prender, las placas se van a donde están los
    pies; al apagar, lo que hacía el IK se queda como claves de las piernas."""
    if not tiene_ik(ob) or ik_prendido(ob) == si:
        return False
    sc = bpy.context.scene
    f0 = sc.frame_current
    frames = _frames_con_clave(ob)
    if si:
        ob["rivet_ik_on"] = 1
        # la placa en cada frame entre la primera y la última clave (el IK entre placas no dobla igual)
        todos = sorted(set(frames) | set(range(int(min(frames)), int(max(frames)) + 1))) if frames else frames
        pies_a_claves(ob, todos, {}, None)
    else:
        vis = {}
        apagados = _sin_comps(ob)
        for f in frames:
            sc.frame_set(f)
            for n in piernas_de(ob):
                vis[(n, f)] = matriz_hueso(ob, ob.pose.bones[n]).copy()
        _con_comps(apagados)
        _influencia(ob, 0.0)
        ob["rivet_ik_on"] = 0
        for n in piernas_de(ob):
            pb = ob.pose.bones[n]
            pb.rotation_mode = "QUATERNION"
            for f in frames:
                m = vis[(n, f)]
                pb.location = m.translation
                pb.rotation_quaternion = m.to_quaternion()
                pb.keyframe_insert("location", frame=f, group=n)
                pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
    if ob.get("rivet_ik_r15"):
        # R15: con IK las placas mueven la pierna; sin IK, la pierna y el pie a mano (las placas se esconden)
        for pie in patas_de(ob):
            _esconder(ob, _pie(pie), not si)
            if _rodilla(pie) in ob.data.bones:
                _esconder(ob, _rodilla(pie), not si)
        _candado_piernas(ob, si)
    sc.frame_set(f0)
    return True


def _forma_ctrl(ob, nombre, verts, aristas, caras=None):
    nm = "rivet forma · %s · %s" % (ob.name, nombre)
    me = bpy.data.meshes.get(nm) or bpy.data.meshes.new(nm)
    me.clear_geometry()
    me.from_pydata(verts, [] if caras else aristas, caras or [])
    me.update()
    fo = bpy.data.objects.get(nm) or bpy.data.objects.new(nm, me)
    fo.data = me
    pb = ob.pose.bones[nombre]
    pb.custom_shape = fo
    pb.use_custom_shape_bone_size = False
    try:
        pb.custom_shape_wire_width = _LINEA
        pb.color.palette = _lado(nombre, pb.bone.head_local.x)
    except AttributeError:
        pass


def poner_ik(ob):
    """Como el rig R6 IK hecho a mano: por dentro de cada pierna hay una pierna escondida de dos pedazos (muslo y
    espinilla, con rodilla) que sigue a la placa del pie; el bloque de la pierna de Roblox se pega a la espinilla.
    Así, al bajar el torso los pies se quedan en el piso y la pierna se inclina desde el pie (su parte de arriba
    se adelanta, como una rodilla). Un círculo maestro bajo los pies mueve todo. Solo R6 por ahora."""
    if tiene_ik(ob):
        return False
    if es_r15(ob) or ob.get("rivet_patas"):
        return poner_ik_r15(ob)
    if not all(n in ob.data.bones for n in PIERNAS):
        return False
    try:
        cajas = json.loads(ob.get("rivet_cajas") or "[]")
        r0 = de_roblox(json.loads(ob["rivet_raiz0"])) if ob.get("rivet_raiz0") else ob.matrix_world.copy()
    except (ValueError, KeyError):
        return False
    inv0 = r0.inverted()
    arriba, fondo, tam_pierna = {}, {}, {}
    for n in PIERNAS:
        mejor = None
        for c in cajas:
            if c["hueso"] == n and (mejor is None or c["t"][1] > mejor["t"][1]):
                mejor = c
        if mejor is None:
            return False
        P = de_roblox(mejor["cf"])
        tam_pierna[n] = mejor["t"]
        arriba[n] = inv0 @ (P @ Vector((0, 0, mejor["t"][1] / 2)))
        # la punta del pie como en rivet (Pose.punta: 0.1 arriba del centro de la suela): así Studio y Blender
        # resuelven la pierna con los mismos números
        fondo[n] = inv0 @ (P @ Vector((0, 0, -mejor["t"][1] / 2 + 0.1)))
    piso = (fondo[PIERNAS[0]] + fondo[PIERNAS[1]]) / 2
    frente = Vector((0, -1, 0))  # el frente de Roblox, en el espacio del Armature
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
    # lo del addon 1.5.0 (la pierna apuntando a la placa) se quita
    for n in PIERNAS:
        for k in list(ob.pose.bones[n].constraints):
            if k.name.startswith("rivet"):
                ob.pose.bones[n].constraints.remove(k)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ob.data.edit_bones
    for b in list(eb):
        if b.name.startswith("rivet punta") or b.name.startswith("rivet muslo") or b.name.startswith("rivet espinilla") \
                or b.name.startswith("rivet bloque") or b.name.startswith("rivet rodilla"):
            eb.remove(b)
    m = eb.get(MAESTRO)
    if m is None:
        m = eb.new(MAESTRO)
        m.head = piso
        m.tail = piso + Vector((0, 0, 1))
    m.use_deform = False
    for b in list(eb):
        if b.parent is None and b.name != MAESTRO:
            b.parent = m
            b.use_connect = False
    for n in PIERNAS:
        t = eb.get(_pie(n)) or eb.new(_pie(n))
        t.head = fondo[n]
        t.tail = fondo[n] + Vector((0, 0, 0.5))
        t.roll = 0
        t.parent = m
        t.use_deform = False
        largo = (arriba[n] - fondo[n]).length
        rod = arriba[n] + (fondo[n] - arriba[n]) * 0.371 + frente * 0.002  # muslo 37.1%, como el IK de rivet
        mu = eb.new(_muslo(n))
        mu.head, mu.tail = arriba[n], rod
        mu.parent = eb[n].parent
        es = eb.new(_espinilla(n))
        es.head, es.tail = rod, fondo[n]
        es.parent = mu
        es.use_connect = True
        bl = eb.new(_bloque(n))
        bl.head, bl.tail, bl.roll = eb[n].head.copy(), eb[n].tail.copy(), eb[n].roll
        bl.parent = es
        po = eb.new(_rodilla(n))
        po.head = fondo[n] + frente * 1.5  # el polo: 1.5 enfrente del pie, como en rivet y en el rig R6 IK a mano
        po.tail = po.head + frente * 0.3
        po.parent = t
        for b in (mu, es, bl, po):
            b.use_deform = False
    bpy.ops.object.mode_set(mode="POSE")
    sc = bpy.context.scene
    for n in PIERNAS:
        pe = ob.pose.bones[_espinilla(n)]
        k = pe.constraints.new("IK")
        k.name = "rivet IK"
        k.target = ob
        k.subtarget = _pie(n)
        k.pole_target = ob
        k.pole_subtarget = _rodilla(n)
        k.chain_count = 2
        k.use_stretch = False
        for x in (_muslo(n), _espinilla(n)):
            ob.pose.bones[x].ik_stretch = 0
        # el ángulo del polo que deja la pierna escondida igual que en descanso
        def error(ang):
            k.pole_angle = ang
            bpy.context.view_layer.update()
            return sum(abs(a - b) for ra, rb in zip(pe.matrix.to_3x3(), pe.bone.matrix_local.to_3x3()) for a, b in zip(ra, rb))
        mejor = min((error(a), a) for a in [i * math.pi / 18 - math.pi for i in range(36)])
        paso = math.pi / 36
        while paso > 1e-4:
            mejor = min(mejor, (error(mejor[1] - paso), mejor[1] - paso), (error(mejor[1] + paso), mejor[1] + paso))
            paso /= 2
        k.pole_angle = mejor[1]
        ct = ob.pose.bones[n].constraints.new("COPY_TRANSFORMS")
        ct.name = "rivet sigue"
        ct.target = ob
        ct.subtarget = _bloque(n)
        for x in (_muslo(n), _espinilla(n), _bloque(n), _rodilla(n), n):
            _esconder(ob, x, True)
        ob.pose.bones[_pie(n)].rotation_mode = "QUATERNION"
        # la placa como en rivet (Studio): pegada a la suela, 0.05 más ancha por lado, 0.18 de alto
        tx, tz = tam_pierna[n][0] / 2 + 0.05, tam_pierna[n][2] / 2 + 0.05
        _forma_ctrl(ob, _pie(n), [(x, y, z) for y in (-0.12, 0.06) for (x, z) in ((-tx, -tz), (tx, -tz), (tx, tz), (-tx, tz))],
                    [], list(_CARAS))
    ob.pose.bones[MAESTRO].rotation_mode = "QUATERNION"
    # el aro de "todo el personaje" como en rivet (Studio): en el piso, radio max(3.4, 0.8 x lo ancho)
    xs, ys = [], []
    for c in cajas:
        P = inv0 @ de_roblox(c["cf"])
        for sx in (-1, 1):
            for sz in (-1, 1):
                v = P @ Vector((sx * c["t"][0] / 2, sz * c["t"][2] / 2, 0))
                xs.append(v.x)
                ys.append(v.y)
    r = max(3.4, max(max(xs) - min(xs), max(ys) - min(ys)) * 0.8) if xs else 3.4
    _forma_ctrl(ob, MAESTRO, [(rr * math.cos(k / 32 * math.tau), -0.1, rr * math.sin(k / 32 * math.tau))
                              for rr in (r, r - 0.4) for k in range(32)],
                [(k, (k + 1) % 32) for k in range(32)] + [(32 + k, 32 + (k + 1) % 32) for k in range(32)])
    try:
        pm = ob.pose.bones[MAESTRO]
        pm.color.palette = "CUSTOM"
        pm.color.custom.normal = (0.92, 0.92, 0.92)
        pm.color.custom.select = (1, 1, 1)
        pm.color.custom.active = (1, 1, 1)
    except AttributeError:
        pass
    ob["rivet_ik"] = IK_VERSION
    ob["rivet_ik_fondo"] = json.dumps({n: list(fondo[n]) for n in PIERNAS})
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.hide_set(oculto)
    if modo != "OBJECT":
        bpy.ops.object.mode_set(mode=modo)
    elif activo is not None and activo != ob:
        ob.select_set(False)
        bpy.context.view_layer.objects.active = activo
        activo.select_set(True)
    return True


def _bolita(r, n=16):
    """Tres círculos (una bolita de alambre), como la bolita de la rodilla en rivet."""
    v, e = [], []
    for eje in range(3):
        b = len(v)
        for i in range(n):
            a = 2 * math.pi * i / n
            c, s_ = math.cos(a) * r, math.sin(a) * r
            v.append((c, s_, 0) if eje == 0 else ((c, 0, s_) if eje == 1 else (0, c, s_)))
            e.append((b + i, b + (i + 1) % n))
    return v, e


def _flecha(largo=1.4, r=0.13, n=12):
    """La rodilla como en rivet: una flecha que sale de la rodilla y apunta hacia donde se dobla.
    El hueso de la rodilla (el polo) está enfrente de ella, con su Y hacia adelante: la flecha va de la
    rodilla (atrás, -Y) a la punta (en el hueso)."""
    v, e = [], []
    # el palo, punteado (como la línea del polo)
    pasos = 6
    for i in range(pasos):
        y0 = -largo + (largo - 0.32) * i / pasos
        y1 = y0 + (largo - 0.32) / pasos * 0.6
        b = len(v)
        v += [(0, y0, 0), (0, y1, 0)]
        e.append((b, b + 1))
    # la punta: un cono de alambre
    b = len(v)
    v.append((0, 0, 0))
    for i in range(n):
        a = 2 * math.pi * i / n
        v.append((math.cos(a) * r, -0.32, math.sin(a) * r))
    for i in range(n):
        e.append((b + 1 + i, b + 1 + (i + 1) % n))
        if i % 3 == 0:
            e.append((b, b + 1 + i))
    return v, e


def rodillas_flecha(ob):
    """Rigs R15 hechos antes: su rodilla era una bolita; ahora es la flecha (sin rehacer el rig)."""
    if not (ob and ob.type == "ARMATURE" and ob.get("rivet_ik_r15")):
        return
    for pie in patas_de(ob):
        pb = ob.pose.bones.get(_rodilla(pie))
        if pb is None:
            continue
        cs = pb.custom_shape
        if cs is not None and cs.data is not None and cs.data.get("rivet_flecha"):
            continue
        _forma_ctrl(ob, pb.name, *_flecha())
        if pb.custom_shape is not None:
            pb.custom_shape.data["rivet_flecha"] = 1


def _phi_r15(ob, mu_n, es_n, pie):
    """El ángulo de la rodilla respecto a su polo, medido en descanso (igual que rivet en Studio)."""
    S0 = ob.data.bones[mu_n].head_local
    K0 = ob.data.bones[es_n].head_local
    W0 = ob.data.bones[pie].head_local
    fr = Vector(json.loads(ob.get("rivet_frentes") or "{}").get(pie, (0, -1, 0)))
    e0 = (W0 - S0)
    if e0.length < 1e-4:
        return 0.0
    e0 = e0.normalized()

    def perp(v):
        return v - e0 * v.dot(e0)
    p0 = perp(K0 - S0)
    pr = perp(W0 + fr * 1.5 - S0)
    if p0.length > 1e-4 and pr.length > 1e-4:
        a, b = pr.normalized(), p0.normalized()
        return math.atan2(a.cross(b).dot(e0), a.dot(b))
    return 0.0


def _polo_de_pose(S, K, W, phi, giro=None):
    """Dónde va el polo para que la rodilla quede como está (None si la pierna está derecha del todo).
    giro = hacia dónde mira el frente del muslo con su clave (de _frente_muslo): con la pierna casi derecha la
    rodilla ya no dice para dónde dobla, y el muslo salía girado (7° en la clave de la pata estirada)."""
    u = W - S
    if u.length < 1e-5:
        return None
    largo = u.length
    u = u.normalized()
    pk = (K - S) - u * (K - S).dot(u)
    d = None
    if pk.length >= 1e-3:
        d = Matrix.Rotation(-phi, 3, u) @ pk.normalized()
    if giro is not None:
        g = giro - u * giro.dot(u)
        if g.length > 1e-4:
            g = g.normalized()
            # doblada se manda la rodilla; casi derecha, el muslo (sin brincos entre las dos)
            w = min(1.0, pk.length / (0.06 * largo)) if d is not None else 0.0
            d = (d * w + g * (1.0 - w)) if d is not None else g
            if d.length < 1e-6:
                d = g
            d = d.normalized()
    if d is None:
        return None
    return S + u * (K - S).dot(u) + d * 1.5


def _frente_muslo(ob, mu_n, pie):
    """El frente de la pata (hacia la rodilla escondida) en descanso, girado como va el muslo ahorita."""
    b, pb = ob.data.bones[mu_n], ob.pose.bones[mu_n]
    fr = Vector(json.loads(ob.get("rivet_frentes") or "{}").get(pie, (0, -1, 0)))
    R = pb.matrix.to_3x3() @ b.matrix_local.to_3x3().inverted()
    return R @ fr


def _estado_ik_r15(ob, si):
    """Prende o apaga el IK del R15 sin hornear (las claves de las piernas ya llegaron de rivet)."""
    ob["rivet_ik_on"] = 1 if si else 0
    _influencia(ob, 1.0 if si else 0.0)
    for pie in patas_de(ob):
        for x in (_pie(pie), _rodilla(pie)):
            if x in ob.data.bones:
                _esconder(ob, x, not si)
    _candado_piernas(ob, si)


def _candado_piernas(ob, si):
    """R15 con IK: muslo, pantorrilla y pie no se giran a mano (los mueve la placa). Y se esconden, como en los
    rigs R15 de Blender (MrXen0, RRS): con IK los controles FK de la pierna no se ven, así no se enciman."""
    for pie, xs in patas_de(ob).items():
        for x in xs + (pie,):
            pb = ob.pose.bones.get(x)
            if pb:
                _esconder(ob, x, si)
                pb.lock_location = (si, si, si)
                pb.lock_rotation = (si, si, si)
                pb.lock_rotation_w = si
                # (candado de rivet, no tuyo: no se le manda a rivet como Movimiento)
                pb["rivet_candado"] = 1 if si else 0


def _caja_verts(c, h):
    """Las 8 esquinas de una caja con centro c y medio tamaño h (en el espacio que sea)."""
    return [(c[0] + sx * h[0], c[1] + sy * h[1], c[2] + sz * h[2])
            for sz in (-1, 1) for (sx, sy) in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _aro_maestro(ob, cajas, inv0):
    # el aro de "todo el personaje" como en rivet (Studio): en el piso, radio max(3.4, 0.8 x lo ancho)
    xs, ys = [], []
    for c in cajas:
        P = inv0 @ de_roblox(c["cf"])
        for sx in (-1, 1):
            for sz in (-1, 1):
                v = P @ Vector((sx * c["t"][0] / 2, sz * c["t"][2] / 2, 0))
                xs.append(v.x)
                ys.append(v.y)
    r = max(3.4, max(max(xs) - min(xs), max(ys) - min(ys)) * 0.8) if xs else 3.4
    _forma_ctrl(ob, MAESTRO, [(rr * math.cos(k / 32 * math.tau), -0.1, rr * math.sin(k / 32 * math.tau))
                              for rr in (r, r - 0.4) for k in range(32)],
                [(k, (k + 1) % 32) for k in range(32)] + [(32 + k, 32 + (k + 1) % 32) for k in range(32)])
    try:
        pm = ob.pose.bones[MAESTRO]
        pm.color.palette = "CUSTOM"
        pm.color.custom.normal = (0.92, 0.92, 0.92)
        pm.color.custom.select = (1, 1, 1)
        pm.color.custom.active = (1, 1, 1)
    except AttributeError:
        pass


def _angulo_polo(k, *pes):
    """El ángulo del polo que deja la pierna escondida igual que en descanso (todos sus huesos)."""
    def error(ang):
        k.pole_angle = ang
        bpy.context.view_layer.update()
        return sum(abs(a - b) for pe in pes for ra, rb in zip(pe.matrix.to_3x3(), pe.bone.matrix_local.to_3x3()) for a, b in zip(ra, rb))
    mejor = min((error(a), a) for a in [i * math.pi / 18 - math.pi for i in range(36)])
    paso = math.pi / 36
    while paso > 1e-4:
        mejor = min(mejor, (error(mejor[1] - paso), mejor[1] - paso), (error(mejor[1] + paso), mejor[1] + paso))
        paso /= 2
    k.pole_angle = mejor[1]


def _frente_pata(ob, eb, mu_n, pie, caja_de, inv0):
    """Hacia dónde está "enfrente" para la rodilla de esta pata: el frente (LookVector) de la parte de donde cuelga
    la cadera, como en rivet (Rig.ikPiernaBlender); al revés si la pata dobla hacia atrás. Se guarda para medir φ."""
    papa = eb[mu_n].parent
    fr = Vector((0, -1, 0))
    c = caja_de.get(papa.name) if papa is not None else None
    if c:
        fr = (inv0.to_3x3() @ de_roblox(c[1]["cf"]).to_3x3() @ Vector((0, -1, 0))).normalized()
    if pata_atras(ob, pie):
        fr = -fr
    t = json.loads(ob.get("rivet_frentes") or "{}")
    t[pie] = list(fr)
    ob["rivet_frentes"] = json.dumps(t)
    return fr


def poner_ik_r15(ob):
    """El rig R15 de rivet (igual en Studio y en Blender):
      · un círculo maestro en el piso mueve todo;
      · LowerTorso es la cadera: mueve todo el cuerpo y los pies se quedan en sus placas;
      · UpperTorso gira desde la cintura, la cabeza y los brazos son FK (como el R6 de rivet);
      · cada pie tiene su placa (IK, como el LegIK de los rigs R15 de Blender): la pierna (muslo y pantorrilla)
        llega al tobillo con la rodilla hacia su polo (1.5 enfrente del pie, hijo de la placa) y el pie gira
        con la placa.
    Por dentro, como en el R6: una pierna escondida de dos huesos (cadera-rodilla-tobillo) hace el IK y los
    huesos de rivet se pegan a ella (así las claves que van y vienen siguen siendo las de los Motor6D)."""
    try:
        cajas = json.loads(ob.get("rivet_cajas") or "[]")
        r0 = de_roblox(json.loads(ob["rivet_raiz0"])) if ob.get("rivet_raiz0") else ob.matrix_world.copy()
    except (ValueError, KeyError):
        return False
    inv0 = r0.inverted()
    caja_de = {}
    for c in cajas:
        v = c["t"][0] * c["t"][1] * c["t"][2]
        if c["hueso"] not in caja_de or v > caja_de[c["hueso"]][0]:
            caja_de[c["hueso"]] = (v, c)
    frente = Vector((0, -1, 0))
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
    # al rehacerlo (addon nuevo o patas distintas): fuera lo de antes, y sin candados viejos
    for pb in ob.pose.bones:
        viejas = [k for k in pb.constraints if k.name.startswith("rivet")]
        for k in viejas:
            pb.constraints.remove(k)
        if viejas and not es_control(pb.name):
            pb.lock_location = (False, False, False)
            pb.lock_rotation = (False, False, False)
            pb.lock_rotation_w = False
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ob.data.edit_bones
    for b in list(eb):
        if b.name.startswith("rivet ") and b.name != MAESTRO:
            eb.remove(b)
    patas = patas_de(ob)
    if not patas:
        bpy.ops.object.mode_set(mode="OBJECT")
        return False
    tob = {p: eb[p].head.copy() for p in patas}
    piso = sum(tob.values(), Vector()) / len(tob)
    piso.z = min(v.z for v in tob.values()) - 0.3
    m = eb.get(MAESTRO)
    if m is None:
        m = eb.new(MAESTRO)
        m.head = piso
        m.tail = piso + Vector((0, 0, 1))
    m.use_deform = False
    for b in list(eb):
        if b.parent is None and b.name != MAESTRO:
            b.parent = m
            b.use_connect = False
    for pie, (mu_n, es_n) in patas.items():
        frente = _frente_pata(ob, eb, mu_n, pie, caja_de, inv0)
        cadera, rodilla, tobillo = eb[mu_n].head.copy(), eb[es_n].head.copy(), tob[pie]
        rodilla_real = rodilla.copy()
        # si la pierna está derecha del todo, la rodilla escondida va un pelito adelante (si no, el IK no sabe a dónde doblar)
        u = (tobillo - cadera).normalized()
        k_ = rodilla - cadera
        if (k_ - u * k_.dot(u)).length < 0.01:
            rodilla = rodilla + frente * 0.01
        t = eb.new(_pie(pie))
        t.head, t.tail, t.roll = eb[pie].head.copy(), eb[pie].tail.copy(), eb[pie].roll
        t.parent = m
        mu = eb.new(_muslo(pie))
        mu.head, mu.tail = cadera, rodilla
        mu.parent = eb[mu_n].parent
        es = eb.new(_espinilla(pie))
        es.head, es.tail = rodilla, tobillo
        es.parent = mu
        es.use_connect = True
        for real, papa in ((mu_n, mu), (es_n, es)):
            bl = eb.new(_bloque(real))
            bl.head, bl.tail, bl.roll = eb[real].head.copy(), eb[real].tail.copy(), eb[real].roll
            bl.parent = papa
            bl.use_deform = False
        # la rodilla (polo): 1.5 enfrente de la rodilla, como el control de rodilla de rivet en Studio
        po = eb.new(_rodilla(pie))
        po.head = cadera + u * (rodilla_real - cadera).dot(u) + frente * 1.5
        po.tail = po.head + frente * 0.3
        po.parent = t
        for b in (t, mu, es, po):
            b.use_deform = False
    bpy.ops.object.mode_set(mode="POSE")
    for pie, (mu_n, es_n) in patas_de(ob).items():
        pe = ob.pose.bones[_espinilla(pie)]
        k = pe.constraints.new("IK")
        k.name = "rivet IK"
        k.target = ob
        k.subtarget = _pie(pie)
        k.pole_target = ob
        k.pole_subtarget = _rodilla(pie)
        k.chain_count = 2
        k.use_stretch = False
        k.use_tail = True
        for x in (_muslo(pie), _espinilla(pie)):
            ob.pose.bones[x].ik_stretch = 0
        _angulo_polo(k, ob.pose.bones[_muslo(pie)], pe)
        for real in (mu_n, es_n):
            ct = ob.pose.bones[real].constraints.new("COPY_TRANSFORMS")
            ct.name = "rivet sigue"
            ct.target = ob
            ct.subtarget = _bloque(real)
        cr = ob.pose.bones[pie].constraints.new("COPY_ROTATION")
        cr.name = "rivet gira"
        cr.target = ob
        cr.subtarget = _pie(pie)
        # 15 partes + 2 placas = 17 controles (como el R6: 6 + 2). Los ayudantes van escondidos; muslo,
        # pantorrilla y pie se ven y se eligen, pero con IK los mueve la placa (candado puesto)
        for x in (_muslo(pie), _espinilla(pie), _bloque(mu_n), _bloque(es_n)):
            _esconder(ob, x, True)
        # la rodilla se ve (una flecha desde la rodilla, como en rivet): solo se mueve, no gira
        pr_ = ob.pose.bones[_rodilla(pie)]
        pr_.lock_rotation = (True, True, True)
        pr_.lock_rotation_w = True
        pr_.lock_scale = (True, True, True)
        _forma_ctrl(ob, _rodilla(pie), *_flecha())
        ob.pose.bones[_rodilla(pie)].custom_shape.data["rivet_flecha"] = 1
        _candado_piernas(ob, True)
        pt = ob.pose.bones[_pie(pie)]
        pt.rotation_mode = "QUATERNION"
        # la placa como en rivet (Studio, controles R15): plana, a media altura de abajo del pie
        c = caja_de.get(pie)
        if c:
            c = c[1]
            P = de_roblox(c["cf"])
            ext = [c["t"][0] / 2, c["t"][2] / 2, c["t"][1] / 2]
            mm = (r0 @ pt.bone.matrix_local).inverted() @ P
            # igual que la placa de rivet (Vista.cfPlaca/tamPlaca): pegada a la suela, 0.1 más ancha, 0.18 de grueso
            # como el IKTarget del rig R6 IK: 1.061 del ancho del pie, 0.19 de grueso y su piquito al frente
            vs, cs = _placa_ik(0, 0, -ext[2] + 0.07, ext[0] * 1.061, ext[1] * 1.061, 0.095)
            _forma_ctrl(ob, _pie(pie), [tuple(mm @ Vector(v)) for v in vs], [], cs)
    ob.pose.bones[MAESTRO].rotation_mode = "QUATERNION"
    _aro_maestro(ob, cajas, inv0)
    ob["rivet_ik"] = IK_VERSION
    ob["rivet_ik_r15"] = 1
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.hide_set(oculto)
    if modo != "OBJECT":
        bpy.ops.object.mode_set(mode=modo)
    elif activo is not None and activo != ob:
        ob.select_set(False)
        bpy.context.view_layer.objects.active = activo
        activo.select_set(True)
    return True


def matriz_raiz(ob):
    """La raíz de verdad: el Armature y, encima, lo que se movió el círculo maestro."""
    if MAESTRO in ob.pose.bones:
        pm = ob.pose.bones[MAESTRO]
        return ob.matrix_world @ pm.matrix @ pm.bone.matrix_local.inverted()
    return ob.matrix_world


def _leer_claves(ob, sc, todos, r15, porHueso, placas, curva, salida, RAIZ):
    E = ejes(ob)
    for f in todos:
        sc.frame_set(f)
        if r15:
            # placas de los pies: si el pie no alcanza su placa (cuelga arriba de ella), va cuánto le falta, para que
            # en rivet la placa quede donde está aquí (como en el R6)
            for pie in patas_de(ob):
                if f in porHueso.get(pie, ()):
                    d = _falta_r15(ob, pie) or (0.0, 0.0, 0.0)
                    placas.setdefault(pie, []).append([f, d[0], d[1], d[2]] + _SIN_GIRO + [0.0, 0.0, 0.0])
        for h, fr in porHueso.items():
            if f in fr:
                m = matriz_raiz(ob) if h == RAIZ else a_rivet(E, h, matriz_hueso(ob, ob.pose.bones[h]))
                t, d = curva.get((h, f), ("Linear", "In"))
                salida[h].append([f, a_roblox(m), t or "Linear", d or "In"])


def _sin_comps(ob):
    """Apaga los Comportamientos (curva, fórmulas, mirar...) mientras se lee la pose de las claves.
    En rivet van encima de la pose: si la placa del pie se saca con la curva puesta, el IK la trae ya
    doblada y la curva la vuelve a doblar (la pata quedaba girada otra vez). Regresa cómo estaban."""
    antes = []
    for pb in ob.pose.bones:
        for k in pb.constraints:
            # las de rivet, y las tuyas que rivet también hace (como Comportamiento, encima de la pose)
            if not k.mute and (k.name.startswith("rivet comp")
                               or (k.type in _LAS_HACE_RIVET and not k.name.startswith("rivet"))):
                antes.append(k)
                k.mute = True
    return antes


def _con_comps(antes):
    for k in antes:
        try:
            k.mute = False
        except ReferenceError:
            pass


def matriz_hueso(ob, pb):
    """Lo que el hueso tiene de verdad en pantalla (con el IK encima), como matrix_basis."""
    return ob.convert_space(pose_bone=pb, matrix=pb.matrix, from_space="POSE", to_space="LOCAL")


def pies_a_claves(ob, frames, tabla, placas=None):
    """Con las claves de rivet ya puestas en las piernas: la placa de cada pie va a donde quedó el fondo de la
    pierna en esos frames, para que el IK dé (casi) la misma pose que en rivet.
    placas = {pierna: {frame: (dx, dy, dz)}}: en esas claves el pie de rivet no alcanzaba su placa (colgaba arriba
    de ella, como con el IKTarget de Blender); la placa va corrida eso (espacio de la raíz, en Roblox)."""
    if placas is None:
        # las de la última toma que mandó rivet (al prender el IK en el panel)
        try:
            placas = {n: {int(f): tuple(v) for f, v in t.items()} for n, t in json.loads(ob.get("rivet_placas", "{}")).items()}
        except (ValueError, TypeError, AttributeError):
            placas = {}
    if not ik_prendido(ob) or not frames:
        return 0
    if ob.get("rivet_ik_r15"):
        return _pies_a_claves_r15(ob, frames, tabla, placas)
    sc = bpy.context.scene
    fondo = {n: Vector(v) for n, v in json.loads(ob["rivet_ik_fondo"]).items()}
    ks = [ob.pose.bones[n].constraints.get("rivet sigue") for n in PIERNAS]
    for k in ks:
        if k:
            k.influence = 0.0
    pos = {}
    apagados = _sin_comps(ob)
    for f in frames:
        sc.frame_set(f)
        for n in PIERNAS:
            pb = ob.pose.bones[n]
            pos[(n, f)] = pb.matrix @ pb.bone.matrix_local.inverted() @ fondo[n]
            d = placas.get(n, {}).get(f)
            if d is not None:
                rot = Matrix.Identity(3)
                if MAESTRO in ob.pose.bones:
                    pm = ob.pose.bones[MAESTRO]
                    rot = (pm.matrix @ pm.bone.matrix_local.inverted()).to_3x3()
                pos[(n, f)] = pos[(n, f)] + rot @ (K @ Vector(d))
    _con_comps(apagados)
    _influencia(ob, 1.0 if ik_prendido(ob) else 0.0)
    n_ = 0
    tabla2 = {}
    for n in PIERNAS:
        pt = ob.pose.bones[_pie(n)]
        for f in frames:
            M = Matrix.Translation(pos[(n, f)]) @ pt.bone.matrix_local.to_3x3().to_4x4()
            pt.location = ob.convert_space(pose_bone=pt, matrix=M, from_space="POSE", to_space="LOCAL").translation
            pt.rotation_quaternion = (1, 0, 0, 0)
            pt.keyframe_insert("location", frame=f, group=pt.name)
            tabla2[('pose.bones["%s"].location' % pt.name, f)] = tabla.get(f, ("LINEAR", "AUTO"))
            n_ += 1
    poner_curvas(ob, tabla2)
    return n_


def _rot_maestro(ob):
    if MAESTRO in ob.pose.bones:
        pm = ob.pose.bones[MAESTRO]
        return (pm.matrix @ pm.bone.matrix_local.inverted()).to_3x3()
    return Matrix.Identity(3)


def _falta_r15(ob, pie):
    """R15 y rigs propios: cuánto le falta al pie para llegar a su placa (la placa se despegó porque la pierna no
    alcanza), en el espacio de la raíz y en Roblox. None si el pie está en su placa."""
    pt = ob.pose.bones.get(_pie(pie))
    pb = ob.pose.bones.get(pie)
    if pt is None or pb is None:
        return None
    Mw = ob.matrix_world
    dW = (Mw @ pt.head) - (Mw @ pb.head)
    if dW.length < 0.08:  # (el IK de Blender deja un pelito aunque sí alcance)
        return None
    d = K @ (matriz_raiz(ob).to_3x3().normalized().inverted() @ dW)
    return (d.x, d.y, d.z)


_SIN_GIRO = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]


def placas_r15_ahora(ob):
    """Las placas despegadas de ahorita, como las del R6: {pie: [dx, dy, dz, giro(9), cadera(3)]}."""
    out = {}
    if not (ob.get("rivet_ik_r15") and ik_prendido(ob)):
        return out
    for pie in patas_de(ob):
        d = _falta_r15(ob, pie)
        out[pie] = [round(x, 4) for x in (list(d or (0.0, 0.0, 0.0)) + _SIN_GIRO + [0.0, 0.0, 0.0])]
    return out


def placas_r15_de_pose(ob, placas=None):
    """La pose de rivet ya puesta en los huesos (sin claves): las placas y rodillas van a donde está cada pie, así el
    IK da esa misma pose (si no, con IK los huesos siguen a las placas y no se ve nada hasta que llegan las claves).
    placas = {pie: [dx, dy, dz, ...]}: la placa va corrida eso (el pie de rivet no la alcanzaba)."""
    if not (ob.get("rivet_ik_r15") and ik_prendido(ob)):
        return 0
    placas = placas or {}
    phis = {pie: _phi_r15(ob, mu_n, es_n, pie) for pie, (mu_n, es_n) in patas_de(ob).items()}
    _influencia(ob, 0.0)
    apagados = _sin_comps(ob)
    bpy.context.view_layer.update()
    pos, polos = {}, {}
    for pie, (mu_n, es_n) in patas_de(ob).items():
        pos[pie] = ob.pose.bones[pie].matrix.copy()
        polos[pie] = _polo_de_pose(ob.pose.bones[mu_n].head.copy(), ob.pose.bones[es_n].head.copy(),
                                   ob.pose.bones[pie].head.copy(), phis[pie], _frente_muslo(ob, mu_n, pie))
    _con_comps(apagados)
    _influencia(ob, 1.0)
    rot = _rot_maestro(ob)
    n = 0
    for pie in patas_de(ob):
        pt = ob.pose.bones.get(_pie(pie))
        if pt is None:
            continue
        M = pos[pie]
        q = placas.get(pie)
        if isinstance(q, (list, tuple)) and len(q) >= 3 and abs(q[0]) + abs(q[1]) + abs(q[2]) > 1e-6:
            M = M.copy()
            M.translation = M.translation + rot @ (K @ Vector(q[0:3]))
        L = ob.convert_space(pose_bone=pt, matrix=M, from_space="POSE", to_space="LOCAL")
        pt.rotation_mode = "QUATERNION"
        pt.location = L.translation
        pt.rotation_quaternion = L.to_quaternion()
        bpy.context.view_layer.update()
        po = ob.pose.bones.get(_rodilla(pie))
        if po is not None:
            Q = polos.get(pie)
            if Q is None:
                po.location = (0, 0, 0)
            else:
                rel = pt.bone.matrix_local.inverted() @ po.bone.matrix_local
                Mp = pt.matrix @ rel
                Mp.translation = Q
                po.location = ob.convert_space(pose_bone=po, matrix=Mp, from_space="POSE", to_space="LOCAL").translation
        n += 1
    bpy.context.view_layer.update()
    return n


def _pies_a_claves_r15(ob, frames, tabla, placas=None):
    """R15: en cada frame la placa va a donde quedó el pie con las claves de rivet (lugar y giro), así el IK
    da la misma pose que en rivet."""
    sc = bpy.context.scene
    _influencia(ob, 0.0)
    pos = {}
    polos = {}
    apagados = _sin_comps(ob)
    phis = {pie: _phi_r15(ob, mu_n, es_n, pie) for pie, (mu_n, es_n) in patas_de(ob).items()}
    for f in frames:
        sc.frame_set(f)
        for pie, (mu_n, es_n) in patas_de(ob).items():
            pos[(pie, f)] = ob.pose.bones[pie].matrix.copy()
            # la rodilla (polo) va a donde deja la rodilla como en rivet
            polos[(pie, f)] = _polo_de_pose(ob.pose.bones[mu_n].head.copy(), ob.pose.bones[es_n].head.copy(),
                                            ob.pose.bones[pie].head.copy(), phis[pie], _frente_muslo(ob, mu_n, pie))
    _con_comps(apagados)
    _influencia(ob, 1.0)
    n_ = 0
    tabla2 = {}
    placas = placas or {}
    for pie in patas_de(ob):
        pt = ob.pose.bones[_pie(pie)]
        for f in frames:
            Mf = pos[(pie, f)]
            d = placas.get(pie, {}).get(f)
            if d is not None:
                # en esa clave el pie de rivet no alcanzaba su placa: la placa va corrida (como el IKTarget del R6)
                sc.frame_set(f)
                Mf = Mf.copy()
                Mf.translation = Mf.translation + _rot_maestro(ob) @ (K @ Vector(d))
            M = ob.convert_space(pose_bone=pt, matrix=Mf, from_space="POSE", to_space="LOCAL")
            q = M.to_quaternion()
            pt.location = M.translation
            pt.rotation_quaternion = q
            pt.keyframe_insert("location", frame=f, group=pt.name)
            pt.keyframe_insert("rotation_quaternion", frame=f, group=pt.name)
            for r in ("location", "rotation_quaternion"):
                tabla2[('pose.bones["%s"].%s' % (pt.name, r), f)] = tabla.get(f, ("LINEAR", "AUTO"))
            n_ += 1
    for pie in patas_de(ob):
        po = ob.pose.bones.get(_rodilla(pie))
        if po is None:
            continue
        pt = ob.pose.bones[_pie(pie)]
        rel = pt.bone.matrix_local.inverted() @ po.bone.matrix_local
        for f in frames:
            Q = polos.get((pie, f))
            if Q is None:
                po.location = (0, 0, 0)
            else:
                sc.frame_set(f)
                Mp = pt.matrix @ rel
                Mp.translation = Q
                po.location = ob.convert_space(pose_bone=po, matrix=Mp, from_space="POSE", to_space="LOCAL").translation
            po.keyframe_insert("location", frame=f, group=po.name)
            tabla2[('pose.bones["%s"].location' % po.name, f)] = tabla.get(f, ("LINEAR", "AUTO"))
    poner_curvas(ob, tabla2)
    return n_


def accion_de_toma(ob, toma, nombre, vivo):
    """La acción donde van las claves de esta toma. En vivo se reescribe la misma, pero solo si es de esta toma:
    si cambiaste de toma en rivet, la de la otra toma se queda como estaba (y si ya habías tenido esta, se vuelve a usar)."""
    ad = ob.animation_data or ob.animation_data_create()
    if vivo and ad.action and ad.action.get("rivet_toma", toma) == toma:
        limpiar_claves(ob)
        act = ad.action
    else:
        vieja = bpy.data.actions.get(nombre)
        if vivo and vieja is not None and vieja.get("rivet_toma") == toma:
            if ad.action:
                ad.action.use_fake_user = True
            ad.action = vieja
            limpiar_claves(ob)
            act = vieja
        else:
            act = accion_nueva(ob, nombre)
    act["rivet_toma"] = toma
    act.use_fake_user = True
    return act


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
        giro = ("rotation_quaternion", 4) if pb.rotation_mode == "QUATERNION" else (
            ("rotation_axis_angle", 4) if pb.rotation_mode == "AXIS_ANGLE" else ("rotation_euler", 3))
        for prop, k in (("location", 3), giro):
            for i in range(k):
                try:
                    act.fcurve_ensure_for_datablock(ob, base + prop, index=i, group_name=pb.name)
                    n += 1
                except Exception:
                    pass
    return n


def _valores_en(ob, hueso):
    """{frame: los números de todas sus curvas en ese frame, en texto} de un hueso con claves."""
    d = {}
    for fc in curvas_de(ob):
        if _hueso_de(fc.data_path) != hueso:
            continue
        for kp in fc.keyframe_points:
            d.setdefault(str(int(round(kp.co.x))), []).append(
                "%s%d=%.4f%s" % (fc.data_path[-4:], fc.array_index, kp.co.y, kp.interpolation[:3]))
    return {f: ",".join(sorted(x)) for f, x in d.items()}


def _pose_sin_clave(ob, guardada):
    """Regresa la pose de antes a los huesos sin ninguna clave (los que en rivet están posados sin clave).
    Las curvas vacías (asegurar_curvas) no cuentan."""
    con = set()
    for fc in _curvas_id(ob):
        dp = fc.data_path
        if dp.startswith('pose.bones["') and len(fc.keyframe_points):
            con.add(dp[12:dp.index('"]')])
    for pb in ob.pose.bones:
        if pb.name not in con and pb.name in guardada:
            pb.matrix_basis = guardada[pb.name]


def _huella_cajas(a):
    inv0 = de_roblox(a["raiz0"]).inverted() if a.get("raiz0") else Matrix.Identity(4)
    x = []
    for c in a.get("cajas", []):
        M = inv0 @ de_roblox(c["cf"]) if c.get("cf") else Matrix.Identity(4)
        x.append([c.get("n"), c.get("hueso"), [round(v, 3) for v in c.get("t") or []], [round(v, 3) for v in c.get("c") or []],
                  round(c.get("tr") or 0, 2), [round(v, 3) for fila in M for v in fila]])
    return hashlib.sha1(json.dumps(x, sort_keys=True).encode()).hexdigest()


_POR_QUE = {"r": ""}  # (por qué se rehizo el rig la última vez; para revisar)

# lo que tú le pusiste en Blender a cada hueso (Blender manda): si el rig se rehace, se le vuelve a poner
_NO_COPIAR = {"rna_type", "type", "is_valid", "error_location", "error_rotation", "is_override_data_editable",
              "active", "show_expanded"}


def guardar_propio(ob):
    # (con los ejes de cada hueso: si al rehacerlo el hueso queda girado de otro modo, lo tuyo se pasa a los nuevos)
    # (los candados de rivet para jalar no son tuyos: se quitan aquí y se vuelven a poner al final)
    from . import jalar
    jalar.quitar(ob)
    g = {"bones": {}, "modo": ob.mode, "ejes": ob.get("rivet_ejes") or "{}"}
    for pb in ob.pose.bones:
        if pb.name.startswith("rivet"):
            continue
        ks = []
        for c in pb.constraints:
            if c.name.startswith("rivet"):
                continue
            v = {}
            for pr in c.bl_rna.properties:
                n = pr.identifier
                if n in _NO_COPIAR or pr.is_readonly:
                    continue
                x = getattr(c, n, None)
                if pr.type == "POINTER":
                    v[n] = ("@", x.name if x is not None else None, x == ob)
                elif getattr(pr, "is_array", False) or pr.type in ("FLOAT", "INT", "BOOLEAN") and hasattr(x, "__len__"):
                    v[n] = tuple(x)
                else:
                    v[n] = x
            ks.append((c.type, v))
        g["bones"][pb.name] = {
            "rot": pb.rotation_mode, "lr": tuple(pb.lock_rotation), "lrw": pb.lock_rotation_w,
            "ll": tuple(pb.lock_location), "ls": tuple(pb.lock_scale), "k": ks}
    return g


_LETRA = "xyz"


def _pasar_ejes(x, P):
    """Lo tuyo de un hueso (candados, modo de giro, restricciones) de sus ejes de antes a los de ahora.
    P: v_ahora = P @ v_antes (giro de 90°/180°)."""
    mapa = {}
    for i in range(3):
        v = P @ Vector([1.0 if k == i else 0.0 for k in range(3)])
        j = max(range(3), key=lambda k: abs(v[k]))
        mapa[i] = (j, 1.0 if v[j] > 0 else -1.0)

    def tri(t, signo=False):
        if not (isinstance(t, tuple) and len(t) == 3):
            return t
        r = list(t)
        for i in range(3):
            j, sg = mapa[i]
            r[j] = t[i]
        return tuple(r)

    def orden(o):
        if not (isinstance(o, str) and len(o) == 3 and all(c in "XYZ" for c in o)):
            return o
        return "".join("XYZ"[mapa["XYZ".index(c)][0]] for c in o)
    x = dict(x)
    x["rot"] = orden(x.get("rot"))
    x["lr"] = tri(x.get("lr"))
    ks = []
    for tipo, v in x.get("k", []):
        v = dict(v)
        nuevo = dict(v)
        for i, e in enumerate(_LETRA):
            j, sg = mapa[i]
            f = _LETRA[j]
            for pre in ("use_", "invert_", "use_limit_"):
                if pre + e in v:
                    nuevo[pre + f] = v[pre + e]
            if "min_" + e in v and "max_" + e in v and isinstance(v["min_" + e], (int, float)):
                mn, mx = v["min_" + e], v["max_" + e]
                if sg < 0:
                    mn, mx = -mx, -mn
                nuevo["min_" + f], nuevo["max_" + f] = mn, mx
        ta = v.get("track_axis")
        if isinstance(ta, str) and ta.startswith("TRACK_"):
            neg = "NEGATIVE_" in ta
            i = "XYZ".index(ta[-1])
            j, sg = mapa[i]
            nuevo["track_axis"] = "TRACK_" + ("NEGATIVE_" if (neg != (sg < 0)) else "") + "XYZ"[j]
        if isinstance(v.get("euler_order"), str):
            nuevo["euler_order"] = orden(v["euler_order"])
        ks.append((tipo, nuevo))
    x["k"] = ks
    return x


def poner_propio(ob, g):
    if not g:
        return
    try:
        antes = json.loads(g.get("ejes") or "{}")
    except (ValueError, TypeError):
        antes = {}
    ahora = ejes(ob)
    for n, x in g["bones"].items():
        pb = ob.pose.bones.get(n)
        if pb is None:
            continue
        Oa = Matrix((antes[n][0:3], antes[n][3:6], antes[n][6:9])) if isinstance(antes.get(n), list) and len(antes[n]) == 9 else Matrix.Identity(3)
        On = ahora[n].to_3x3() if n in ahora else Matrix.Identity(3)
        P = On.transposed() @ Oa
        if any(abs(P[i][j] - (1.0 if i == j else 0.0)) > 1e-3 for i in range(3) for j in range(3)):
            x = _pasar_ejes(x, P)
        try:
            pb.rotation_mode = x["rot"]
            pb.lock_rotation = x["lr"]
            pb.lock_rotation_w = x["lrw"]
            pb.lock_location = x["ll"]
            pb.lock_scale = x["ls"]
        except (TypeError, ValueError, AttributeError):
            pass
        for tipo, v in x["k"]:
            if v.get("name") and v["name"] in pb.constraints:
                continue
            try:
                c = pb.constraints.new(tipo)
            except (TypeError, ValueError):
                continue
            for k, val in v.items():
                try:
                    if isinstance(val, tuple) and len(val) == 3 and val[0] == "@":
                        setattr(c, k, ob if val[2] else (bpy.data.objects.get(val[1]) if val[1] else None))
                    else:
                        setattr(c, k, val)
                except (TypeError, ValueError, AttributeError):
                    pass


def rig_cambio(ob, a, toma=False):
    """¿El rig que manda rivet (taller en vivo) es otro que el de este Armature? Compara con lo que hay de verdad (no
    con lo último que llegó): si moviste un hueso aquí y rivet lo tomó, no se rehace.
    toma=True: una toma (no el taller). Solo cuenta dónde quedan los huesos y de quién cuelgan: si guardaste el rig en
    el taller de rivet con otro descanso, el Armature de la toma ya no es el de rivet (la pose salía distinta)."""
    if not toma and ob.get("rivet_cajas_huella") != _huella_cajas(a):
        _POR_QUE["r"] = "cajas"
        return True
    if not toma and "rivet_ejes" not in ob:
        # armado antes de que los huesos fueran a lo largo de su pieza: se rehace una vez (lo tuyo se queda)
        _POR_QUE["r"] = "ejes"
        return True
    if toma:
        # cada pieza cuelga de su hueso con el descanso que rivet tenía al armarlo: si rivet ya tiene otro, la pieza
        # quedaba en otro lado en Blender (sin clave, Blender la dejaba donde estaba y rivet la tomaba de ahí)
        c1s = c1_guardados(ob)
        for h in a["huesos"]:
            v = c1s.get(h["n"])
            if v and h.get("c1") and any(abs(x - y) > 1e-4 for x, y in zip(v, h["c1"])):
                _POR_QUE["r"] = "descanso " + h["n"]
                return True
    inv0 = de_roblox(a["raiz0"]).inverted() if a.get("raiz0") else ob.matrix_world.inverted()
    nombres = {h["n"] for h in a["huesos"]}
    E = ejes(ob)
    # (taller de rivet con puntas: cómo quedaría cada hueso y cuáles irían conectados)
    n_cola = any(isinstance(h.get("cola"), list) for h in a["huesos"])
    esperado, conecta = {}, {}
    if not toma and n_cola:
        esperado = _ejes_de(a, inv0)
        cab, punta = {}, {}
        for h in a["huesos"]:
            Mh = inv0 @ de_roblox(h["B"])
            ex = esperado.get(h["n"])
            Mo = Mh @ (ex[0] if ex else Matrix.Identity(4))
            cab[h["n"]] = Mh.translation
            punta[h["n"]] = Mh.translation + Mo.to_3x3().normalized() @ Vector((0, ex[1] if ex else 0.4, 0))
        for h in a["huesos"]:
            p = h.get("papa")
            conecta[h["n"]] = bool(h.get("con")) and p in punta and (cab[h["n"]] - punta[p]).length < 1e-3
    if any(b.name not in nombres and not b.name.startswith("rivet") for b in ob.data.bones):
        _POR_QUE["r"] = "sobra un hueso"
        return True
    for h in a["huesos"]:
        b = ob.data.bones.get(h["n"])
        papa = b.parent.name if b is not None and b.parent and not b.parent.name.startswith("rivet") else None
        if b is None or papa != h.get("papa"):
            _POR_QUE["r"] = "papá " + h["n"]
            return True
        M = inv0 @ de_roblox(h["B"]) @ E.get(h["n"], Matrix.Identity(4))
        L = b.matrix_local
        if not toma and n_cola:
            # la punta y si va conectado, como lo armaría ahora (el hueso va por un eje de su unión, como siempre)
            ex = esperado.get(h["n"])
            if ex is not None and abs(b.length - ex[1]) > 1e-3:
                _POR_QUE["r"] = "largo " + h["n"]
                return True
            Oe = ex[0] if ex is not None else Matrix.Identity(4)
            if giro_entre(E.get(h["n"], Matrix.Identity(4)), Oe) > 1e-3:
                _POR_QUE["r"] = "eje " + h["n"]
                return True
            if h.get("papa") and bool(conecta.get(h["n"])) != bool(b.use_connect):
                _POR_QUE["r"] = "conectado " + h["n"]
                return True
        if (L.translation * E.get("", 1.0) - M.translation).length > 1e-3:
            _POR_QUE["r"] = "lugar " + h["n"]
            return True
        if giro_entre(L, M) > 1e-3:
            _POR_QUE["r"] = "giro %s %.4f" % (h["n"], giro_entre(L, M))
            return True
    return False


def giro_entre(a, b):
    """Cuánto gira una matriz respecto a otra (0 a pi). Un giro se puede escribir de dos formas (q y -q): sin esto, dos
    iguales podían salir como una vuelta completa y el rig se rehacía sin necesidad."""
    g = a.to_quaternion().rotation_difference(b.to_quaternion()).angle
    return min(g, 2 * math.pi - g)


def solo_de_rivet(ob, a):
    """¿Este Armature lo armó rivet y no tiene huesos ni objetos que hayas agregado tú? (entonces se puede rehacer)"""
    if not ob.get("rivet_raiz0") or not ob.get("rivet_cajas"):
        return False
    nombres = {h["n"] for h in a["huesos"]}
    if any(b.name not in nombres and not b.name.startswith("rivet") and not b.get("rivet_id") for b in ob.data.bones):
        return False
    return all(any(str(k).startswith("rivet") for k in o.keys()) for o in ob.children_recursive)


def quitar_armadura(ob):
    """Quita un Armature de rivet con sus piezas (para rehacerlo)."""
    modo_objeto()
    for o in list(ob.children_recursive):
        bpy.data.objects.remove(o, do_unlink=True)
    arm = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if arm is not None and arm.users == 0:
        bpy.data.armatures.remove(arm)


def recibir(d):
    """_recibir con una ventana activa: si rivet acaba de abrir el .blend de la toma, Blender todavía no tiene una."""
    from . import servidor
    return servidor.con_ventana(_recibir, d)


def _recibir(d):
    """Una toma de rivet (ver rivet: Blender.datos). Regresa un resumen.
    d["vivo"]: viene sola de rivet en vivo; reescribe la acción que ya tiene cada Armature (no hace una nueva)
    y no te saca del modo en que estás si no hace falta armar uno nuevo."""
    vivo = bool(d.get("vivo"))
    # cada personaje y hueso con su código fijo (rivet 0.707+): lo renombrado en rivet se renombra aquí primero
    for a in d.get("actores", []):
        try:
            reconciliar(a)
        except Exception as e:  # noqa: BLE001 — si algo falla, sigue como antes (por nombre)
            print("rivet: códigos", e)
    # (el rig R6 IK no tiene huesos con los nombres de rivet: si ya existe, no hay que armar nada. Antes esto
    # contaba como "hay que armar" y cada cosa que movías en rivet te sacaba a Object Mode)
    hay_que_armar = any(
        (r6ik.rig_de(a["nombre"]) is None)
        and (armadura_de(a["nombre"], a.get("id")) is None
             or any(h["n"] not in armadura_de(a["nombre"], a.get("id")).data.bones for h in a["huesos"]))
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
    sc["rivet_toma_vivo"] = toma
    if "rivet_toma_nueva" in sc:
        del sc["rivet_toma_nueva"]
    if d.get("lugar"):
        sc["rivet_lugar"] = str(d["lugar"])
    col = coleccion("rivet " + toma)
    res = {"nuevos": [], "emparejados": [], "claves": 0, "sueltos": 0}
    for a in d.get("actores", []):
        if r6ik.es_r6(a) and (r6ik.rig_de(a["nombre"]) or r6ik.ruta_rig()):
            try:
                if recibir_r6(a, col, vivo, toma, res):
                    continue
            except Exception as e:  # noqa: BLE001 — si algo falla, se arma el rig de siempre
                import traceback
                traceback.print_exc()
                print("rivet: rig R6", e)
        ob = armadura_de(a["nombre"], a.get("id"))
        faltan = ob is not None and any(h["n"] not in ob.data.bones for h in a["huesos"])
        cambio = ob is not None and not faltan and rig_cambio(ob, a, toma=not d.get("rig"))
        if faltan and not d.get("rig") and solo_de_rivet(ob, a):
            # el rig tiene huesos nuevos (p. ej. le pusiste una receta): es el mismo personaje, se rehace como con
            # cualquier otro cambio del rig (antes el viejo se quedaba encimado con el nuevo)
            _POR_QUE["r"] = "huesos nuevos"
            cambio = True
        sin_rehacer = False
        if cambio and vivo and d.get("rig"):
            # (el taller de rivet en vivo) cambiaste aquí el rig y rivet todavía no lo trae: no se rehace con lo de
            # rivet (se perdía lo tuyo); en cuanto rivet lo trae, los dos quedan iguales
            from . import rig as _rig
            try:
                f_ahora = _rig.firma(ob)
            except Exception:  # noqa: BLE001
                f_ahora = None
            if f_ahora is not None and ob.get("rivet_firma_rivet") not in (None, f_ahora):
                print("rivet: no rehago el rig de", a["nombre"], "(tus cambios de aquí todavía no llegan a rivet)")
                cambio = False
                sin_rehacer = True
        if cambio and not ob.get("rivet_raiz0"):
            # este Armature lo hiciste tú (no lo armó rivet): nunca se quita ni se rehace
            print("rivet: no rehago", ob.name, "(es tuyo; " + _POR_QUE["r"] + ")")
            cambio = False
        propio = guardar_propio(ob) if ob is not None and (d.get("rig") or cambio) else None
        if cambio:
            # el rig de rivet cambió (en el taller, o lo guardaste ahí y esta toma lo usa): se rehace (el de antes se
            # quita, no se queda como "viejo"); las claves llegan otra vez de rivet y lo tuyo se queda
            print("rivet: rehago el rig de", a["nombre"], "(" + _POR_QUE["r"] + ")")
            quitar_armadura(ob)
            ob = None
        # en vivo, un personaje que ya estaba: su pose sin clave (la que tiene igual en rivet) se queda. Si no,
        # al agregar algo a la toma regresaba a su pose de descanso y luego rivet también
        guardada = None
        if vivo and ob is not None and not faltan:
            # (los que tenían claves y rivet ya no manda ninguna sí van a descanso, como en rivet: si no, al deshacer
            # todo allá, aquí se quedaba la última pose)
            tenian = {_hueso_de(fc.data_path) for fc in curvas_de(ob) if len(fc.keyframe_points)}
            guardada = {pb.name: pb.matrix_basis.copy() for pb in ob.pose.bones if pb.name not in tenian}
        if ob is None or faltan:
            if ob is not None and d.get("rig") and ob.get("rivet_raiz0"):
                quitar_armadura(ob)
            elif ob is not None:
                ob["rivet_actor"] = a["nombre"] + " (viejo)"
            ob = armar(a, col)
            res["nuevos"].append(ob.name)
            if d.get("rig") or propio:
                ob["rivet_cajas_huella"] = _huella_cajas(a)
                if propio:
                    # tus restricciones, modo de giro y candados se quedan (rehacer el rig no los borra)
                    try:
                        poner_propio(ob, propio)
                    except Exception as e:  # noqa: BLE001
                        print("rivet: lo tuyo del rig", e)
                    if vivo and propio.get("modo") in ("POSE", "EDIT"):
                        res.setdefault("volver_modo", []).append((ob.name, propio["modo"]))
        else:
            res["emparejados"].append(ob.name)
            if _con_piel(a) and not _malla_tuya(ob):
                ob.show_in_front = True
            if d.get("rig"):
                # «Qué es» que cambiaste en el taller de rivet (solo si rivet lo cambió: lo que pones aquí manda)
                for h in a["huesos"]:
                    bn = ob.data.bones.get(h["n"])
                    t = h.get("tipo") or ""
                    if bn is None or bn.get("rivet_tipo_rivet", "") == t:
                        continue
                    bn["rivet_tipo_rivet"] = t
                    if t:
                        bn["rivet_tipo"] = t
                    elif "rivet_tipo" in bn:
                        del bn["rivet_tipo"]
            else:
                # una toma hecha con un addon anterior no lo tenía: hace falta para jalar las piezas como en rivet
                for h in a["huesos"]:
                    bn = ob.data.bones.get(h["n"])
                    if bn is not None and h.get("tipo") and "rivet_tipo" not in bn and "rivet_tipo_rivet" not in bn:
                        bn["rivet_tipo"] = bn["rivet_tipo_rivet"] = str(h["tipo"])
            # un rig de antes con cajas fantasma: ahora llega la malla de verdad
            if not _malla_tuya(ob) and (_piel_vieja(ob, a) or (not ob.get("rivet_mallas") and any(c.get("g") or c.get("cara") for c in a.get("cajas", [])))):
                try:
                    poner_piezas(ob, a, col)
                except Exception as e:  # noqa: BLE001
                    print("rivet: mallas", e)
            if ob.get("rivet_formas") != 10:
                try:
                    poner_formas(ob)
                    for o in ob.children:
                        if o.get("rivet_pieza"):
                            o.hide_select = True
                            if o.type == "MESH" and o.color[3] > 0.99:
                                poner_guia(o)
                except Exception as e:  # noqa: BLE001
                    print("rivet: formas", e)
            # las piezas invisibles en Studio (huesos de rivet): escondidas también en un rig que ya tenías
            for o in ob.children:
                if o.get("rivet_pieza") and o.type == "MESH" and o.color[3] < 0.01 and not o.hide_viewport:
                    o["rivet_invisible"] = True
                    o.hide_viewport = True
                    o.hide_render = True
            if d.get("rig") or any(h.get("vis") for h in a["huesos"]) or a.get("grupos") is not None:
                try:
                    poner_vis(ob, a)
                except Exception as e:  # noqa: BLE001
                    print("rivet: forma, color y grupo", e)
        # las patas con IK que dice rivet (R15 y rigs propios): si cambian, el IK se rehace
        pj = json.dumps(a.get("patas") or [], sort_keys=True)
        if a.get("patas") is not None and ob.get("rivet_patas", "[]") != pj:
            ob["rivet_patas"] = pj
            if ob.get("rivet_ik_r15"):
                ob["rivet_ik"] = 0
        ob["rivet_toma"] = toma
        accion_de_toma(ob, toma, "%s · %s" % (toma, a["nombre"]), vivo)
        # las claves van en la pose de descanso de cada hueso: se limpia la pose antes
        for pb in ob.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        if a.get("raiz0") and not a.get("raiz"):
            poner_mundo(ob, de_roblox(a["raiz0"]))
        try:
            if poner_ik(ob):
                # rig nuevo con IK: si las piernas ya vienen animadas desde rivet, se quedan tal cual (IK apagado,
                # se prende en el panel de rivet); si no, IK prendido como en los rigs a mano
                animadas = any(any(abs(x - y) > 1e-4 for x, y in zip(k[1], (0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1)))
                               for h in a["huesos"] if h["n"] in piernas_de(ob) for k in h["k"])
                if ob.get("rivet_ik_r15"):
                    # R15: las piernas de rivet ya son lo que da el IK (la placa y la rodilla salen de ellas)
                    animadas = False
                ob["rivet_ik_on"] = 0 if animadas else 1
                _influencia(ob, 0.0 if animadas else 1.0)
            if d.get("rig") and tiene_ik(ob) and ik_prendido(ob):
                # el rig del taller de rivet: las patas van sin el IK de las placas, como en el taller (ahí rivet no
                # pega los pies al piso). Con el IK, una restricción tuya en el muslo lo movía solo a él y la
                # espinilla y el pie se quedaban con su placa: la pata se partía y rivet la movía entera
                ob["rivet_ik_on"] = 0
                _influencia(ob, 0.0)
        except Exception as e:  # noqa: BLE001 — sin IK, se queda como antes
            print("rivet: ik", e)
        # los Comportamientos y el Movimiento del rig hecho en rivet (placas IK, IK, mirar, copiar giro, límites)
        # (en tu .blend de siempre ya están los tuyos)
        if a.get("comps") is not None and ob.get("rivet_raiz0"):
            try:
                from . import comps
                comps.poner(ob, a["comps"])
            except Exception as e:  # noqa: BLE001 — sin eso, el rig se queda como antes
                import traceback
                traceback.print_exc()
                print("rivet: comportamientos", e)
        if d.get("rig"):
            if ob.get("rivet_jalar_v"):
                from . import jalar
                jalar.quitar(ob)
        else:
            # al mover una pieza sigue unida, como en rivet (G en Blender la despegaba)
            try:
                from . import jalar
                if jalar._es_toma(ob):
                    jalar.poner(ob)
            except Exception as e:  # noqa: BLE001
                print("rivet: jalar", e)
        if d.get("rig"):
            # el rig del taller: su descanso es el que rivet tiene ahorita (no el de cuando se armó)
            c1s = c1_guardados(ob)
            c1s.update({h["n"]: h["c1"] for h in a["huesos"] if h.get("c1")})
            ob["rivet_c1"] = json.dumps(c1s)
        res["claves"] += claves_huesos(ob, a)
        asegurar_curvas(ob)
        if a.get("raiz"):
            res["claves"] += claves_objeto(ob, a["raiz"], False, a.get("raizCh"))
        pl = {}
        for h in a["huesos"]:
            for q in (h.get("placas") or []):
                f, dx, dy, dz = q[:4]
                if abs(dx) + abs(dy) + abs(dz) > 1e-6:
                    pl.setdefault(h["n"], {})[f] = (dx, dy, dz)
        ob["rivet_placas"] = json.dumps({n: {str(f): list(v) for f, v in t.items()} for n, t in pl.items()})
        if guardada:
            try:
                _pose_sin_clave(ob, guardada)
            except Exception as e:  # noqa: BLE001
                print("rivet: pose sin clave", e)
        # R15: "Pies fijos" de rivet = IK de piernas de Blender (el mismo botón en los dos)
        # (solo cuando lo cambias en rivet: si lo cambias aquí, se queda hasta que lo vuelvas a cambiar en rivet)
        if ob.get("rivet_ik_r15") and tiene_ik(ob) and d.get("piesFijos") is not None:
            pf = 1 if d["piesFijos"] else 0
            if ob.get("rivet_pies_rivet") != pf:
                ob["rivet_pies_rivet"] = pf
                _estado_ik_r15(ob, bool(pf))
        if ik_prendido(ob):
            fr, curv = set(), {}
            for h in a["huesos"]:
                for (f, c, ip, ea) in h["k"]:
                    fr.add(f)
                    curv.setdefault(f, (ip, ea))
            for (f, *_r) in (a.get("raiz") or []):
                fr.add(f)
            reales = set(fr)
            if fr:
                # la placa en cada frame (lineal): el IK entre dos placas no dobla la pata como las claves de
                # rivet (que van número por número); así la pata queda igual que en rivet en todos los frames
                fr |= set(range(int(min(fr)), int(max(fr)) + 1))
            try:
                pies_a_claves(ob, sorted(fr), curv, pl)
                # esos frames de en medio no son claves tuyas: al regresar a rivet no cuentan mientras no los toques (si
                # no, cualquier cambio aquí llenaba las piernas de rivet con una clave en cada frame)
                ob["rivet_pl_hz"] = json.dumps({_pie(n): {f: x for f, x in _valores_en(ob, _pie(n)).items() if int(f) not in reales}
                                                for n in placas_de(ob)})
            except Exception as e:  # noqa: BLE001
                print("rivet: pies", e)
        if vivo and d.get("rig") and not sin_rehacer:
            # así quedó con lo de rivet: lo que cambies aquí después de esto, rivet todavía no lo tiene
            try:
                from . import rig as _rig
                ob["rivet_firma_rivet"] = _rig.firma(ob)
            except Exception:  # noqa: BLE001
                pass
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
        accion_de_toma(o, toma, "%s · %s" % (toma, s["n"]), vivo)
        claves_objeto(o, s["k"], bool(s.get("cam")), s.get("ch"))
        if s.get("cam") and o.type == "CAMERA":
            cd = o.data
            for fc in _curvas_id(cd):
                fc.keyframe_points.clear()
            tipos = {}
            for (f, v, ip, ea) in s.get("fov", []):
                cd.angle_y = math.radians(v)
                cd.keyframe_insert("lens", frame=f)
                tipos[int(f)] = ip
            # el zoom cambia como en rivet (de golpe si allá es de golpe), no con la curva suave de Blender
            for fc in _curvas_id(cd):
                for kp in fc.keyframe_points:
                    ip = tipos.get(int(round(kp.co.x)))
                    if ip in ("CONSTANT", "LINEAR"):
                        kp.interpolation = ip
        res["sueltos"] += 1
    # lo que ya no viene en esta toma (p. ej. la pieza "Vista" de una cámara, de antes de que las cámaras
    # llegaran como cámaras): se esconde. Si no, la cámara queda metida dentro de esa caja y solo se ve gris.
    llegaron = {s["n"] for s in d.get("sueltos", [])}
    for o in list(col.objects):
        n = o.get("rivet_suelto")
        if n is not None and n not in llegaron and not o.hide_get():
            o.hide_set(True)
            o.hide_render = True
            res.setdefault("escondidos", []).append(o.name)
    poner_cortes(sc, d)
    # de qué place viene cada personaje (para crear tomas nuevas desde Blender en ese place)
    if d.get("lugar"):
        nombres = {a["nombre"] for a in d.get("actores", [])}
        for ob in bpy.data.objects:
            if ob.type == "ARMATURE" and ob.get("rivet_actor") in nombres:
                ob["rivet_lugar"] = str(d["lugar"])
                if d.get("lugarNombre"):
                    ob["rivet_lugar_nombre"] = str(d["lugarNombre"])
    sc.frame_set(f0)
    if res["nuevos"]:
        enfocar([bpy.data.objects.get(n) for n in res["nuevos"]])
    # la primera vez que llega esta toma a este archivo (en esta sesión de Blender), o al mandarla a mano
    if res["nuevos"] or not vivo:
        mostrar_todas_las_partes()
    mostrar_una_vez(toma)
    # si estabas en Pose/Edit Mode con ese rig y se rehízo, regresas a donde estabas
    for n, m in res.pop("volver_modo", []):
        o = bpy.data.objects.get(n)
        if o is not None:
            try:
                if bpy.context.object and bpy.context.object.mode != "OBJECT":
                    bpy.ops.object.mode_set(mode="OBJECT")
                for x in bpy.context.selected_objects:
                    x.select_set(False)
                bpy.context.view_layer.objects.active = o
                o.select_set(True)
                bpy.ops.object.mode_set(mode=m)
            except Exception as e:  # noqa: BLE001
                print("rivet: volver al modo", e)
    if vivo:
        # que tu Cmd+Z en Blender no se salte lo que llegó de rivet
        try:
            bpy.ops.ed.undo_push(message="rivet en vivo")
        except Exception:
            pass
    return res


# ---------------------------------------------------------------- personajes R6 con el rig R6 IK a mano
def fuente_de(actor):
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE" and ob.get("rivet_fuente") == actor:
            return ob
    return None


def _clave_quat(pb, q0):
    q = pb.rotation_quaternion.copy()
    if q0 is not None and q0.dot(q) < 0:
        q.negate()
        pb.rotation_quaternion = q
    return q


def recibir_r6(a, col, vivo, toma, res):
    """El personaje R6 en el rig R6 IK: las claves de rivet en un Armature escondido (la fuente) y, en cada frame
    con clave, los controles del rig acomodados para que el cuerpo quede igual que en rivet."""
    nombre = a["nombre"]
    rig = r6ik.rig_de(nombre)
    nuevo = rig is None
    if nuevo:
        modo_objeto()
        cr = coleccion("rivet R6 · " + nombre)
        rig = r6ik.traer_rig(a, cr)
        if rig is None:
            return False
        viejo = armadura_de(nombre)
        if viejo is not None and viejo != rig:
            viejo["rivet_actor"] = nombre + " (viejo)"
            viejo.hide_set(True)
            for o in viejo.children:
                o.hide_set(True)
        res["nuevos"].append(rig.name)
    else:
        res["emparejados"].append(rig.name)
    # si rivet manda lo mismo que ya tiene este rig (y no lo tocaste aquí), no se vuelve a resolver: al conectar,
    # o cuando en vivo cambias un personaje, los demás no tardan nada (no hay nada que guardar aparte: es igual)
    hd = huella_datos(a)
    ad0 = rig.animation_data
    if (not nuevo and (rig.get("rivet_r6_cabeza") or 0) >= r6ik.CABEZA_V and rig.get("rivet_toma") == toma and rig.get("rivet_huella_datos") == hd and ad0 and ad0.action
            and ad0.action.get("rivet_toma") == toma and rig.get("rivet_huella_accion") == huella_accion(rig)):
        res["igual"] = res.get("igual", 0) + 1
        return True
    rig["rivet_toma"] = toma
    # la fuente: el Armature de rivet, escondido
    fu = fuente_de(nombre)
    if fu is not None and any(h["n"] not in fu.data.bones for h in a["huesos"]):
        fu["rivet_fuente"] = nombre + " (viejo)"
        fu = None
    if fu is None:
        modo_objeto()
        fu = armar(a, coleccion("rivet datos"), fuente=True)
    fu.hide_set(True)
    fu.hide_select = True
    vl = bpy.context.view_layer
    if vl.objects.active in (None, fu):
        # que quede elegido el rig (sus claves se ven en la línea de tiempo), no la fuente escondida
        fu.select_set(False)
        vl.objects.active = rig
        rig.select_set(True)
    if fu.animation_data and fu.animation_data.action:
        limpiar_claves(fu)
    else:
        accion_nueva(fu, "datos · %s" % nombre)
    for pb in fu.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    if a.get("raiz0"):
        fu.matrix_world = de_roblox(a["raiz0"])
    claves_huesos(fu, a)
    if a.get("raiz"):
        claves_objeto(fu, a["raiz"], False, a.get("raizCh"))
    elif fu.animation_data and fu.animation_data.action:
        pass
    # qué frames lleva cada control, y su curva
    curva = {}
    fr = {p: set() for p in r6ik.PARTES}
    for h in a["huesos"]:
        if h["n"] in fr:
            # los frames que rivet horneó (no son claves de verdad): el rig se mueve solo entre las claves con su
            # IK; si se les pusiera clave a los controles, al regresar a rivet se llenaba la toma de claves
            hz = set(h.get("hz") or ())
            for (f, c, ip, ea) in h["k"]:
                if f in hz:
                    continue
                fr[h["n"]].add(f)
                curva[(h["n"], f)] = (ip, ea)
    fr_raiz = set()
    for (f, c, ip, ea) in (a.get("raiz") or []):
        fr_raiz.add(f)
        curva[("raiz", f)] = (ip, ea)
    for p in ("Left Leg", "Right Leg"):
        for f in fr["Torso"]:
            fr[p].add(f)
            curva.setdefault((p, f), curva[("Torso", f)])
    ctrl = {r6ik.MASTER: fr_raiz}
    for p in r6ik.PARTES:
        ctrl[r6ik.CTRL[p]] = fr[p]
    parte = {r6ik.MASTER: "raiz"}
    parte.update({r6ik.CTRL[p]: p for p in r6ik.PARTES})
    # la cadera movida (el muslo, UpperLeg) de rivet 0.505+: solo las piernas que la usan llevan claves del muslo
    caderas = {}
    for h in a["huesos"]:
        for q in (h.get("placas") or []):
            if len(q) >= 16 and abs(q[13]) + abs(q[14]) + abs(q[15]) > 1e-6:
                caderas[(h["n"], q[0])] = tuple(round(x, 5) for x in q[13:16])
    con_cadera = {p for (p, f) in caderas}
    for p in con_cadera:
        mu = r6ik.MUSLO.get(p)
        if mu and mu in rig.pose.bones:
            ctrl[mu] = fr[p]
            parte[mu] = p
    todos = sorted(set().union(*ctrl.values()))
    sc = bpy.context.scene
    # se resuelve sin acción (para que las claves viejas no estorben) y luego se ponen las claves
    ad = rig.animation_data or rig.animation_data_create()
    act = accion_de_toma(rig, toma, "%s · %s" % (toma, nombre), vivo)
    ad.action = None
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
        pb.rotation_mode = "QUATERNION"
    if (rig.get("rivet_r6_cabeza") or 0) < r6ik.CABEZA_V:
        # rigs traídos antes: la cabeza venía chueca (ver r6ik.enderezar_cabeza); se endereza en descanso
        bpy.context.view_layer.update()
        cc = r6ik.caja_de(a, "Head")
        r6ik.enderezar_cabeza(rig, cc.get("t") if cc else None)
    d = r6ik._datos(rig)
    valores = {}
    # lo que ya se acomodó en esta sesión: un frame donde rivet pone todo igual que la vez pasada no se vuelve
    # a acomodar (en vivo, al cambiar unas claves solo se resuelven los frames que cambiaron)
    clave_cache = (rig.name, rig.get("rivet_r6_off"))
    cache = _CACHE_R6.get(clave_cache)
    if cache is None:
        _CACHE_R6.clear()
        cache = _CACHE_R6.setdefault(clave_cache, {})
    # placas de los pies: en las claves donde el pie de rivet no alcanzaba su placa (colgaba arriba de ella),
    # el IKTarget va corrido eso, como en rivet (rivet lo manda en el espacio de la raíz, en Roblox)
    placas = {}
    # y cómo está girada cada placa (rivet 0.505+): el IKTarget gira igual y con él el polo de la rodilla
    giros_pl = {}
    for h in a["huesos"]:
        for q in (h.get("placas") or []):
            f, dx, dy, dz = q[:4]
            if abs(dx) + abs(dy) + abs(dz) > 1e-6:
                placas[(h["n"], f)] = (dx, dy, dz)
            if len(q) >= 13:
                giros_pl[(h["n"], f)] = tuple(round(x, 5) for x in q[4:13])
    for f in (todos or [sc.frame_current]):
        sc.frame_set(f)
        W, R = r6ik.partes_de_fuente(fu, d)
        corridas = tuple((p, placas[(p, f)]) for p in ("Left Leg", "Right Leg") if (p, f) in placas)
        giradas = tuple((p, giros_pl[(p, f)]) for p in ("Left Leg", "Right Leg") if (p, f) in giros_pl)
        movidas = tuple((p, caderas.get((p, f))) for p in sorted(con_cadera))
        firma = (_firma_pose(W, R), corridas, giradas, movidas)
        hecho = cache.get(firma)
        if hecho is None:
            # primero el muslo (la cadera movida): el IK de la pierna sale de ahí
            for p, c in movidas:
                r6ik.mover_cadera(rig, p, R, c)
            r6ik.acomodar(rig, W, R)
            for p, g9 in giradas:
                r6ik.girar_placa(rig, p, W, R, Matrix((g9[0:3], g9[3:6], g9[6:9])))
            for p, dlt in corridas:
                c = r6ik.CTRL.get(p)
                if c in rig.pose.bones:
                    bpy.context.view_layer.update()
                    pb = rig.pose.bones[c]
                    M = rig.matrix_world @ pb.matrix
                    M.translation = M.translation + R.to_3x3().normalized() @ (K @ Vector(dlt))
                    r6ik._poner_ctrl(rig, pb, M)
                    bpy.context.view_layer.update()
            hecho = {c: (rig.pose.bones[c].location.copy(), rig.pose.bones[c].rotation_quaternion.copy())
                     for c in ctrl if c in rig.pose.bones}
            cache[firma] = hecho
        for c, frs in ctrl.items():
            if f in frs and c in hecho:
                valores[(c, f)] = hecho[c]
    ad.action = act
    tabla = {}
    n = 0
    for c in ctrl:
        if c not in rig.pose.bones:
            continue
        pb = rig.pose.bones[c]
        q0 = None
        for f in sorted(ctrl[c]):
            if (c, f) not in valores:
                continue
            pb.location, pb.rotation_quaternion = valores[(c, f)]
            q0 = _clave_quat(pb, q0)
            pb.keyframe_insert("location", frame=f, group=c)
            pb.keyframe_insert("rotation_quaternion", frame=f, group=c)
            x = curva.get((parte[c], f), ("LINEAR", "AUTO"))
            for r in ("location", "rotation_quaternion"):
                tabla[('pose.bones["%s"].%s' % (c, r), f)] = x
            n += 1
    poner_curvas(rig, tabla)
    asegurar_curvas(rig)
    rig["rivet_huella_datos"] = hd
    rig["rivet_huella_accion"] = huella_accion(rig)
    res["claves"] += n
    return True


_CACHE_R6 = {}


def _firma_pose(W, R):
    """Dónde pone rivet cada parte y la raíz en un frame (redondeado): si es igual, el rig queda igual."""
    xs = []
    for p in sorted(W):
        for fila in W[p]:
            xs.extend(round(x, 4) for x in fila)
    for fila in R:
        xs.extend(round(x, 4) for x in fila)
    return tuple(xs)


def huella_datos(a):
    """Huella de lo que manda rivet de un personaje (sus claves y su raíz)."""
    h = hashlib.sha1()
    h.update(json.dumps([[x["n"], x["k"]] for x in a.get("huesos", [])], separators=(",", ":")).encode())
    h.update(json.dumps([a.get("raiz"), a.get("raiz0")], separators=(",", ":")).encode())
    return h.hexdigest()


def huella_accion(ob):
    """Huella de las claves que tiene ahorita (si las tocaste en Blender, cambia)."""
    h = hashlib.sha1()
    for fc in curvas_de(ob):
        n = len(fc.keyframe_points)
        v = array("f", [0.0]) * (2 * n)
        if n:
            fc.keyframe_points.foreach_get("co", v)
        h.update(fc.data_path.encode())
        h.update(str(fc.array_index).encode())
        h.update(v.tobytes())
    return h.hexdigest()


def traer_r6(rig, hornear=False, quitadas=False):
    """La acción del rig R6 IK como claves de rivet: en cada frame con clave de algún control, dónde quedó cada
    malla dice el giro de cada articulación."""
    fcs = curvas_de(rig)
    porParte, curva = {}, {}
    for fc in fcs:
        h = _hueso_de(fc.data_path)
        if h is None or not len(fc.keyframe_points):
            continue
        p = r6ik.control_a_parte(h)
        s_ = porParte.setdefault(p, set())
        for kp in fc.keyframe_points:
            f = int(round(kp.co.x))
            s_.add(f)
            c = curva_a_rivet(kp)
            if c[0] is None or (p, f) not in curva:
                curva[(p, f)] = c
    if not porParte:
        return _traer_vacio(rig, False, quitadas)
    for p in ("Left Leg", "Right Leg"):
        if "Torso" in porParte:
            porParte.setdefault(p, set()).update(porParte["Torso"])
            for f in porParte["Torso"]:
                curva.setdefault((p, f), curva.get(("Torso", f), ("Linear", "In")))
    for p, fr in porParte.items():
        fl = sorted(fr)
        extra = set()
        for i in range(len(fl) - 1):
            t, _ = curva.get((p, fl[i]), (None, None))
            if hornear or t is None:
                extra.update(range(fl[i] + 1, fl[i + 1]))
                curva[(p, fl[i])] = ("Linear", "In")
                for g in range(fl[i] + 1, fl[i + 1]):
                    curva[(p, g)] = ("Linear", "In")
        fr.update(extra)
    todos = sorted(set().union(*porParte.values()))
    sc = bpy.context.scene
    f0 = sc.frame_current
    salida = {p: [] for p in porParte}
    placas = {}
    for f in todos:
        sc.frame_set(f)
        R, B = r6ik.giros(rig)
        # placas de los pies: si el pie no alcanza su IKTarget (cuelga arriba de él), va cuánto le falta, en el
        # espacio de la raíz y en Roblox, para que en rivet la placa quede donde está en Blender
        for p in ("Left Leg", "Right Leg"):
            if f not in porParte.get(p, ()):
                continue
            dlt = _falta_placa(rig, p, R) or (0.0, 0.0, 0.0)
            g = r6ik.giro_placa(rig, p, R) or [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
            cad = r6ik.cadera_de(rig, p, R) or [0.0, 0.0, 0.0]
            placas.setdefault(p, []).append([f, dlt[0], dlt[1], dlt[2]] + [x for fila in g for x in fila] + cad)
        for p, fr in porParte.items():
            if f not in fr:
                continue
            m = R if p == "raiz" else B.get(p)
            if m is None:
                continue
            t, d_ = curva.get((p, f), ("Linear", "In"))
            salida[p].append([f, a_roblox(m), t or "Linear", d_ or "In"])
    sc.frame_set(f0)
    raiz = salida.pop("raiz", None)
    fu = fuente_de(rig.get("rivet_actor"))
    act = rig.animation_data.action if rig.animation_data else None
    q, qr = _quitadas(rig, salida, raiz)
    return {"quitadas": q, "quitadas_raiz": qr, "raiz": raiz, "armadura": rig.name, "actor": rig.get("rivet_actor") or rig.name,
            "accion": act.name if act else "", "fps": sc.render.fps, "inicio": todos[0], "fin": todos[-1],
            "huesos": {p: v for p, v in salida.items() if v}, "c1": c1_guardados(fu) if fu else {},
            "placas": placas}


def _falta_placa(rig, p, R):
    """Cuánto le falta al pie para llegar a su IKTarget (None si llega): de la punta de la espinilla a la placa."""
    esp = rig.pose.bones.get({"Left Leg": "LeftLowerLeg", "Right Leg": "RightLowerLeg"}[p])
    if esp is None:
        return None
    ik = next((c for c in esp.constraints if c.type == "IK" and c.subtarget), None)
    pl = rig.pose.bones.get(ik.subtarget) if ik else None
    if pl is None:
        return None
    Mw = rig.matrix_world
    dW = (Mw @ pl.head) - (Mw @ esp.tail)
    if dW.length < 0.08:  # (el IK de Blender deja ~0.05 aunque sí alcance)
        return None
    d = K @ (R.to_3x3().normalized().inverted() @ dW)
    return (d.x, d.y, d.z)


# ---------------------------------------------------------------- de regreso a rivet
def _hueso_de(data_path):
    if not data_path.startswith('pose.bones["'):
        return None
    return data_path[len('pose.bones["'):].split('"]', 1)[0]


def crc_huesos(ob):
    """Una huella por hueso de sus claves (y «» para lo que no es de un hueso: la raíz y lo demás)."""
    import zlib
    d = {}
    for fc in curvas_de(ob):
        h = _hueso_de(fc.data_path) or ""
        c = zlib.crc32(("%s %d" % (fc.data_path, fc.array_index)).encode(), d.get(h, 0))
        for kp in fc.keyframe_points:
            c = zlib.crc32(("%.3f %.5f %s %s" % (kp.co.x, kp.co.y, kp.interpolation, kp.easing)).encode(), c)
        d[h] = c
    return d


# lo que rivet tiene de cada personaje: {nombre del objeto: {"crc": por hueso, "fr": {hueso: frames con clave}}}. También
# va guardado en el objeto (para otra sesión), pero aquí manda esto: Ctrl+Z en Blender regresa también lo guardado en
# el objeto, y entonces parecía que no habías cambiado nada (rivet se quedaba con las claves que deshiciste)
_SINC = {}


@bpy.app.handlers.persistent
def olvidar_sinc(*_a):
    """Se abrió otro archivo: lo que se sabía era del de antes."""
    _SINC.clear()


def _sinc(ob, cual):
    m = _SINC.get(ob.name)
    if m is not None and cual in m:
        return m[cual]
    try:
        x = json.loads(ob.get("rivet_%s_huesos" % cual) or "")
    except ValueError:
        return None
    return x if isinstance(x, dict) else None


def _poner_sinc(ob, cual, x):
    _SINC.setdefault(ob.name, {})[cual] = x
    ob["rivet_%s_huesos" % cual] = json.dumps(x)


def anotar_huesos(solo=None):
    """Lo que hay ahora en cada personaje (o solo en ese objeto) ya lo tiene rivet: se anota la huella de cada hueso. Al
    traer, rivet sabe qué huesos cambiaste aquí desde entonces (si en rivet cambiaste otros, no se los pisa)."""
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE" and ob.get("rivet_actor") and (solo is None or ob.name == solo):
            try:
                _poner_sinc(ob, "crc", crc_huesos(ob))
            except Exception as e:  # noqa: BLE001
                print("rivet: huella por hueso", e)


def anotar_toma(d):
    """Los frames con clave que rivet acaba de mandar (sin los horneados): así se sabe cuáles borras aquí después."""
    for a in d.get("actores", []):
        ob = r6ik.rig_de(a.get("nombre")) or armadura_de(a.get("nombre"))
        if ob is None:
            continue
        fr = {}
        for h in a.get("huesos", []):
            hz = set(h.get("hz") or ())
            fs = sorted({int(round(k[0])) for k in h.get("k") or [] if k[0] not in hz})
            if fs:
                fr[h["n"]] = fs
        if a.get("raiz"):
            fr[""] = sorted({int(round(k[0])) for k in a["raiz"]})
        _poner_sinc(ob, "fr", fr)
        _SINC[ob.name].pop("previo", None)


def anotar_traido(r, rev=None):
    """rivet ya tiene lo que se llevó de este personaje (rev = la huella que lleva; lo de antes se guarda por si no llegó)."""
    ob = bpy.data.objects.get(r.get("armadura") or "")
    if ob is not None:
        fr = {h: [k[0] for k in ks] for h, ks in (r.get("huesos") or {}).items() if ks}
        if r.get("raiz"):
            fr[""] = [k[0] for k in r["raiz"]]
        previo = _sinc(ob, "fr") or {}
        _poner_sinc(ob, "fr", fr)
        _SINC[ob.name]["previo"] = (str(rev), previo)


def no_llego(nombre, tengo):
    """rivet dice con qué huella se quedó de este personaje. Si no es la última que se le dio (la respuesta se perdió en
    el camino), se vuelve a contar desde lo de antes: si no, las claves borradas en esa vuelta nunca se quitaban allá."""
    ob = armadura_de(nombre) if nombre else None
    m = _SINC.get(ob.name) if ob is not None else None
    if not m or "previo" not in m or m["previo"][0] == str(tengo):
        return
    fr = dict(_sinc(ob, "fr") or {})
    for h, fs in m["previo"][1].items():
        fr[h] = sorted(set(fs) | set(fr.get(h) or ()))
    _poner_sinc(ob, "fr", fr)


def _quitadas(ob, huesos, raiz):
    """Las claves que rivet tiene y aquí ya no están (las borraste o las deshiciste): ({hueso: frames}, frames de la raíz)."""
    antes = _sinc(ob, "fr") or {}
    r6 = r6ik.es_rig(ob)
    q = {}
    for h, fs in antes.items():
        # (el rig R6 IK solo tiene las seis partes: la espada, la cola… no están aquí, nadie las borró)
        if h == "" or h not in (r6ik.PARTES if r6 else ob.pose.bones):
            continue
        falta = sorted(set(fs) - {k[0] for k in huesos.get(h) or ()})
        if falta:
            q[h] = falta
    return q, sorted(set(antes.get("") or ()) - {k[0] for k in raiz or ()})


def _traer_vacio(ob, propia, quitadas):
    """El personaje no tiene ninguna clave. Si rivet sí tiene, se le dice cuáles quitar."""
    q, qr = _quitadas(ob, {}, None)
    if not quitadas or not (q or qr):
        raise ValueError("sin_animacion")
    sc = bpy.context.scene
    r6 = r6ik.es_rig(ob)
    fu = fuente_de(ob.get("rivet_actor")) if r6 else ob
    act = ob.animation_data.action if ob.animation_data else None
    return {"raiz": None, "armadura": ob.name, "actor": ob.get("rivet_actor") or ob.name, "accion": act.name if act else "",
            "fps": sc.render.fps, "inicio": 0, "fin": 0, "huesos": {}, "c1": c1_guardados(fu) if fu else {}, "placas": {},
            "ids": {} if r6 else ids_de(ob), "actor_id": ob.get("rivet_actor_id"), "cambiados": None, "propia": bool(propia),
            "quitadas": q, "quitadas_raiz": qr}


def huesos_cambiados(ob):
    """Los huesos que cambiaste aquí desde que rivet los tiene; None si no se sabe (o cambió algo que no es de un
    hueso, como un control o la raíz: entonces cuenta todo como cambiado)."""
    antes = _sinc(ob, "crc")
    if antes is None:
        return None
    ahora = crc_huesos(ob)
    cambiados = []
    for h in set(antes) | set(ahora):
        if antes.get(h) != ahora.get(h):
            if h == "" or h not in ob.pose.bones or es_control(h) or h == MAESTRO:
                return None
            cambiados.append(h)
    return cambiados


def traer(nombre=None, hornear=False, propia=False, quitadas=False):
    """La acción de un Armature como claves de rivet. nombre = el personaje de rivet (o el del objeto).
    propia=True (rivet 0.773+): cada clave es la pose propia del hueso, sin lo que le suman los comportamientos de rivet
    (mirar, recetas, IK...): rivet los calcula encima, y con ellos puestos los sumaba dos veces.
    quitadas=True (rivet 0.864+): sin ninguna clave no es un error; se dice cuáles borraste para que rivet las quite."""
    ob = armadura_de(nombre) if nombre else None
    if ob is None and nombre:
        x = bpy.data.objects.get(nombre)
        ob = x if x and x.type == "ARMATURE" else None
    if ob is None:
        x = bpy.context.view_layer.objects.active
        ob = x if x and x.type == "ARMATURE" else None
    if ob is None:
        raise ValueError("no_armadura")
    if r6ik.es_rig(ob):
        return traer_r6(ob, hornear, quitadas)
    fcs = curvas_de(ob)
    if not fcs:
        return _traer_vacio(ob, propia, quitadas)
    # frames con clave de cada hueso, y cómo es la curva que sale de cada una
    porHueso = {}
    curva = {}
    RAIZ = "\x00raiz"
    for fc in fcs:
        h = _hueso_de(fc.data_path)
        if h is None and fc.data_path in ("location", "rotation_quaternion", "rotation_euler"):
            h = RAIZ
        if h == MAESTRO:
            h = RAIZ  # el círculo maestro mueve la raíz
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
        return _traer_vacio(ob, propia, quitadas)
    # los frames de en medio de las placas de los pies, puestos al mandar y que no tocaste: no son claves
    try:
        plhz = json.loads(ob.get("rivet_pl_hz") or "{}")
    except ValueError:
        plhz = {}
    for h, fs in plhz.items():
        if h in porHueso and fs:
            ahora = _valores_en(ob, h)
            porHueso[h] -= {int(f) for f, x in fs.items() if ahora.get(f) == x}
            if not porHueso[h]:
                del porHueso[h]
    if not porHueso:
        return _traer_vacio(ob, propia, quitadas)
    # frames que rivet horneó al mandar (no son claves de verdad): si en ese frame solo hay claves horneadas,
    # no regresa a rivet como clave (los ayudantes del IK tampoco)
    try:
        hzmap = {k: set(v) for k, v in json.loads(ob.get("rivet_hz") or "{}").items()}
    except ValueError:
        hzmap = {}
    if hzmap:
        reales = {h: fr for h, fr in porHueso.items() if h == RAIZ or not h.startswith("rivet ")}
        todos_f = set().union(*reales.values()) if reales else set()
        horneados = set()
        for f in todos_f:
            if all(f in hzmap.get(h, ()) for h, fr in reales.items() if f in fr):
                horneados.add(f)
        if horneados:
            for h in list(porHueso):
                porHueso[h] -= horneados
                if not porHueso[h]:
                    del porHueso[h]
            if not porHueso:
                return _traer_vacio(ob, propia, quitadas)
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
    if ik_prendido(ob):
        # las piernas se mueven con el IK (sin claves propias): se hornean en cada frame con clave de lo que sea
        # solo en los frames donde algo mueve la pierna: su clave, la placa del pie, la raíz o sus papás
        # (antes se horneaba en todos los frames: una clave en el brazo ponía claves en las piernas)
        mueve = {RAIZ}
        piernas = piernas_de(ob)
        for n in piernas:
            mueve.add(n)
            hb = ob.data.bones[n].parent
            while hb is not None:
                mueve.add(hb.name)
                hb = hb.parent
        for n in placas_de(ob):
            mueve.add(_pie(n))
        fr_p = set()
        for h, fr in porHueso.items():
            if h in mueve:
                fr_p |= fr
        for n in piernas:
            porHueso[n] = set(fr_p)
        for f in sorted(fr_p):
            if any((n, f) not in curva for n in piernas):
                c = next((curva[(h, f)] for h in list(porHueso) if (h, f) in curva and h not in piernas), ("Linear", "In"))
                for n in piernas:
                    curva[(n, f)] = c
    # los controles del addon no van a rivet
    for h in [h for h in porHueso if h != RAIZ and es_control(h)]:
        porHueso.pop(h)
    salida = {h: [] for h in porHueso}
    placas = {}
    r15 = bool(ob.get("rivet_ik_r15")) and ik_prendido(ob)
    # (sin tus restricciones que rivet ya hace: rivet las pone otra vez encima de las claves)
    _sin_las_tuyas(ob, lambda: _leer_claves(ob, sc, todos, r15, porHueso, placas, curva, salida, RAIZ), propia)
    sc.frame_set(f0)
    raiz = salida.pop(RAIZ, None)
    act = ob.animation_data.action
    # lo que cambiaste aquí desde la última vez (se anota como ya entregado hasta que rivet se lo lleva: ver /traer)
    cambiados = huesos_cambiados(ob)
    q, qr = _quitadas(ob, salida, raiz)
    return {"quitadas": q, "quitadas_raiz": qr, "raiz": raiz, "armadura": ob.name, "actor": ob.get("rivet_actor") or ob.name, "accion": act.name if act else "",
            "fps": sc.render.fps, "inicio": a, "fin": b, "huesos": salida, "c1": c1_guardados(ob), "placas": placas,
            "ids": ids_de(ob), "actor_id": ob.get("rivet_actor_id"), "cambiados": cambiados, "propia": bool(propia)}


# ---------------------------------------------------------------- en vivo: la pose y el frame de ahorita
def pose_ahora(propia=False):
    """La pose que se ve ahorita en cada Armature emparejado (aunque no tenga clave) y el frame actual.
    propia=True (rivet 0.761+, en una toma): la pose propia de cada hueso, sin lo que le suman las recetas y demás
    comportamientos (rivet los calcula encima; con ellos puestos, los sumaba otra vez)."""
    sc = bpy.context.scene
    actores = []
    for ob in bpy.data.objects:
        if ob.type != "ARMATURE" or not ob.get("rivet_actor"):
            continue
        if r6ik.es_rig(ob):
            R, B = r6ik.giros(ob)
            fu = fuente_de(ob.get("rivet_actor"))
            # las placas (IKTarget) de ahorita, como en las claves: cuánto le falta al pie, su giro y la cadera. Así,
            # mientras mueves el IKTarget aquí, la placa de rivet va con él
            placas = {}
            for p in ("Left Leg", "Right Leg"):
                try:
                    dlt = _falta_placa(ob, p, R) or (0.0, 0.0, 0.0)
                    g = r6ik.giro_placa(ob, p, R) or [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
                    cad = r6ik.cadera_de(ob, p, R) or [0.0, 0.0, 0.0]
                    placas[p] = [round(x, 4) for x in list(dlt) + [x for fila in g for x in fila] + list(cad)]
                except Exception:  # noqa: BLE001
                    pass
            actores.append({"actor": ob.get("rivet_actor"), "raiz": a_roblox(R),
                            "huesos": {n: a_roblox(m) for n, m in B.items()}, "c1": c1_guardados(fu) if fu else {},
                            "placas": placas})
            continue
        E = ejes(ob)
        huesos = _sin_las_tuyas(ob, lambda: {pb.name: a_roblox(a_rivet(E, pb.name, matriz_hueso(ob, pb))) for pb in ob.pose.bones
                                             if not es_control(pb.name)}, propia)
        if propia:
            # las piezas que una placa, un IK o una curva mueven del todo: lo suyo no se ve aquí, no se manda
            from . import jalar
            for n in jalar.mandados(ob):
                huesos.pop(n, None)
        actores.append({"actor": ob.get("rivet_actor"), "raiz": a_roblox(matriz_raiz(ob)), "huesos": huesos,
                        "propia": bool(propia),
                        "c1": c1_guardados(ob), "placas": placas_r15_ahora(ob),
                        "ids": ids_de(ob), "actor_id": ob.get("rivet_actor_id")})
    return {"frame": sc.frame_current, "fps": sc.render.fps, "actores": actores}


# Restricciones tuyas que rivet ya hace solo (le llegan como comportamientos): la pose que se le manda va sin ellas.
# Si no, rivet las pondría dos veces, y al quitarlas aquí la pose doblada se quedaba en rivet y regresaba a Blender.
_LAS_HACE_RIVET = {"COPY_ROTATION", "IK", "DAMPED_TRACK", "TRACK_TO", "LOCKED_TRACK", "STRETCH_TO", "COPY_LOCATION",
                   "SPLINE_IK"}


def _sin_las_tuyas(ob, leer, propia=False):
    """propia=True: también sin los comportamientos de rivet (recetas, IK, curva…); se quedan los topes."""
    ks = [c for pb in ob.pose.bones for c in pb.constraints
          if not c.mute and c.name != "TempConstraint" and ((c.type in _LAS_HACE_RIVET and not c.name.startswith("rivet"))
                             or (propia and c.name.startswith("rivet comp")
                                 and not c.name.startswith(("rivet comp deslizador", "rivet comp movimiento"))))]
    if not ks:
        return leer()
    for c in ks:
        c.mute = True
    bpy.context.view_layer.update()
    try:
        return leer()
    finally:
        for c in ks:
            c.mute = False
        bpy.context.view_layer.update()


def _base_de(c, c1_nuevo, c1_guardado):
    """Un giro que manda rivet, pasado al descanso con que se armó el Armature (como claves_huesos)."""
    if c1_nuevo and c1_guardado and any(abs(x - y) > 1e-5 for x, y in zip(c1_guardado, c1_nuevo)):
        c = lista_cf(cf(c) @ cf(c1_nuevo).inverted() @ cf(c1_guardado))
    return de_roblox(c)


def ver_pose(d):
    """La pose que se ve ahorita en rivet, puesta tal cual (sin claves): así lo que mueves allá se ve aquí al
    momento. Cuando sueltas, rivet manda las claves."""
    puestos = 0
    for a in d.get("actores", []):
        nombre = a.get("actor")
        huesos = a.get("huesos") or {}
        c1n = a.get("c1") or {}
        rig = r6ik.rig_de(nombre)
        if rig is not None:
            fu = fuente_de(nombre)
            c1g = c1_guardados(fu) if fu else {}
            bases = {n: _base_de(v, c1n.get(n), c1g.get(n)) for n, v in huesos.items()}
            R = de_roblox(a["raiz"]) if a.get("raiz") else de_roblox(r6ik._datos(rig)["raiz0"])
            W = r6ik.partes_de_bases(rig, bases, R)
            # placas de los pies (rivet 0.505+): mientras mueves la placa en rivet, el IKTarget va con ella, igual
            # que en las claves (antes se quedaba en el pie y, con la pierna estirada, ni se movía)
            pls = a.get("placas") if isinstance(a.get("placas"), dict) else {}
            for p, q in pls.items():
                if isinstance(q, list) and len(q) >= 15:
                    r6ik.mover_cadera(rig, p, R, q[12:15])
            r6ik.acomodar(rig, W, R)
            for p, q in pls.items():
                if not (isinstance(q, list) and len(q) >= 15):
                    continue
                r6ik.girar_placa(rig, p, W, R, Matrix((q[3:6], q[6:9], q[9:12])))
                if abs(q[0]) + abs(q[1]) + abs(q[2]) > 1e-6:
                    c = r6ik.CTRL.get(p)
                    if c in rig.pose.bones:
                        bpy.context.view_layer.update()
                        pb = rig.pose.bones[c]
                        M = rig.matrix_world @ pb.matrix
                        M.translation = M.translation + R.to_3x3().normalized() @ (K @ Vector(q[0:3]))
                        r6ik._poner_ctrl(rig, pb, M)
                        bpy.context.view_layer.update()
            puestos += 1
            continue
        ob = armadura_de(nombre)
        if ob is None:
            continue
        c1g = c1_guardados(ob)
        if c1n and str(bpy.context.scene.get("rivet_toma_vivo") or "").startswith("rig · "):
            # el rig del taller de rivet: este Armature es ese rig, y su descanso es el de rivet de ahorita (si moviste
            # un hueso aquí y rivet ya lo tomó, el guardado era el de antes y la pose llegaba torcida)
            c1g.update(c1n)
            ob["rivet_c1"] = json.dumps(c1g)
        E = ejes(ob)
        for n, v in huesos.items():
            pb = ob.pose.bones.get(n)
            if pb is None:
                continue
            m = a_blender(E, n, _base_de(v, c1n.get(n), c1g.get(n)))
            pb.location = m.translation
            if pb.rotation_mode in _EULER:
                # el hueso gira en Euler (tú lo pusiste así): se queda en Euler
                pb.rotation_euler = m.to_quaternion().to_euler(pb.rotation_mode, pb.rotation_euler)
            else:
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = m.to_quaternion()
        if a.get("raiz") and MAESTRO not in ob.pose.bones:
            poner_mundo(ob, de_roblox(a["raiz"]))
        try:
            # (las placas van a donde queda el pie con la pose de rivet, sin tus restricciones que rivet ya hace:
            # con un Spline IK puesto, la placa se iba a donde la curva doblaba el pie y la pierna se quedaba así)
            pl = a.get("placas") if isinstance(a.get("placas"), dict) else {}
            _sin_las_tuyas(ob, lambda ob=ob, pl=pl: placas_r15_de_pose(ob, pl))
        except Exception as e:  # noqa: BLE001
            print("rivet: placas en vivo", e)
        puestos += 1
    bpy.context.view_layer.update()
    return {"puestos": puestos}


def enfocar(obs):
    """Pone la vista 3D mirando a lo que llegó (sin cambiar lo que tienes elegido)."""
    pts = [o.matrix_world.translation for o in obs if o is not None]
    if not pts:
        return
    c = sum(pts, Vector()) / len(pts)
    try:
        for w in bpy.context.window_manager.windows:
            for ar in w.screen.areas:
                if ar.type == "VIEW_3D":
                    r3 = ar.spaces.active.region_3d
                    r3.view_location = c + Vector((0, 0, 1.5))
                    r3.view_distance = 9 + 3 * (len(pts) - 1)
                    sh = ar.spaces.active.shading
                    if any(r6ik.es_rig(o) for o in obs if o is not None) and sh.type == "SOLID":
                        # el rig R6 trae su textura (R61Tex): que se vea sin tener que cambiar la vista
                        sh.color_type = "TEXTURE"
                    ar.tag_redraw()
    except Exception:  # noqa: BLE001 — en segundo plano no hay vista
        pass


def poner_cortes(sc, d):
    """Los cortes de rivet = marcadores de cámara de Blender (en ese frame se cambia a esa cámara)."""
    cortes = d.get("cortes")
    activa = d.get("camaraActiva")
    if cortes is None and not activa:
        return
    for mk in list(sc.timeline_markers):
        if mk.name.startswith("rivet ") and mk.camera is not None:
            sc.timeline_markers.remove(mk)
    primera = None
    for (f, n) in sorted(cortes or [], key=lambda x: x[0]):
        cam = bpy.data.objects.get("rivet " + str(n))
        if cam is not None and cam.type == "CAMERA":
            mk = sc.timeline_markers.new("rivet " + str(n), frame=int(f))
            mk.camera = cam
            primera = primera or cam
    cam = primera or bpy.data.objects.get("rivet " + str(activa or ""))
    if cam is not None and cam.type == "CAMERA":
        sc.camera = cam


_MOSTRADAS = set()


def mostrar_una_vez(toma):
    """La primera vez (en esta sesión de Blender) que llega o se abre en vivo esta toma en este archivo."""
    ya = (bpy.data.filepath, toma)
    if ya not in _MOSTRADAS:
        mostrar_todas_las_partes()
        try:
            from . import r6ik
            if r6ik.enderezar_existentes():
                print("rivet: cabeza del rig R6 centrada y a su tamaño")
        except Exception as e:  # noqa: BLE001
            print("rivet: enderezar cabeza", e)
        _MOSTRADAS.add(ya)


def mostrar_todas_las_partes():
    """Como en rivet: la línea de tiempo enseña todas las partes, no solo lo que tienes seleccionado.
    Solo cuando llega una toma (si lo vuelves a prender en medio, se respeta)."""
    try:
        # la línea de tiempo (Timeline) de Blender 5 usa un ajuste de la escena, no el del editor
        sc = bpy.context.scene
        if getattr(sc, "show_keys_from_selected_only", False):
            sc.show_keys_from_selected_only = False
    except Exception:  # noqa: BLE001
        pass
    try:
        for w in bpy.context.window_manager.windows:
            for ar in w.screen.areas:
                if ar.type in ("DOPESHEET_EDITOR", "GRAPH_EDITOR"):
                    ds = getattr(ar.spaces.active, "dopesheet", None)
                    if ds is not None and ds.show_only_selected:
                        ds.show_only_selected = False
                        ar.tag_redraw()
    except Exception:  # noqa: BLE001 — en segundo plano no hay ventanas
        pass


def ir_a_frame(f):
    sc = bpy.context.scene
    f = int(f)
    if sc.frame_current != f:
        sc.frame_set(f)
    return sc.frame_current
