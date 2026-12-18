# rivet a Blender · jalar las piezas como en rivet
# En rivet, al mover una pieza (G) sigue unida: si es de una cadena (cola, tentáculo, brazo) se dobla toda la cadena, y
# si no, gira desde su unión. En Blender, un hueso suelto se despega. Aquí cada pieza lleva un IK sin objetivo de
# Blender ("rivet jalar"): solo cuenta mientras la mueves y deja puros giros; no cambia tu pose ni tus claves.
#   · Las piezas que ya mueve del todo una placa IK, un IK o una curva se esconden y no se agarran: moverlas aquí no
#     hacía nada y a rivet le llegaba un cambio que no se veía. Se mueven con su placa o con los puntos de su curva.
#   · Las piezas con receta: con la barrita en 0 se jalan; con la barrita arriba solo se giran (R), porque Blender
#     volvería a sumar el giro de la receta al soltar.
#   · Los deslizadores se esconden de la vista (eran cubitos sin nombre flotando sobre el personaje): se mueven con su
#     barrita en N › rivet. Con «Verlos también en la vista» vuelven a salir.
import json
import time

import bpy

from . import comps

NOMBRE = "rivet jalar"
VERSION = 1
# lo que se suma al giro de la pieza, y lo que no estorba para jalarla
_SUMAN = (comps.RESTR + " formula", comps.RESTR + " copiar")
_NO_ESTORBAN = (comps.RESTR + " movimiento", NOMBRE, "TempConstraint") + _SUMAN
_FAMILIA = {"mano": "brazo", "pie": "pierna"}


def _es_toma(ob):
    if ob.type != "ARMATURE" or not ob.get("rivet_actor") or ob.get("rivet_fuente"):
        return False
    from . import r6ik
    if r6ik.es_rig(ob):
        return False  # (el rig R6 IK ya trae sus propios controles)
    t = str(bpy.context.scene.get("rivet_toma_vivo") or "")
    return bool(t) and not t.startswith("rig · ")


def prendido():
    try:
        return bool(bpy.context.preferences.addons[__package__].preferences.jalar)
    except (KeyError, AttributeError):
        return True


def ver_desl():
    try:
        return bool(bpy.context.preferences.addons[__package__].preferences.ver_desl)
    except (KeyError, AttributeError):
        return False


def _marca(ob):
    # (al prender o apagar el IK de piernas cambia qué se puede jalar)
    return "%d:%s:%d" % (VERSION, ob.get("rivet_ik_on"), ver_desl())


def escondidos(ob):
    """Los huesos que escondió el addon, no tú."""
    return set(_lista(ob, "rivet_jalar_ocultos")) | set(_lista(ob, "rivet_desl_ocultos"))


def _deslizadores(ob, ver):
    """Esconde los controles de las barritas (solo de la vista: se mueven igual). Los que escondiste tú se quedan así."""
    from . import animacion, deslizadores
    antes = _lista(ob, "rivet_desl_ocultos")
    ocultos = [] if ver else [pb.name for pb in deslizadores.deslizadores(ob) if pb.name in antes or not pb.hide]
    for n in antes:
        if n not in ocultos:
            animacion._esconder(ob, n, False)
    for n in ocultos:
        if n not in antes or not ob.pose.bones[n].hide:
            animacion._esconder(ob, n, True)
    if ocultos != antes:
        ob["rivet_desl_ocultos"] = json.dumps(ocultos)


def _papa(pb):
    p = pb.parent
    return p if p is not None and not p.name.startswith("rivet") else None


def _lista(ob, k):
    try:
        return json.loads(ob.get(k) or "[]")
    except ValueError:
        return []


def _controles(ob):
    """Placas, objetivos, polos, puntos de curva y deslizadores: esos sí se mueven de lugar."""
    r = set()
    for it in _lista(ob, "rivet_comps"):
        for k in ("obj", "polo"):
            if isinstance(it.get(k), str):
                r.add(it[k])
        for p in it.get("pts") or []:
            if isinstance(p, dict) and isinstance(p.get("h"), str):
                r.add(p["h"])
        if it.get("t") == "desl":
            r.add(it["hueso"])
    return r


def mandados(ob):
    """Los huesos a los que una placa IK, un IK o una curva de rivet (puestos del todo) les dicen todo: su pose propia
    no se ve."""
    r = set()
    for pb in ob.pose.bones:
        for c in pb.constraints:
            if c.mute:
                continue
            if c.name == comps.RESTR + " sigue" and c.type == "COPY_TRANSFORMS":
                # (cuánto pesa lo dice el IK de la cadena escondida)
                w = 1.0
                q = ob.pose.bones.get(comps.PREF_CAD + pb.name)
                vistos = 0
                while q is not None and vistos < 64:
                    ik = [k for k in q.constraints if k.name.startswith(comps.RESTR) and k.type in ("IK", "DAMPED_TRACK")]
                    if ik:
                        w = 0.0 if ik[0].mute or ik[0].type != "IK" else ik[0].influence
                        break
                    q = next((h for h in q.children if h.name.startswith(comps.PREF_CAD)), None)
                    vistos += 1
                if w >= 0.999:
                    r.add(pb.name)
            elif c.influence >= 0.999 and ((c.name == comps.RESTR + " curva" and c.type == "SPLINE_IK")
                                           or (c.name == comps.RESTR + " ik" and c.type == "IK" and not pb.name.startswith(comps.PREF_CAD))):
                q = pb
                for _ in range(c.chain_count or 255):
                    if q is None:
                        break
                    r.add(q.name)
                    q = _papa(q)
    return r


def _tipo(pb):
    t = pb.bone.get("rivet_tipo")
    return _FAMILIA.get(t, t)


def _cadena(pb):
    """La pieza y sus papás del mismo tipo, sin llegar al cuerpo (como R.cadenaN de rivet)."""
    t = _tipo(pb)
    xs = [pb]
    if t in (None, "", "otra", "ojo", "mandibula", "torso", "cabeza"):
        return xs
    p = _papa(pb)
    while p is not None and _papa(p) is not None and _tipo(p) == t and len(xs) < 40:
        xs.append(p)
        p = _papa(p)
    return xs


def quitar(ob):
    for pb in ob.pose.bones:
        for c in [c for c in pb.constraints if c.name == NOMBRE]:
            pb.constraints.remove(c)
    for n in _lista(ob, "rivet_jalar_fijos"):
        _fijar(ob, n, False)
    ob["rivet_jalar_fijos"] = "[]"
    for n in _lista(ob, "rivet_jalar_ocultos"):
        _mandado(ob, n, False)
    ob["rivet_jalar_ocultos"] = "[]"
    _deslizadores(ob, True)


def _fijar(ob, n, si):
    pb = ob.pose.bones.get(n)
    if pb is not None:
        pb.lock_location = (si, si, si)


def _mandado(ob, n, si):
    from . import animacion
    pb = ob.pose.bones.get(n)
    if pb is None:
        return
    animacion._esconder(ob, n, si)
    pb.lock_location = (si, si, si)
    pb.lock_rotation = (si, si, si)
    pb.lock_rotation_w = si
    # (candado de rivet, no tuyo)
    pb["rivet_candado"] = 1 if si else 0


def _libre(pb, nuestros):
    """¿Se puede jalar? No, si tú o rivet le pusieron algo que ya la acomoda o un candado."""
    return (pb.name in nuestros or not any(pb.lock_location)) and not any(pb.lock_rotation) and all(
        c.mute or c.influence < 1e-3 or c.name.startswith(_NO_ESTORBAN) for c in pb.constraints)


def _plan(ob, man):
    """{hueso: (cuántas piezas, si va de la punta)}"""
    if not prendido():
        return {}
    r, ctl, nuestros = {}, _controles(ob), set(_lista(ob, "rivet_jalar_fijos"))
    for pb in ob.pose.bones:
        if pb.name.startswith("rivet") or pb.name in ctl or pb.name in man or _papa(pb) is None:
            continue
        # (los puntos, placas y demás controles no tienen tipo)
        if pb.bone.get("rivet_tipo") is None:
            continue
        xs = _cadena(pb)
        if any(x.name in man or not _libre(x, nuestros) for x in xs):
            continue
        # la mano y el pie van de su muñeca / tobillo; lo demás, de la punta
        punta = not (len(xs) > 1 and pb.bone.get("rivet_tipo") in _FAMILIA)
        r[pb.name] = (len(xs) if punta else len(xs) - 1, punta)
    return r


def poner(ob):
    """Deja las reglas como deben ir. Se puede llamar las veces que sea: si ya están, no toca nada."""
    ob["rivet_jalar_v"] = _marca(ob)
    _deslizadores(ob, ver_desl())
    man = mandados(ob)
    antes = _lista(ob, "rivet_jalar_ocultos")
    ocultos = [n for n in sorted(man) if n in antes or not (
        ob.pose.bones[n].hide or any(ob.pose.bones[n].lock_location) or any(ob.pose.bones[n].lock_rotation))]
    for n in antes:
        if n not in ocultos:
            _mandado(ob, n, False)
    for n in ocultos:
        if n not in antes or not ob.pose.bones[n].hide:
            _mandado(ob, n, True)
    if ocultos != antes:
        ob["rivet_jalar_ocultos"] = json.dumps(ocultos)
    plan = _plan(ob, man)
    for pb in ob.pose.bones:
        ks = [c for c in pb.constraints if c.name == NOMBRE]
        q = plan.get(pb.name)
        if q and len(ks) == 1 and (ks[0].chain_count, ks[0].use_tail) == q:
            continue
        for c in ks:
            pb.constraints.remove(c)
        if q:
            k = pb.constraints.new("IK")
            k.name = NOMBRE
            k.chain_count, k.use_tail = q
            k.use_stretch = False
    refrescar(ob)


def _con_receta(ob, pb):
    """¿Algo le está sumando un giro ahorita?"""
    for c in pb.constraints:
        if c.mute:
            continue
        if c.name.startswith(_SUMAN[1]):
            return True
        if c.name.startswith(_SUMAN[0]):
            q = ob.pose.bones.get(comps.PREF_FORM + pb.name)
            if q is not None and max(abs(x) for x in q.rotation_euler) > 1e-4:
                return True
    return False


def refrescar(ob):
    """Con la receta puesta, la pieza no se despega ni se jala: solo gira. En 0, se jala."""
    fijos = []
    for pb in ob.pose.bones:
        if any(c.name == NOMBRE for c in pb.constraints) and any(_con_receta(ob, x) for x in _cadena(pb)):
            fijos.append(pb.name)
    antes = _lista(ob, "rivet_jalar_fijos")
    if fijos != antes:
        for n in antes:
            if n not in fijos:
                _fijar(ob, n, False)
        for n in fijos:
            if n not in antes:
                _fijar(ob, n, True)
        ob["rivet_jalar_fijos"] = json.dumps(fijos)


_t = {"ultimo": 0.0}


def tick():
    """Cada ratito (no mientras mueves algo ni mientras se reproduce)."""
    if time.monotonic() - _t["ultimo"] < 0.2:
        return
    _t["ultimo"] = time.monotonic()
    from . import servidor
    if servidor.estado.get("aplicando"):
        return
    for w in bpy.context.window_manager.windows:
        if len(w.modal_operators) and any(o.bl_idname.startswith("TRANSFORM_OT") for o in w.modal_operators):
            return
        if w.screen and w.screen.is_animation_playing:
            return
    # (solo los Armatures: al volver a armar uno se quitan y se ponen objetos, como sus curvas)
    for ob in [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]:
        if ob.get("rivet_comps") and ob.get("rivet_comps_v") != comps._VERSION:
            # (lo cambia el addon, no tú: a rivet no se le avisa)
            servidor.estado["aplicando"] = True
            try:
                if servidor.con_ventana(comps.al_dia, ob):
                    ob["rivet_jalar_v"] = ""
            finally:
                servidor.estado["aplicando"] = False
        if _es_toma(ob):
            if ob.get("rivet_jalar_v") != _marca(ob):
                poner(ob)
            else:
                refrescar(ob)


def todos():
    """Prendiste o apagaste la opción."""
    for ob in bpy.context.scene.objects:
        if _es_toma(ob):
            poner(ob)
