# rivet · un .blend por toma.
# Cada toma de rivet tiene su propio archivo: Documentos/rivet/blender/<place>/<toma>.blend (se crea solo).
#   · Cuando rivet manda una toma (o la abres con "Abrir toma de rivet…"), Blender guarda el .blend que tenías y abre
#     el de esa toma. Si todavía no existe, empieza uno vacío y lo guarda ahí.
#   · Lo que agregues en ese .blend (luces, cámaras, fondo) se queda para la próxima vez.
#   · Tu .blend propio (que no es de rivet) nunca se pierde: si tenía cambios sin guardar, se guarda una COPIA en
#     Documentos/rivet/blender/copias/ (tu archivo original no se toca).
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


def ruta(lugar, toma):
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


def asegurar(lugar, toma):
    """Que el .blend abierto sea el de esta toma. Regresa qué pasó (para avisar)."""
    if not lugar or not toma:
        return {}
    destino = ruta(lugar, toma)
    if de_rivet() == (str(lugar), str(toma)):
        return {"blend": bpy.data.filepath or destino}
    copia = _a_salvo()
    if os.path.exists(destino):
        bpy.ops.wm.open_mainfile(filepath=destino)
        nuevo = False
    else:
        bpy.ops.wm.read_homefile(use_empty=True)
        nuevo = True
    sc = bpy.context.scene
    sc["rivet_blend"] = "%s|%s" % (lugar, toma)
    sc["rivet_lugar"] = str(lugar)
    sc["rivet_toma_vivo"] = str(toma)
    if nuevo:
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with callado():
            bpy.ops.wm.save_as_mainfile(filepath=destino)
    return {"blend": destino, "nuevo": nuevo, "copia": copia, "cambio": True}


def guardar(toma=None):
    """rivet guardó: se guarda también el .blend de la toma (solo si es el de esa toma)."""
    r = de_rivet()
    if not r or not bpy.data.filepath or (toma and r[1] != toma):
        return False
    with callado():
        bpy.ops.wm.save_mainfile()
    return True
