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
        raise ValueError("Ese archivo no es un respaldo de rivet")
    with open(ruta, encoding="utf-8") as f:
        r = json.load(f)
    datos = r.get("datos") if isinstance(r, dict) else None
    b = datos.get("blender") if isinstance(datos, dict) else None
    if not isinstance(b, dict) or not isinstance(b.get("actores"), list):
        raise ValueError("Este respaldo es de antes de rivet 0.504: abre la toma en rivet y guárdala una vez")
    return b, r


def abrir(ruta):
    """Pone la toma en la escena y la marca como trabajo sin rivet."""
    b, r = leer(ruta)
    b = dict(b)
    b.pop("vivo", None)
    res = animacion.recibir(b)
    sc = bpy.context.scene
    from . import huella  # está en __init__
    sc["rivet_toma_vivo"] = str(b.get("nombre") or r.get("toma") or "")
    sesion.estado["vivo"] = False
    sc["rivet_cerrado"] = time.strftime("%H:%M")
    sc["rivet_sin_rivet"] = time.strftime("%H:%M")
    sc["rivet_motivo"] = "abierta sin rivet"
    sc["rivet_huella_cierre"] = str(huella(None))
    return res, b
