# rivet · abrir en Blender una toma de rivet sin internet (y sin Roblox Studio).
# El rivet compañero guarda cada toma en tu compu: Documentos/rivet/respaldos/<lugar>/<toma>/<tipo>/<fecha>.json.
# Desde rivet 0.504, cada respaldo trae también la toma lista para Blender ("blender" dentro de "datos").
# Aquí solo se LEE esa carpeta: nunca se borra ni se cambia nada de ella.
# La toma abierta así queda marcada "sin rivet": cuando rivet vuelva a conectarse en vivo, te pregunta si traer
# lo que hiciste aquí (o quedarte con lo de rivet). Para no perder nada, guarda tu .blend como siempre (Cmd+S).
import json
import os
import time

import bpy

from . import animacion, sesion
from .idioma import T

TIPOS = ("Guardados", "Automáticos", "Críticos")


def carpeta():
    return os.path.join(os.path.expanduser("~"), "Documents", "rivet", "respaldos")


def _dentro(base, p):
    base = os.path.realpath(base)
    p = os.path.realpath(p)
    return p == base or p.startswith(base + os.sep)


def _ultimo(dir_toma):
    """El respaldo más nuevo de una toma (de cualquier tipo): (ruta, fecha) o None."""
    mejor = None
    for t in TIPOS:
        c = os.path.join(dir_toma, t)
        if not os.path.isdir(c):
            continue
        for x in os.listdir(c):
            if x.endswith(".json"):
                p = os.path.join(c, x)
                m = os.path.getmtime(p)
                if mejor is None or m > mejor[1]:
                    mejor = (p, m)
    return mejor


def lista():
    """Todas las tomas que tiene el compañero, la más reciente primero."""
    base = carpeta()
    out = []
    if not os.path.isdir(base):
        return out
    for lugar in os.listdir(base):
        dl = os.path.join(base, lugar)
        if not os.path.isdir(dl):
            continue
        for toma in os.listdir(dl):
            dt = os.path.join(dl, toma)
            if not os.path.isdir(dt) or not _dentro(base, dt):
                continue
            u = _ultimo(dt)
            if u:
                out.append({"lugar": lugar, "toma": toma, "ruta": u[0], "cuando": u[1]})
    out.sort(key=lambda r: r["cuando"], reverse=True)
    return out


def leer(ruta):
    """La toma para Blender guardada en un respaldo. Error con texto claro si no la trae."""
    if not _dentro(carpeta(), ruta) or not ruta.endswith(".json"):
        raise ValueError(T("Ese archivo no es un respaldo de rivet"))
    with open(ruta, encoding="utf-8") as f:
        r = json.load(f)
    datos = r.get("datos") if isinstance(r, dict) else None
    b = datos.get("blender") if isinstance(datos, dict) else None
    if not isinstance(b, dict) or not isinstance(b.get("actores"), list):
        raise ValueError(T("Este respaldo es de antes de rivet 0.504: abre la toma en rivet y guárdala una vez"))
    return b, r


def abrir(ruta):
    """Pone la toma en la escena y la marca como trabajo sin rivet."""
    b, r = leer(ruta)
    b = dict(b)
    b.pop("vivo", None)
    lugar0 = str(b.get("lugar") or r.get("lugar") or os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(ruta)))))
    # su propio .blend: si ya existe, ahí está lo que hiciste (y no se vuelve a armar encima)
    from . import blends
    info = blends.asegurar(lugar0, str(b.get("nombre") or r.get("toma") or ""))
    if info.get("blend") and not info.get("nuevo") and any(o.get("rivet_actor") for o in bpy.data.objects):
        res = {"nuevos": [], "emparejados": [o.name for o in bpy.data.objects if o.get("rivet_actor")], "claves": 0,
               "sueltos": 0, "ya_estaba": True}
    else:
        res = animacion.recibir(b)
    sc = bpy.context.scene
    from . import huella  # está en __init__
    sc["rivet_toma_vivo"] = str(b.get("nombre") or r.get("toma") or "")
    sc["rivet_lugar"] = str(b.get("lugar") or r.get("lugar") or os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(ruta)))))
    sesion.estado["vivo"] = False
    sc["rivet_cerrado"] = time.strftime("%H:%M")
    sc["rivet_sin_rivet"] = time.strftime("%H:%M")
    sc["rivet_motivo"] = "abierta sin rivet"
    if res.get("ya_estaba"):
        # el .blend ya tenía tu trabajo: lo que rivet no ha visto se compara contra lo último que rivet sí tenía
        sc["rivet_huella_cierre"] = str(sc.get("rivet_huella_rivet") or huella(None))
    else:
        sc["rivet_huella_cierre"] = str(huella(None))
        anotar_rivet(huella(None))
    if bpy.data.filepath:
        with blends.callado():
            bpy.ops.wm.save_mainfile()
    return res, b


# ---------------------------------------------------------------- de regreso, sin Blender abierto
# Al guardar tu .blend (Cmd+S), lo que animaste en cada personaje de la toma queda también en
# respaldos/<lugar>/<toma>/Blender/<fecha>.json. El rivet compañero se lo da a rivet aunque Blender esté cerrado.
GUARDAR = 10  # cuántos se quedan por toma
_ultima = {}  # (lugar, toma) -> huella del último que se escribió


def limpio(nombre, maximo=80):
    """Igual que el compañero: así las dos partes llegan a la misma carpeta."""
    import re
    n = re.sub(r"[^\w\- .()]", "_", str(nombre), flags=re.UNICODE).replace("..", "_").strip(" .")
    return (n or "sin_nombre")[:maximo]


def anotar_rivet(huella_actual, solo=None):
    """Lo que hay ahora en Blender ya lo tiene rivet (llegó de rivet o rivet lo trajo; solo = nada más ese Armature)."""
    sc = bpy.context.scene
    h = str(huella_actual)
    # cuándo cambió por última vez lo que los dos tienen igual: si rivet abre una toma guardada antes de esto, la de
    # Blender es más nueva. Solo cuenta si cambió algo: volver a quedar iguales sin cambios (mandar otra vez lo mismo,
    # entrar en vivo) no la hace «más nueva» (si no, al abrir una toma ya guardada rivet traía lo de Blender y la
    # dejaba «sin guardar» sin que hicieras nada)
    if str(sc.get("rivet_huella_rivet")) != h or not sc.get("rivet_sinc_cuando"):
        sc["rivet_sinc_cuando"] = time.time()
    sc["rivet_huella_rivet"] = h
    if sc.get("rivet_cerrado"):
        # rivet mandó o trajo la toma con el .blend todavía «cerrado»: ya son iguales. Sin esto, al entrar en vivo
        # avisaba de cambios «hechos sin rivet» que no existían y no se juntaba nada
        sc["rivet_huella_cierre"] = h
    animacion.anotar_huesos(solo)


def guardar_para_rivet(huella_fn, forzar=False, motivo=None):
    """Deja lo de la toma para rivet (en la carpeta del compañero). forzar: aunque rivet ya lo tenga
    (rivet se cerró de golpe estando en vivo: al volver a abrir, rivet puede cargar esto en vez de su copia)."""
    sc = bpy.context.scene
    toma, lugar = sc.get("rivet_toma_vivo"), sc.get("rivet_lugar")
    if not toma or not lugar:
        return None
    if str(toma).startswith("rig · "):
        return None  # el .blend de un rig del taller no es una toma: su rig va con guardar_rig_para_rivet
    h = str(huella_fn(None))
    if not forzar and (h == str(sc.get("rivet_huella_rivet")) or _ultima.get((lugar, toma)) == h):
        return None  # nada nuevo de Blender
    actores = {}
    f0 = sc.frame_current
    try:
        for ob in bpy.data.objects:
            a = ob.get("rivet_actor")
            if ob.type != "ARMATURE" or not a or str(a).endswith("(viejo)") or ob.get("rivet_toma") != toma:
                continue
            try:
                actores[a] = animacion.traer(a, propia=True, quitadas=bool(sc.get("rivet_sabe_quitar")))
            except ValueError:
                pass  # sin claves
    finally:
        if sc.frame_current != f0:
            sc.frame_set(f0)
    if not actores:
        return None
    c = os.path.join(carpeta(), limpio(lugar), limpio(toma), "Blender")
    if not _dentro(carpeta(), c):
        return None
    os.makedirs(c, exist_ok=True)
    ahora = time.time()
    nombre = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(ahora)) + (".%03d" % int((ahora % 1) * 1000)) + ".json"
    tmp = os.path.join(c, nombre + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "toma": toma, "lugar": lugar, "cuando": ahora, "huella": h, "archivo_blend": bpy.data.filepath,
                   "fps": sc.render.fps, "largo": sc.frame_end, "nueva": bool(sc.get("rivet_toma_nueva")),
                   "motivo": motivo, "actores": actores}, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(c, nombre))
    for x in sorted(x for x in os.listdir(c) if x.endswith(".json"))[:-GUARDAR]:
        try:
            os.remove(os.path.join(c, x))
        except OSError:
            pass
    _ultima[(lugar, toma)] = h
    return nombre


# ---------------------------------------------------------------- toma nueva hecha en Blender
def personajes():
    """Los personajes de rivet de la escena: [(objeto, actor, lugar)]."""
    out = []
    for ob in bpy.data.objects:
        a = ob.get("rivet_actor")
        if ob.type == "ARMATURE" and a and not str(a).endswith("(viejo)"):
            out.append((ob, str(a), ob.get("rivet_lugar") or bpy.context.scene.get("rivet_lugar")))
    return out


def lugares():
    return sorted({l for (_o, _a, l) in personajes() if l})


def nombre_lugar(lugar):
    for (o, _a, l) in personajes():
        if l == lugar and o.get("rivet_lugar_nombre"):
            return "%s (%s)" % (o["rivet_lugar_nombre"], lugar)
    return lugar


def nueva(nombre, lugar):
    """Una toma nueva para rivet con los personajes de ese place: cada uno empieza una acción vacía (la de antes se
    queda guardada). Se manda a rivet al guardar el .blend."""
    nombre = str(nombre).strip()
    if not nombre:
        raise ValueError(T("Ponle nombre a la toma"))
    obs = [(o, a) for (o, a, l) in personajes() if l == lugar]
    if not obs:
        raise ValueError(T("No hay personajes de rivet de ese place en la escena"))
    sc = bpy.context.scene
    animacion.modo_objeto()
    for o, a in obs:
        animacion.accion_de_toma(o, nombre, "%s · %s" % (nombre, a), False)
        o["rivet_toma"] = nombre
        try:
            animacion.asegurar_curvas(o)
        except Exception:  # noqa: BLE001
            pass
    sc["rivet_toma_vivo"] = nombre
    sc["rivet_lugar"] = lugar
    sc["rivet_toma_nueva"] = 1
    sc["rivet_huella_rivet"] = ""  # todo lo que animes aquí es nuevo para rivet
    return [a for (_o, a) in obs]


# ---------------------------------------------------------------- el rig del taller, guardado en Blender
# Cmd+S en el .blend de un rig (Documentos/rivet/blender/<place>/rigs/<rig>.blend) sin el taller de rivet en vivo:
# el rig queda para rivet en respaldos/<lugar>/rig · <rig>/Blender/ (como una toma). Al conectarse, rivet pregunta si
# lo pone al día en su taller. Si rivet ya lo tiene (en vivo, o lo acaba de mandar), no se escribe nada.
_rig_firmas = {}  # (lugar, toma) -> firma que rivet ya tiene o que ya se dejó


def _ultimo_rig(c):
    try:
        xs = sorted(x for x in os.listdir(c) if x.endswith(".json"))
        if not xs:
            return None
        with open(os.path.join(c, xs[-1]), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def guardar_rig_para_rivet(lugar, toma, nombre, rivet_lo_tiene):
    """Deja el rig para rivet. rivet_lo_tiene: en vivo con el taller de rivet (o lo guardó rivet): solo se anota.
    Regresa el nombre del archivo escrito, o None."""
    from . import rig
    ob = bpy.data.objects.get(nombre)
    if ob is None or ob.type != "ARMATURE":
        ob = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE" and o.get("rivet_actor")), None)
    if ob is None:
        return None
    f = rig.firma(ob)
    clave = (str(lugar), str(toma))
    if rivet_lo_tiene:
        _rig_firmas[clave] = f
        return None
    if _rig_firmas.get(clave) == f:
        return None
    c = os.path.join(carpeta(), limpio(lugar), limpio(toma), "Blender")
    if not _dentro(carpeta(), c):
        return None
    u = _ultimo_rig(c)
    if isinstance(u, dict) and u.get("firma") == f:
        _rig_firmas[clave] = f
        return None
    datos = rig.exportar(ob.name, None, True)
    for k in ("mallas", "shape_keys"):
        datos.pop(k, None)
    os.makedirs(c, exist_ok=True)
    ahora = time.time()
    archivo = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(ahora)) + (".%03d" % int((ahora % 1) * 1000)) + ".json"
    tmp = os.path.join(c, archivo + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"v": 1, "toma": toma, "lugar": lugar, "cuando": ahora, "modelo": str(toma)[len("rig · "):] or ob.name,
                   "firma": f, "archivo_blend": bpy.data.filepath, "rig": datos}, fh, ensure_ascii=False)
    os.replace(tmp, os.path.join(c, archivo))
    for x in sorted(x for x in os.listdir(c) if x.endswith(".json"))[:-GUARDAR]:
        try:
            os.remove(os.path.join(c, x))
        except OSError:
            pass
    _rig_firmas[clave] = f
    return archivo
