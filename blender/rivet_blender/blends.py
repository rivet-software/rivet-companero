# rivet · un .blend por toma.
# Cada toma de rivet tiene su propio archivo: Documentos/rivet/blender/<place>/<toma>.blend (se crea solo).
#   · Cuando rivet manda una toma (o la abres con "Abrir toma de rivet…"), Blender guarda el .blend que tenías y abre
#     el de esa toma. Si todavía no existe, empieza uno vacío y lo guarda ahí.
#   · Lo que agregues en ese .blend (luces, cámaras, fondo) se queda para la próxima vez.
#   · Tu .blend propio (que no es de rivet) nunca se pierde: si tenía cambios sin guardar, se guarda una COPIA en
#     Documentos/rivet/blender/copias/ (tu archivo original no se toca).
import json
import os
import time

import contextlib

import bpy

from . import tomas


_por_rivet = {"n": 0}


def por_rivet():
    """True mientras guarda rivet (o el addon por su cuenta): así no se le avisa a rivet "guardaste"."""
    return _por_rivet["n"] > 0


@contextlib.contextmanager
def callado():
    _por_rivet["n"] += 1
    try:
        yield
    finally:
        _por_rivet["n"] -= 1


def carpeta():
    return os.path.join(os.path.expanduser("~"), "Documents", "rivet", "blender")


RIG = "rig · "  # así se llama la "toma" de un rig que estás editando en el taller de rivet


def es_rig(toma):
    return str(toma or "").startswith(RIG)


def ruta(lugar, toma):
    if es_rig(toma):
        # cada rig del taller tiene su .blend: Documentos/rivet/blender/<place>/rigs/<rig>.blend
        return os.path.join(carpeta(), tomas.limpio(lugar), "rigs", tomas.limpio(str(toma)[len(RIG):]) + ".blend")
    return os.path.join(carpeta(), tomas.limpio(lugar), tomas.limpio(toma) + ".blend")


def de_rivet():
    """La toma del .blend abierto, si es uno de rivet: (lugar, toma) o None."""
    sc = bpy.context.scene
    x = sc.get("rivet_blend")
    if isinstance(x, str) and "|" in x:
        l, t = x.split("|", 1)
        return l, t
    return None


def _a_salvo():
    """Antes de cambiar de archivo: el .blend de rivet se guarda; uno tuyo con cambios, en una copia."""
    if de_rivet() and bpy.data.filepath:
        with callado():
            bpy.ops.wm.save_mainfile()
        return None
    # sin nombre: si tiene algo más que la escena de inicio (cubo, cámara, luz), es trabajo tuyo
    trabajo = any(o.name not in ("Cube", "Camera", "Light") for o in bpy.data.objects)
    if (bpy.data.filepath and bpy.data.is_dirty) or (not bpy.data.filepath and (trabajo or bpy.data.is_dirty)):
        c = os.path.join(carpeta(), "copias")
        os.makedirs(c, exist_ok=True)
        base = os.path.splitext(os.path.basename(bpy.data.filepath))[0] if bpy.data.filepath else "sin nombre"
        p = os.path.join(c, "%s %s.blend" % (tomas.limpio(base), time.strftime("%Y-%m-%d %H.%M.%S")))
        with callado():
            bpy.ops.wm.save_as_mainfile(filepath=p, copy=True)
        return p
    return None


# ---------------------------------------------------------------- el .blend sigue a su toma
# Si cambias el nombre de una toma (o de un modelo con rig) en rivet, su .blend se renombra con ella; si la
# duplicas, la copia empieza con una copia del .blend (luces, cámaras, fondo). Así nunca se queda atrás.
def _rig_ids_ruta(lugar):
    return os.path.join(carpeta(), tomas.limpio(lugar), "rigs", "ids.json")


def _rig_ids(lugar):
    try:
        with open(_rig_ids_ruta(lugar), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _rig_id_anotar(lugar, rid, rig):
    """rid = código fijo del modelo en rivet; rig = su nombre (sin «rig · ») o None para olvidarlo."""
    if not rid:
        return
    d = _rig_ids(lugar)
    if rig is None:
        if d.pop(str(rid), None) is None:
            return
    elif d.get(str(rid)) == str(rig):
        return
    else:
        d[str(rid)] = str(rig)
    try:
        os.makedirs(os.path.dirname(_rig_ids_ruta(lugar)), exist_ok=True)
        with open(_rig_ids_ruta(lugar), "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError as e:
        print("rivet: ids de rigs", e)


def _migrar_nombre(viejo, nuevo):
    """Lo que en este .blend se acuerda de su toma por nombre (personajes y acciones) pasa al nombre nuevo:
    así al llegar la toma se reconoce lo que ya estaba y no se rehace."""
    if not viejo or not nuevo or viejo == nuevo:
        return 0
    n = 0
    for col in (bpy.data.objects, bpy.data.actions):
        for x in col:
            if x.get("rivet_toma") == viejo:
                x["rivet_toma"] = nuevo
                n += 1
    return n


def renombrar(lugar, viejo, nuevo, copiar=False):
    """El .blend de «viejo» pasa a ser el de «nuevo» (copiar=True: se copia y el de «viejo» se queda).
    No pisa nada: si «nuevo» ya tiene .blend, no se hace."""
    import shutil
    if not lugar or not viejo or not nuevo:
        return {"movido": False}
    a, b = ruta(lugar, viejo), ruta(lugar, nuevo)
    if a == b or not os.path.exists(a):
        return {"movido": False, "existia": os.path.exists(a)}
    if os.path.exists(b):
        return {"movido": False, "ocupado": True}
    os.makedirs(os.path.dirname(b), exist_ok=True)
    abierto = de_rivet() == (str(lugar), str(viejo))
    if abierto and not copiar:
        # está abierto: se guarda con el nombre nuevo (y el de antes se quita)
        sc = bpy.context.scene
        _migrar_nombre(str(viejo), str(nuevo))
        sc["rivet_blend"] = "%s|%s" % (lugar, nuevo)
        sc["rivet_toma_vivo"] = str(nuevo)
        with callado():
            bpy.ops.wm.save_as_mainfile(filepath=b)
        try:
            os.remove(a)
        except OSError:
            pass
    else:
        if abierto:
            with callado():
                bpy.ops.wm.save_mainfile()
        (shutil.copy2 if copiar else os.replace)(a, b)
    if not copiar and os.path.exists(a + "1"):
        try:
            os.replace(a + "1", b + "1")
        except OSError:
            pass
    if not copiar:
        _anotar_visto(lugar, viejo, False)
    _anotar_visto(lugar, nuevo, True)
    print("rivet: .blend %s «%s» → «%s»" % ("copiado" if copiar else "renombrado", viejo, nuevo))
    return {"movido": True, "copiado": bool(copiar), "abierto": abierto, "blend": b}


def _a_un_lado(lugar, toma):
    """El .blend de otra toma que se llamaba igual y ya no existe en rivet (p. ej. una «Sin título» que no guardaste): se
    MUEVE a Documentos/rivet/blender/copias. No se borra nada, pero la toma nueva empieza limpia."""
    p = ruta(lugar, toma)
    c = os.path.join(carpeta(), "copias")
    os.makedirs(c, exist_ok=True)
    base = os.path.join(c, "%s %s" % (tomas.limpio(toma), time.strftime("%Y-%m-%d %H.%M.%S")))
    dest, i = base + ".blend", 2
    while os.path.exists(dest):  # (nunca encima de otra copia)
        dest, i = "%s (%d).blend" % (base, i), i + 1
    os.replace(p, dest)
    _anotar_visto(lugar, toma, False)
    return dest


def _vacio():
    """Un archivo vacío de verdad. app_template="": si Blender estaba en otra plantilla (Sculpting, 2D Animation…) sin esto
    la toma nacía con su esfera y sin la pantalla normal de Blender."""
    bpy.ops.wm.read_homefile(use_empty=True, app_template="")


def asegurar(lugar, toma, antes=None, copiar_de=None, rid=None, nueva=None):
    """Que el .blend abierto sea el de esta toma. Regresa qué pasó (para avisar).
    antes = cómo se llamaba la toma (la renombraste en rivet): su .blend se renombra.
    copiar_de = la toma de la que es copia (la duplicaste): empieza con una copia de su .blend.
    rid = código fijo del modelo de un rig: si el modelo cambió de nombre, su .blend lo sigue.
    nueva = código de una toma recién creada en rivet: un .blend con su nombre pero de otra toma no es el suyo."""
    if not lugar or not toma:
        return {}
    destino = ruta(lugar, toma)
    if rid and es_rig(toma) and not antes:
        viejo = _rig_ids(lugar).get(str(rid))
        if viejo and ruta(lugar, RIG + viejo) != destino:
            antes = RIG + viejo
    seguido = None
    if not os.path.exists(destino):
        try:
            if antes and antes != toma:
                seguido = renombrar(lugar, antes, toma)
            elif copiar_de and copiar_de != toma:
                seguido = renombrar(lugar, copiar_de, toma, copiar=True)
        except Exception as e:  # noqa: BLE001 — si no se pudo, sigue como antes (uno nuevo)
            print("rivet: no pude pasar el .blend", e)
    if rid and es_rig(toma):
        _rig_id_anotar(lugar, rid, str(toma)[len(RIG):])
    ajeno = bool(nueva) and de_rivet() == (str(lugar), str(toma)) and bpy.context.scene.get("rivet_nueva") != str(nueva)
    if de_rivet() == (str(lugar), str(toma)) and not ajeno:
        r = {"blend": bpy.data.filepath or destino}
        if seguido and seguido.get("movido"):
            r["renombrado"] = True
        return r
    copia = _a_salvo()
    if os.path.exists(destino):
        bpy.ops.wm.open_mainfile(filepath=destino)
        nuevo = False
        if nueva and not seguido and bpy.context.scene.get("rivet_nueva") != str(nueva):
            _a_un_lado(lugar, toma)
            _vacio()
            nuevo = True
    else:
        _vacio()
        nuevo = True
    sc = bpy.context.scene
    # abriste el .blend con otro nombre de toma (se renombró o es copia): lo suyo pasa al nombre nuevo
    if not nuevo:
        x = sc.get("rivet_blend")
        if isinstance(x, str) and "|" in x and x.split("|", 1)[1] != str(toma):
            _migrar_nombre(x.split("|", 1)[1], str(toma))
    sc["rivet_blend"] = "%s|%s" % (lugar, toma)
    sc["rivet_lugar"] = str(lugar)
    sc["rivet_toma_vivo"] = str(toma)
    if nueva:
        sc["rivet_nueva"] = str(nueva)
    faltaba = False
    if nuevo:
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with callado():
            bpy.ops.wm.save_as_mainfile(filepath=destino)
        # ya tenía archivo y alguien lo borró a mano (no rivet): se avisa en rivet
        faltaba = _clave(lugar, toma) in _vistos()
    _anotar_visto(lugar, toma, True)
    r = {"blend": destino, "nuevo": nuevo, "copia": copia, "cambio": True, "faltaba": faltaba}
    if seguido and seguido.get("movido"):
        # el .blend vino de la toma con su nombre de antes (o es copia de otra): no es trabajo nuevo de Blender
        r["renombrado"] = not seguido.get("copiado")
        r["copiado"] = bool(seguido.get("copiado"))
    return r


# ---------------------------------------------------------------- tomas que ya tuvieron .blend
# (para saber si un .blend que falta lo borraste a mano; los que borra rivet se quitan de aquí)
def _vistos_ruta():
    return os.path.join(carpeta(), "vistos.json")


def _clave(lugar, toma):
    return "%s|%s" % (tomas.limpio(lugar), tomas.limpio(toma))


def _vistos():
    try:
        with open(_vistos_ruta(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _anotar_visto(lugar, toma, si):
    d = _vistos()
    k = _clave(lugar, toma)
    if si:
        d[k] = int(time.time())
    else:
        d.pop(k, None)
    try:
        os.makedirs(carpeta(), exist_ok=True)
        with open(_vistos_ruta(), "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError as e:
        print("rivet: vistos", e)


def existe(lugar, toma):
    return bool(lugar and toma) and os.path.exists(ruta(lugar, toma))


def a_papelera(lugar, toma):
    """Borraste la toma en rivet y dijiste que también su .blend: se MUEVE a Documentos/rivet/blender/papelera
    (no se borra; de ahí lo puedes sacar). Si estaba abierto, antes se guarda y Blender queda en un archivo vacío."""
    p = ruta(lugar, toma)
    if not os.path.exists(p):
        _anotar_visto(lugar, toma, False)
        return {"movido": False, "existia": False}
    abierto = de_rivet() == (str(lugar), str(toma))
    if abierto:
        with callado():
            bpy.ops.wm.save_mainfile()
        _vacio()
    dest_dir = os.path.join(carpeta(), "papelera", tomas.limpio(lugar))
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, "%s %s.blend" % (tomas.limpio(toma), time.strftime("%Y-%m-%d %H.%M.%S")))
    os.replace(p, dest)
    if os.path.exists(p + "1"):
        try:
            os.replace(p + "1", dest + "1")
        except OSError:
            pass
    _anotar_visto(lugar, toma, False)
    if es_rig(toma):
        rig = str(toma)[len(RIG):]
        for k, v in list(_rig_ids(lugar).items()):
            if v == rig:
                _rig_id_anotar(lugar, k, None)
    return {"movido": True, "existia": True, "abierto": abierto, "papelera": dest}


def guardar(toma=None):
    """rivet guardó: se guarda también el .blend de la toma (solo si es el de esa toma)."""
    r = de_rivet()
    if not r or not bpy.data.filepath or (toma and r[1] != toma):
        return False
    with callado():
        bpy.ops.wm.save_mainfile()
    return True


def revisar_recuperar():
    """En el compañero (Trabajos › Tomas) elegiste una versión de este .blend: el compañero ya la puso en el disco
    (y guardó antes lo de ahora); aquí solo se recarga. Lo que hubiera sin guardar se guarda antes como copia."""
    p = os.path.join(carpeta(), ".recuperar.json")
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    try:
        os.remove(p)
    except OSError:
        pass
    blend = str(d.get("blend") or "") if isinstance(d, dict) else ""
    try:
        fresco = time.time() - float(d.get("cuando") or 0) < 120
    except (TypeError, ValueError):
        fresco = False
    if not (fresco and blend and bpy.data.filepath):
        return None
    base = os.path.realpath(carpeta())
    real = os.path.realpath(blend)
    if not real.startswith(base + os.sep) or real != os.path.realpath(bpy.data.filepath) or not os.path.exists(real):
        return None
    copia = None
    if bpy.data.is_dirty:
        c = os.path.join(carpeta(), "copias")
        os.makedirs(c, exist_ok=True)
        nombre = os.path.splitext(os.path.basename(real))[0]
        copia = os.path.join(c, "%s sin guardar %s.blend" % (nombre, time.strftime("%Y-%m-%d %H.%M.%S")))
        with callado():
            bpy.ops.wm.save_as_mainfile(filepath=copia, copy=True)
    ventanas = bpy.context.window_manager.windows
    with callado():
        if ventanas:
            with bpy.context.temp_override(window=ventanas[0]):
                bpy.ops.wm.revert_mainfile()
        else:
            bpy.ops.wm.revert_mainfile()
    print("rivet: recargué la versión elegida en el compañero", ("(lo de antes: %s)" % copia) if copia else "")
    return copia or True