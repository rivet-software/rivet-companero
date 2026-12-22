# rivet · servidor chiquito para que rivet (en Roblox Studio) hable con Blender.
# Seguridad:
#   · Solo escucha en 127.0.0.1 (tu propia compu). Nadie de internet ni de tu red puede entrar.
#   · Solo hace caso a quien traiga el código de emparejamiento que sale en el panel de rivet en Blender.
#   · No acepta peticiones de páginas web (traen "Origin"): las rechaza aunque traigan el código.
#   · No corre código que le manden: solo recibe datos (claves, huesos) y los pone en la escena.
# Blender no deja tocar la escena desde otro hilo: cada pedido se forma en una cola y lo atiende el
# hilo principal con un temporizador (bpy.app.timers), y la respuesta regresa cuando termina.
import json
import queue
import secrets
import threading
import time
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bpy

from .idioma import T

PUERTO = 34875
MAX_CUERPO = 64 * 1024 * 1024
VERSION = "8"

estado = {"servidor": None, "hilo": None, "codigo": "", "error": "", "ultimo": "", "rev": 0, "aplicando": False}
_cola = queue.Queue()
_rutas = {}


def ruta(nombre):
    def poner(fn):
        _rutas[nombre] = fn
        return fn
    return poner


def anotar(texto):
    estado["ultimo"] = time.strftime("%H:%M:%S ") + texto


def con_ventana(fn, *args):
    """Corre fn con una ventana activa. Al abrir otro .blend desde el temporizador, Blender se queda sin ventana hasta
    la siguiente vuelta, y entonces no hay selected_objects ni se puede cambiar de modo (para armar los huesos)."""
    if bpy.context.window is None:
        ventanas = bpy.context.window_manager.windows
        if len(ventanas):
            with bpy.context.temp_override(window=ventanas[0]):
                return fn(*args)
    return fn(*args)


def atender_cola():
    """Lo llama Blender en su hilo principal (temporizador). Regresa en cuántos segundos volver.
    Mientras rivet esté hablando (en vivo) vuelve casi de inmediato, para que no haya retraso; sin nadie, cada 0.1 s."""
    hubo = False
    for _ in range(8):
        try:
            trabajo = _cola.get_nowait()
        except queue.Empty:
            break
        fn, args, listo, caja = trabajo
        if caja.get("cancelado"):
            # rivet ya se cansó de esperar este pedido: no se aplica tarde (cambiaba la escena sin que nadie lo viera)
            listo.set()
            continue
        try:
            estado["aplicando"] = True
            caja["r"] = con_ventana(fn, *args)
        except Exception as e:  # noqa: BLE001 — el error se le manda a rivet tal cual
            caja["e"] = str(e) or e.__class__.__name__
        finally:
            estado["aplicando"] = False
            listo.set()
            hubo = True
    ahora = time.monotonic()
    if hubo:
        estado["activo_hasta"] = ahora + 2.0
    return 0.008 if ahora < estado.get("activo_hasta", 0) else 0.1


def en_blender(fn, *args, espera=120):
    listo = threading.Event()
    caja = {}
    _cola.put((fn, args, listo, caja))
    if not listo.wait(espera):
        caja["cancelado"] = True
        raise TimeoutError("Blender está ocupado")
    if "e" in caja:
        raise RuntimeError(caja["e"])
    return caja.get("r")


class Manejador(BaseHTTPRequestHandler):
    server_version = "rivet-blender"

    def log_message(self, *a):
        pass

    def responder(self, codigo, datos):
        cuerpo = json.dumps(datos).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def permitido(self):
        if self.headers.get("Origin") or self.headers.get("Sec-Fetch-Mode"):
            return "navegador"
        # (una página que se disfraza de 127.0.0.1 con otro nombre no entra)
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host and host not in ("127.0.0.1", "localhost", "::1"):
            return "navegador"
        c = self.headers.get("X-Rivet-Codigo")
        if c is None:
            return "codigo"
        return revisar_codigo(c)

    def atender(self, cuerpo):
        motivo = self.permitido()
        if motivo:
            return self.responder(403, {"ok": False, "error": motivo})
        camino, _, consulta = self.path.partition("?")
        args = {}
        for par in consulta.split("&"):
            if "=" in par:
                k, v = par.split("=", 1)
                from urllib.parse import unquote
                args[unquote(k)] = unquote(v)
        fn = _rutas.get(camino)
        if not fn:
            return self.responder(404, {"ok": False, "error": "no_existe"})
        try:
            r = fn(args, cuerpo)
            r = r if isinstance(r, dict) else {}
            r.setdefault("ok", True)
            return self.responder(200, r)
        except Exception as e:  # noqa: BLE001
            anotar(T("error:") + " " + str(e))
            return self.responder(500, {"ok": False, "error": str(e)})

    def do_GET(self):
        if self.path.partition("?")[0] == "/ws":
            from . import ws
            return ws.aceptar(self)
        self.atender(None)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.responder(400, {"ok": False, "error": "largo"})
        if n > MAX_CUERPO or n < 0:
            return self.responder(413, {"ok": False, "error": "muy_grande"})
        # primero quién es (antes se leía y se armaba el JSON de cualquiera, también de una página web)
        motivo = self.permitido()
        if motivo:
            return self.responder(403, {"ok": False, "error": motivo})
        crudo = self.rfile.read(n) if n > 0 else b""
        try:
            cuerpo = json.loads(crudo.decode("utf-8")) if crudo else {}
        except (ValueError, RecursionError):
            return self.responder(400, {"ok": False, "error": "json"})
        # Roblox manda una tabla vacía como []
        if cuerpo == []:
            cuerpo = {}
        self.atender(cuerpo)


_malos = {"n": 0, "hasta": 0.0, "candado": threading.Lock()}


def revisar_codigo(c):
    """None si el código está bien. Los primeros 5 malos pasan; después cada uno hace esperar el doble (1 s, 2 s…
    hasta 1 minuto) y mientras tanto no se acepta ninguno: nadie puede probar el millón de códigos."""
    with _malos["candado"]:
        if time.monotonic() < _malos["hasta"]:
            return "espera"
        if not estado["codigo"] or not hmac.compare_digest(str(c).encode(), estado["codigo"].encode()):
            _malos["n"] += 1
            if _malos["n"] >= 5:
                _malos["hasta"] = time.monotonic() + min(2 ** (_malos["n"] - 5), 60)
            return "codigo"
        _malos["n"] = 0
    return None


def codigo_nuevo():
    # 6 letras y números fáciles de leer (sin 0/O ni 1/I)
    abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(abc) for _ in range(6))


def prender(codigo):
    from . import ws
    ws.estado["codigo"] = codigo
    estado["codigo"] = codigo
    if estado["servidor"]:
        return True
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    except OSError as e:
        estado["error"] = T("El puerto {} está ocupado (¿otro Blender abierto con rivet?):", PUERTO) + " " + str(e)
        return False
    srv.daemon_threads = True
    h = threading.Thread(target=srv.serve_forever, name="rivet-blender", daemon=True)
    h.start()
    estado.update(servidor=srv, hilo=h, error="")
    anotar(T("esperando a rivet"))
    return True


def apagar():
    srv = estado["servidor"]
    if srv:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
    estado.update(servidor=None, hilo=None)
    try:
        from . import ws
        ws.apagar()
    except Exception:
        pass
