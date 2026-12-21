# rivet a Blender · idiomas
# Los textos se escriben en español y se buscan en textos.json (junto a este archivo).
# "Automático": el idioma de Blender; si Blender está en inglés (como viene de fábrica), el de tu compu
# (o el que elegiste en el rivet compañero). Si no es uno de los 6, inglés. En las preferencias del addon lo cambias.
import json
import os
import sys

import bpy

IDIOMAS = (("es", "Español"), ("en", "English"), ("pt", "Português"), ("fr", "Français"), ("it", "Italiano"), ("ru", "Русский"))
CODIGOS = tuple(c for c, _n in IDIOMAS)
_estado = {"tabla": None, "actual": None, "compu": None}


def tabla():
    if _estado["tabla"] is None:
        try:
            with open(os.path.join(os.path.dirname(__file__), "textos.json"), encoding="utf-8") as f:
                _estado["tabla"] = json.load(f)
        except (OSError, ValueError) as e:
            print("rivet: textos", e)
            _estado["tabla"] = {}
    return _estado["tabla"]


def de_blender():
    try:
        return (bpy.app.translations.locale or "")[:2].lower()
    except AttributeError:
        return ""


def de_la_compu():
    if _estado["compu"]:
        return _estado["compu"]
    c = ""
    try:  # lo que elegiste en el menú Idioma del rivet compañero
        with open(os.path.join(os.path.expanduser("~"), "Documents", "rivet", ".idioma"), encoding="utf-8") as f:
            c = f.read().strip()
    except OSError:
        pass
    if c not in CODIGOS:
        c = ""
        try:
            if sys.platform == "darwin":
                import subprocess
                r = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=3)
                for linea in r.stdout.splitlines():
                    x = linea.strip().strip('",()').lower()[:2]
                    if x.isalpha() and len(x) == 2:
                        c = x
                        break
            elif sys.platform == "win32":
                import ctypes
                import locale
                c = (locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "") or "")[:2].lower()
            else:
                c = (os.environ.get("LANGUAGE") or os.environ.get("LC_ALL") or os.environ.get("LANG") or "")[:2].lower()
        except Exception as e:  # noqa: BLE001
            print("rivet: idioma de la compu", e)
    _estado["compu"] = c if c in CODIGOS else "en"
    return _estado["compu"]


def automatico():
    b = de_blender()
    if b in CODIGOS and b != "en":
        return b
    return de_la_compu()


def elegido():
    """Lo que dice la preferencia (AUTO si no hay)."""
    try:
        return bpy.context.preferences.addons[__package__].preferences.idioma
    except Exception:  # noqa: BLE001 — sin preferencias todavía (o desde otro hilo)
        return "AUTO"


def actual():
    env = os.environ.get("RIVET_IDIOMA")
    if env in CODIGOS:
        return env
    if _estado["actual"] is None:
        e = elegido()
        _estado["actual"] = e if e in CODIGOS else automatico()
    return _estado["actual"]


def olvidar():
    """Cambiaste el idioma (o el de Blender): se vuelve a decidir."""
    _estado["actual"] = None


def T(s, *v):
    """El texto en el idioma elegido. "{}" se cambia, en orden, por cada valor."""
    r = s
    c = actual()
    if c != "es":
        x = tabla().get(s)
        if x and x.get(c):
            r = x[c]
    if sys.platform != "darwin" and "Cmd+" in r:  # en Windows y Linux es Ctrl
        r = r.replace("Cmd+", "Ctrl+")
    for a in v:
        i = r.find("{}")
        if i < 0:
            break
        r = r[:i] + str(a) + r[i + 2:]
    return r


# ---------------------------------------------------------------- textos de las clases (botones, ayudas, opciones)
def traducir_clase(cls):
    """Pone en el idioma de ahora el nombre, la ayuda y las opciones de un operador o panel (antes de registrarlo)."""
    orig = cls.__dict__.get("_rivet_es")
    if orig is None:
        orig = {"label": cls.__dict__.get("bl_label"), "desc": cls.__dict__.get("bl_description") or (cls.__doc__ or "").strip() or None,
                "props": {}}
        for n, d in list(cls.__dict__.get("__annotations__", {}).items()):
            kw = getattr(d, "keywords", None)
            if isinstance(kw, dict) and any(k in kw for k in ("name", "description", "items")):
                orig["props"][n] = (d.function, dict(kw))
        cls._rivet_es = orig
    if orig["label"]:
        cls.bl_label = T(orig["label"])
    if orig["desc"]:
        cls.bl_description = T(orig["desc"])
    for n, (fn, kw) in orig["props"].items():
        k = dict(kw)
        for campo in ("name", "description"):
            if isinstance(k.get(campo), str):
                k[campo] = T(k[campo])
        if isinstance(k.get("default"), str) and k["default"] in tabla():
            k["default"] = T(k["default"])
        if isinstance(k.get("items"), tuple):
            k["items"] = tuple((it[0], T(it[1]), T(it[2])) + tuple(it[3:]) for it in k["items"])
        cls.__annotations__[n] = fn(**k)
