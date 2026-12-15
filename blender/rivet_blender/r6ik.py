# rivet · personajes R6 con el rig R6 IK hecho a mano (R6IKFIX.blend).
# Si rivet manda un personaje R6 y encuentras ese archivo, en vez del rig armado por el addon se trae una copia
# de ese rig (sus mallas, el círculo MasterControl, las piernas con IK y rodilla) y se mueve con sus controles.
#
# Cómo se pasa la animación (de ida y de regreso) sin adivinar nada del rig:
#   · el Armature de rivet ("fuente") se arma escondido como siempre, con las claves tal cual llegaron;
#   · en cada frame con clave se mira dónde queda cada parte (Torso, Head, brazos, piernas) según rivet, y se
#     acomoda el control del rig hasta que su malla quede en el mismo lugar (con su IK y restricciones encima);
#   · de regreso, se mira dónde quedó cada malla del rig y se saca el giro de cada articulación de Roblox.
import os
import json
import bpy
from mathutils import Matrix, Vector
from .conversion import K, de_roblox, a_roblox

PARTES = ("Torso", "Head", "Left Arm", "Right Arm", "Left Leg", "Right Leg")
CTRL = {"Torso": "Torso", "Head": "Head", "Left Arm": "LeftUpperArm", "Right Arm": "RightUpperArm",
        "Left Leg": "LeftLeg-IKTarget", "Right Leg": "RightLeg-IKTarget"}
MASTER = "MasterControl"
OBJETOS = ("Armature", "__Rig", "__RigMeta") + PARTES
TAM = {"Torso": (2, 2, 1), "Head": (2, 1, 1), "Left Arm": (1, 2, 1), "Right Arm": (1, 2, 1),
       "Left Leg": (1, 2, 1), "Right Leg": (1, 2, 1)}
H_RIG = Matrix.Translation((0, 0, 3)) @ Matrix.Rotation(3.141592653589793, 4, "Z")  # su HumanoidRootPart
NOMBRE = "R6IKFIX.blend"
# dónde va cada parte en un R6 de Roblox (respecto al HumanoidRootPart), como en el rig a mano
STD = {"Torso": (0, 0, 0), "Head": (0, 1.5, 0), "Left Arm": (-1.5, 0, 0), "Right Arm": (1.5, 0, 0),
       "Left Leg": (-0.5, -2, 0), "Right Leg": (0.5, -2, 0)}

_cache = {"ruta": None, "buscada": False}


def ruta_rig():
    """El archivo del rig: el de las preferencias del addon, o se busca en Descargas, Documentos y Escritorio."""
    try:
        pref = bpy.context.preferences.addons[__package__].preferences.rig_r6
        if pref and os.path.isfile(bpy.path.abspath(pref)):
            return bpy.path.abspath(pref)
    except (KeyError, AttributeError):
        pass
    if _cache["buscada"]:
        return _cache["ruta"]
    _cache["buscada"] = True
    casa = os.path.expanduser("~")
    for base in ("Documents/rivet", "Downloads", "Documents", "Desktop"):
        raiz = os.path.join(casa, base)
        if not os.path.isdir(raiz):
            continue
        prof0 = raiz.count(os.sep)
        for d, subs, archivos in os.walk(raiz):
            if NOMBRE in archivos:
                _cache["ruta"] = os.path.join(d, NOMBRE)
                return _cache["ruta"]
            if d.count(os.sep) - prof0 >= 2:
                subs[:] = []
            else:
                subs[:] = [s for s in subs if not s.startswith(".")]
    return None


def es_r6(a):
    """Un personaje R6 de Roblox: sus seis partes con las medidas de siempre."""
    nombres = {h["n"] for h in a.get("huesos", [])}
    if not all(p in nombres for p in PARTES if p != "Torso") or "Torso" not in nombres:
        return False
    for p in PARTES:
        c = caja_de(a, p)
        if c is None:
            return False
        t = sorted(c["t"])
        if p == "Head":
            continue  # la cabeza puede ser de otro tamaño (malla especial)
        # con margen: una parte escalada un poco (en rivet) sigue siendo R6; el rig la enseña de su tamaño
        if any(abs(x - y) > 0.3 * y for x, y in zip(t, sorted(TAM[p]))):
            return False
    return True


def caja_de(a, parte):
    mejor = None
    for c in a.get("cajas", []):
        if c["hueso"] != parte:
            continue
        if c.get("n") == parte:
            return c
        if mejor is None or c["t"][0] * c["t"][1] * c["t"][2] > mejor["t"][0] * mejor["t"][1] * mejor["t"][2]:
            mejor = c
    return mejor


def rig_de(actor):
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE" and ob.get("rivet_actor") == actor and ob.get("rivet_r6"):
            return ob
    return None


def es_rig(ob):
    return ob is not None and ob.type == "ARMATURE" and bool(ob.get("rivet_r6"))


def _mallas(rig):
    return {p: bpy.data.objects.get(n) for p, n in json.loads(rig["rivet_r6_mallas"]).items()}


def _datos(rig):
    return json.loads(rig["rivet_r6_datos"])


def traer_rig(a, col):
    """Trae una copia del rig R6 IK para este personaje y la pone donde está en rivet."""
    ruta = ruta_rig()
    if not ruta:
        return None
    with bpy.data.libraries.load(ruta, link=False) as (src, dst):
        dst.objects = [n for n in OBJETOS if n in src.objects]
    obs = {n: o for n, o in zip([n for n in OBJETOS], dst.objects) if o is not None}
    if "Armature" not in obs or any(p not in obs for p in PARTES):
        for o in dst.objects:
            if o:
                bpy.data.objects.remove(o)
        return None
    for o in obs.values():
        col.objects.link(o)
    rig = obs["Armature"]
    rig.name = a["nombre"]
    for n in ("__Rig", "__RigMeta"):
        if n in obs:
            obs[n].hide_set(True)
            obs[n].hide_select = True
    for p in PARTES:
        obs[p].hide_select = True  # en la vista se agarran los controles, no el cuerpo
        obs[p].name = "%s · %s" % (a["nombre"], p)
    rig.show_in_front = False
    # descanso: sin acción y sin pose
    for o in (rig, obs.get("__Rig")):
        if o is None:
            continue
        if o.animation_data:
            o.animation_data.action = None
        for pb in o.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
    # a su lugar: el Torso del rig encima del Torso de rivet
    wt0 = de_roblox(caja_de(a, "Torso")["cf"])
    lugar = wt0 @ H_RIG.inverted()
    rig.matrix_world = lugar @ rig.matrix_basis  # (matrix_world aún no está al día recién traído)
    bpy.context.view_layer.update()
    # cada malla y su parte de rivet (en descanso), y lo que rivet necesita para sacar los giros de regreso
    off, lig = {}, {}
    for p in PARTES:
        # la parte como en un R6 en descanso (si en rivet venía movida, el rig la enseña movida)
        wp = lugar @ H_RIG @ de_roblox([STD[p][0], STD[p][1], STD[p][2], 1, 0, 0, 0, 1, 0, 0, 0, 1])
        off[p] = [list(r) for r in (obs[p].matrix_world.inverted() @ wp)]
        # el control, visto desde su parte (en descanso): de aquí sale el primer intento al acomodarlo
        pb = rig.pose.bones.get(CTRL[p])
        if pb is not None:
            lig[p] = [list(r) for r in (wp.inverted() @ rig.matrix_world @ pb.bone.matrix_local)]
    rig["rivet_r6_lig"] = json.dumps(lig)
    rig["rivet_actor"] = a["nombre"]
    rig["rivet_r6"] = 1
    rig["rivet_r6_mallas"] = json.dumps({p: obs[p].name for p in PARTES})
    rig["rivet_r6_off"] = json.dumps(off)
    rig["rivet_r6_datos"] = json.dumps({
        "raiz0": a.get("raiz0") or caja_de(a, "Torso")["cf"],
        "huesos": {h["n"]: {"papa": h.get("papa"), "B": h["B"]} for h in a["huesos"]},
        "cajas": {p: caja_de(a, p)["cf"] for p in PARTES}})
    rig["rivet_r6_base"] = [list(r) for r in rig.matrix_world]
    cc = caja_de(a, "Head")
    if cc and cc.get("t"):
        rig["rivet_r6_cab_t"] = [float(x) for x in cc["t"]]
    bpy.context.view_layer.update()
    enderezar_cabeza(rig)
    return rig


def _mover_mundo(ob, D):
    """Mueve el objeto D (en el mundo). La malla va pegada al hueso con restricciones (no con padre): se cambia su
    matrix_basis, que es lo que queda debajo de ellas."""
    Mc = ob.matrix_world.copy()
    ob.matrix_basis = ob.matrix_basis @ (Mc.inverted() @ D @ Mc)
    bpy.context.view_layer.update()


CABEZA_V = 3  # 1: solo se enderezaba el giro; 2: además centrada encima del torso; 3: y del tamaño de la de rivet


def enderezar_existentes():
    """Los rigs R6 que ya estaban en este archivo (de antes de la cabeza centrada y de su tamaño): se arreglan al
    abrir la toma en vivo, aunque rivet no mande nada (si rivet trae de Blender, la toma no llega). En descanso, como
    al recibirla; la pose y la animación se quedan igual."""
    hechos = 0
    for rig in [o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("rivet_r6_off")]:
        if (rig.get("rivet_r6_cabeza") or 0) >= CABEZA_V:
            continue
        pose = {pb.name: (pb.matrix_basis.copy(), pb.rotation_mode) for pb in rig.pose.bones}
        ad = rig.animation_data
        accion = ad.action if ad else None
        try:
            if ad:
                ad.action = None
            for pb in rig.pose.bones:
                pb.matrix_basis = Matrix.Identity(4)
            bpy.context.view_layer.update()
            if enderezar_cabeza(rig, rig.get("rivet_r6_cab_t") or [1.25, 1.25, 1.25]):
                hechos += 1
        finally:
            if ad:
                ad.action = accion
            for pb in rig.pose.bones:
                if pb.name in pose:
                    pb.rotation_mode = pose[pb.name][1]
                    pb.matrix_basis = pose[pb.name][0]
            bpy.context.view_layer.update()
    return hechos


def enderezar_cabeza(rig, tam=None):
    """La malla de la cabeza del rig R6 IK viene girada y movida en el archivo del rig (quedó así guardada): en
    descanso se ve volteando hacia arriba y un poco de lado. Con el rig en descanso, se endereza igual que el torso
    y se pone centrada encima de él (como un R6 de Roblox: 1.5 arriba del centro del torso), y se vuelve a medir su
    relación con la parte de rivet. tam: lo que mide la cabeza en rivet (1.25 en un R6 normal; otra si el
    personaje trae otra cabeza): la malla se agranda o achica a esa medida. Se hace una sola vez por rig."""
    if (rig.get("rivet_r6_cabeza") or 0) >= CABEZA_V:
        return False
    mallas = _mallas(rig)
    cab, tor = mallas.get("Head"), mallas.get("Torso")
    if cab is None or tor is None:
        return False
    off = json.loads(rig["rivet_r6_off"])
    # dónde va la cabeza de rivet en descanso: arriba del torso de rivet
    wpT = tor.matrix_world @ _M(off["Torso"])
    wp = wpT @ de_roblox([STD["Head"][0], STD["Head"][1], STD["Head"][2], 1, 0, 0, 0, 1, 0, 0, 0, 1])
    # 1) el giro: igual que el del torso
    Mc = cab.matrix_world.copy()
    Rd = (tor.matrix_world.to_quaternion() @ Mc.to_quaternion().inverted()).to_matrix().to_4x4()
    c = Mc.translation.copy()
    _mover_mundo(cab, Matrix.Translation(c) @ Rd @ Matrix.Translation(-c))
    # 2) el lugar: el centro de la malla en el centro de la cabeza de rivet
    M = cab.matrix_world
    vs = [M @ v.co for v in cab.data.vertices]
    if vs:
        mn = [min(v[i] for v in vs) for i in range(3)]
        mx = [max(v[i] for v in vs) for i in range(3)]
        centro = Vector([(mn[i] + mx[i]) / 2 for i in range(3)])
        _mover_mundo(cab, Matrix.Translation(wp.translation - centro))
        # 3) el tamaño: el de la cabeza en rivet (la del rig mide 1.20; la de Roblox, 1.25)
        t = tam or rig.get("rivet_r6_cab_t")
        if t:
            try:
                t = [float(x) for x in t]
                M = cab.matrix_world
                ls = [M.to_3x3() @ v.co for v in cab.data.vertices]
                med = max(max(v[i] for v in ls) - min(v[i] for v in ls) for i in range(3))
                k = max(t) / med if med > 1e-6 else 1.0
                if 0.2 < k < 5 and abs(k - 1) > 1e-3:
                    c2 = wp.translation
                    _mover_mundo(cab, Matrix.Translation(c2) @ Matrix.Scale(k, 4) @ Matrix.Translation(-c2))
            except (TypeError, ValueError):
                pass
    off["Head"] = [list(r) for r in (cab.matrix_world.inverted() @ wp)]
    rig["rivet_r6_off"] = json.dumps(off)
    rig["rivet_r6_cabeza"] = CABEZA_V
    return True


def _M(l):
    return Matrix(l)


def parte_mundo(rig, mallas, off, p):
    return mallas[p].matrix_world @ _M(off[p])


# ---------------------------------------------------------------- de rivet al rig
def partes_de_fuente(fu, d):
    """Dónde pone rivet cada parte (y la raíz) en el frame de ahorita, según el Armature escondido."""
    R0 = de_roblox(d["raiz0"])
    Fw = fu.matrix_world
    W = {}
    for p in PARTES:
        pb = fu.pose.bones.get(p)
        if pb is None:
            continue
        W[p] = Fw @ pb.matrix @ pb.bone.matrix_local.inverted() @ R0.inverted() @ de_roblox(d["cajas"][p])
    return W, Fw.copy()


_errores = {}


def _poner_ctrl(rig, pb, M):
    pb.matrix = rig.matrix_world.inverted() @ M


MUSLO = {"Left Leg": "LeftUpperLeg", "Right Leg": "RightUpperLeg"}


def _error(A, W):
    E = A.inverted() @ W
    return E.translation.length + abs(E.to_quaternion().angle)


def acomodar(rig, W, R):
    """Mueve los controles del rig para que cada malla quede donde la pone rivet (W) con la raíz en R."""
    d = _datos(rig)
    mallas = _mallas(rig)
    off = {p: _M(v) for p, v in json.loads(rig["rivet_r6_off"]).items()}
    lig = {p: _M(v) for p, v in json.loads(rig.get("rivet_r6_lig") or "{}").items()}
    vl = bpy.context.view_layer
    mw = rig.matrix_world
    R0 = de_roblox(d["raiz0"])
    pm = rig.pose.bones.get(MASTER)
    if pm is not None:
        _poner_ctrl(rig, pm, R @ R0.inverted() @ mw @ pm.bone.matrix_local)
        vl.update()

    def medir(p):
        return _error(mallas[p].matrix_world @ off[p], W[p])

    for p in PARTES:
        if p not in W or p not in lig:
            continue
        pb = rig.pose.bones.get(CTRL[p])
        if pb is None:
            continue
        mejor = None
        candidatos = [W[p] @ lig[p]]  # el control pegado a su parte como en descanso
        if p in MUSLO and MUSLO[p] in rig.pose.bones:
            # la pierna girada desde la cadera del rig (en Roblox gira desde la orilla de arriba: no siempre se
            # puede igual; así al menos queda con la misma inclinación)
            pmu = rig.pose.bones[MUSLO[p]]
            cad0 = mw @ pmu.bone.head_local
            cad = mw @ pmu.head
            Rd = (W[p] @ de_roblox(d["cajas"][p]).inverted()).to_quaternion().to_matrix().to_4x4()
            candidatos.append(Matrix.Translation(cad) @ Rd @ Matrix.Translation(-cad0) @ mw @ pb.bone.matrix_local)
        for S in candidatos:
            # lo que falte (restricciones, IK) se corrige unas vueltas; se queda con el mejor
            for _ in range(5):
                _poner_ctrl(rig, pb, S)
                vl.update()
                A = mallas[p].matrix_world @ off[p]
                e = _error(A, W[p])
                if mejor is None or e < mejor[0]:
                    mejor = (e, pb.matrix_basis.copy())
                if e < 1e-5:
                    break
                if p in MUSLO:
                    # con IK: solo se mueve el pie lo que falta (girarlo hace que la rodilla brinque)
                    S = Matrix.Translation(W[p].translation - A.translation) @ S
                else:
                    S = W[p] @ A.inverted() @ S
            if mejor[0] < 1e-5:
                break
        if pb.matrix_basis != mejor[1]:
            pb.matrix_basis = mejor[1]
            vl.update()
        _errores[p] = max(_errores.get(p, 0.0), mejor[0])


def _rest_llevado(rig, pb, R):
    """Cómo estaría girado el control si su placa estuviera derecha: el descanso movido con la raíz (R)."""
    d = _datos(rig)
    R0 = de_roblox(d["raiz0"])
    return (R @ R0.inverted() @ rig.matrix_world @ pb.bone.matrix_local).to_3x3().normalized()


def girar_placa(rig, p, W, R, g):
    """Gira el IKTarget de la pierna p como la placa de rivet (g: giro de Roblox en el espacio de la raíz) y lo
    acomoda para que la malla quede en W[p]. Como en el rig, el polo de la rodilla es hijo de la placa."""
    c = CTRL.get(p)
    pb = rig.pose.bones.get(c) if c else None
    mallas = _mallas(rig)
    if pb is None or p not in W or p not in mallas:
        return
    off = {q: _M(v) for q, v in json.loads(rig["rivet_r6_off"]).items()}
    Rr = R.to_3x3().normalized()
    Gw = Rr @ K @ g @ K @ Rr.inverted()
    rot = (Gw @ _rest_llevado(rig, pb, R)).to_4x4()
    vl = bpy.context.view_layer
    vl.update()
    S = Matrix.Translation((rig.matrix_world @ pb.matrix).translation) @ rot
    mejor = None
    for _ in range(8):
        _poner_ctrl(rig, pb, S)
        vl.update()
        A = mallas[p].matrix_world @ off[p]
        e = (W[p].translation - A.translation).length
        if mejor is None or e < mejor[0]:
            mejor = (e, pb.matrix_basis.copy())
        if e < 1e-5:
            break
        S = Matrix.Translation(W[p].translation - A.translation) @ S
    pb.matrix_basis = mejor[1]
    vl.update()


def giro_placa(rig, p, R):
    """El giro del IKTarget de la pierna p como lo guarda rivet (3x3 de Roblox en el espacio de la raíz)."""
    c = CTRL.get(p)
    pb = rig.pose.bones.get(c) if c else None
    if pb is None:
        return None
    Rr = R.to_3x3().normalized()
    Gw = (rig.matrix_world @ pb.matrix).to_3x3().normalized() @ _rest_llevado(rig, pb, R).inverted()
    g = K @ Rr.inverted() @ Gw @ Rr @ K
    return [[round(g[i][j], 6) for j in range(3)] for i in range(3)]


def _base_muslo(pmu):
    """Dónde y cómo queda el muslo con su location en cero (espacio del Armature)."""
    if pmu.parent is not None:
        return pmu.parent.matrix @ pmu.parent.bone.matrix_local.inverted() @ pmu.bone.matrix_local
    return pmu.bone.matrix_local


def mover_cadera(rig, p, R, c):
    """Mueve el muslo (UpperLeg) como la cadera movida de rivet. c: cuánto, en Roblox y en el espacio de la raíz
    (None o ceros = en su lugar)."""
    pmu = rig.pose.bones.get(MUSLO.get(p, ""))
    if pmu is None:
        return
    vl = bpy.context.view_layer
    pmu.location = (0.0, 0.0, 0.0)
    vl.update()
    if not c or abs(c[0]) + abs(c[1]) + abs(c[2]) < 1e-6:
        return
    dW = R.to_3x3().normalized() @ (K @ Vector(c))
    d_arm = rig.matrix_world.inverted().to_3x3() @ dW
    pmu.location = _base_muslo(pmu).to_3x3().normalized().inverted() @ d_arm
    vl.update()


def cadera_de(rig, p, R):
    """Cuánto está movido el muslo (UpperLeg), como lo guarda rivet: Roblox, espacio de la raíz. None si nada."""
    pmu = rig.pose.bones.get(MUSLO.get(p, ""))
    if pmu is None or pmu.location.length < 1e-5:
        return None
    d_arm = _base_muslo(pmu).to_3x3().normalized() @ pmu.location
    dW = rig.matrix_world.to_3x3() @ d_arm
    c = K @ (R.to_3x3().normalized().inverted() @ dW)
    return [round(c.x, 6), round(c.y, 6), round(c.z, 6)]


# ---------------------------------------------------------------- del rig a rivet
def giros(rig):
    """La raíz y el giro de cada articulación de Roblox (como matrix_basis de rivet) de lo que se ve ahorita."""
    d = _datos(rig)
    mallas = _mallas(rig)
    off = {p: _M(v) for p, v in json.loads(rig["rivet_r6_off"]).items()}
    R0 = de_roblox(d["raiz0"])
    R0i = R0.inverted()
    base = _M(rig["rivet_r6_base"])
    pm = rig.pose.bones.get(MASTER)
    if pm is not None:
        R = rig.matrix_world @ pm.matrix @ pm.bone.matrix_local.inverted() @ rig.matrix_world.inverted() @ R0
    else:
        R = rig.matrix_world @ base.inverted() @ R0
    Ri = R.inverted()
    rest, pose = {}, {}
    for n, h in d["huesos"].items():
        rest[n] = R0i @ de_roblox(h["B"])
    for p in PARTES:
        if p in rest and p in d["cajas"]:
            W = mallas[p].matrix_world @ off[p]
            pose[p] = Ri @ W @ de_roblox(d["cajas"][p]).inverted() @ R0 @ rest[p]
    base_ = {}
    for n, h in d["huesos"].items():
        if n not in pose:
            continue
        pa = h.get("papa")
        if pa and pa in pose:
            base_[n] = (pose[pa] @ rest[pa].inverted() @ rest[n]).inverted() @ pose[n]
        elif pa and pa in rest:
            base_[n] = (rest[n]).inverted() @ pose[n]  # su papá no se mueve (no es parte del R6)
        else:
            base_[n] = rest[n].inverted() @ pose[n]
    return R, base_


def control_a_parte(nombre):
    """A qué parte de Roblox afecta una curva del rig (para saber en qué frames hay clave)."""
    if nombre == MASTER:
        return "raiz"
    for p, c in CTRL.items():
        if nombre == c:
            return p
    n = nombre.lower()
    if "leg" in n or "_l." in n or "_r." in n:
        return "Left Leg" if ("left" in n or "_l." in n) else "Right Leg"
    if "arm" in n:
        return "Left Arm" if "left" in n else "Right Arm"
    if "head" in n:
        return "Head"
    return "Torso"


def partes_de_bases(rig, bases, R):
    """Dónde quedan las partes con estos giros de articulación (como matrix_basis de rivet) y la raíz en R."""
    d = _datos(rig)
    R0 = de_roblox(d["raiz0"])
    R0i = R0.inverted()
    rest = {n: R0i @ de_roblox(h["B"]) for n, h in d["huesos"].items()}
    pose = {}

    def de(n, prof=0):
        if n in pose:
            return pose[n]
        pa = d["huesos"][n].get("papa")
        if pa in d["huesos"] and prof < 32:
            m = de(pa, prof + 1) @ rest[pa].inverted() @ rest[n]
        else:
            m = rest[n].copy()
        pose[n] = m @ bases.get(n, Matrix.Identity(4))
        return pose[n]

    W = {}
    for p in PARTES:
        if p in d["huesos"] and p in d["cajas"]:
            W[p] = R @ de(p) @ rest[p].inverted() @ R0i @ de_roblox(d["cajas"][p])
    return W
