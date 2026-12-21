# rivet · WebSocket: Blender le habla a rivet al instante (rivet abre la conexión una vez y la deja abierta).
# Va en el MISMO puerto que el servidor de siempre (127.0.0.1:34875, ruta /ws), así Studio no pide otro permiso.
# Seguridad (igual que el servidor HTTP):
#   · Solo escucha en 127.0.0.1 (tu propia compu).
#   · Rechaza a los navegadores (traen "Origin").
#   · El primer mensaje tiene que traer tu código de emparejamiento; si no, se cierra.
#   · Solo se mandan avisos y datos de animación; nunca se corre código que llegue.
# Mensajes (JSON en texto):
#   rivet -> Blender: {"tipo":"hola","codigo":…,"rivet":{…}}  ·  {"tipo":"rivet", toma, lugar, sucia, claves}
#   Blender -> rivet: {"tipo":"listo"}  ·  {"tipo":"cambio"} (algo cambió: claves, pose o frame)
#                     {"tipo":"abrir", toma, lugar, claves, cuando}  ·  {"tipo":"adios"}
import base64
import hashlib
import hmac
import json
import struct
import threading
import time

from .idioma import T

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX = 8 * 1024 * 1024

estado = {"codigo": "", "cliente": None, "rivet": {}, "conectado_en": 0.0}
_lock = threading.Lock()
_al_rivet = []  # funciones a llamar (hilo de Blender) cuando rivet cuenta qué toma tiene
_al_conectar = []  # cada conexión nueva (aunque reemplace a otra, como al recargar el plugin)
_al_cerrar = []  # funciones a llamar (en el hilo de Blender) cuando rivet se desconecta
_pendientes = []  # trabajos para el hilo principal (lo atiende el temporizador de __init__)


def _anotar(t):
    try:
        from . import servidor
        servidor.anotar(t)
    except Exception:  # noqa: BLE001
        pass


def conectado():
    return estado["cliente"] is not None


def _leer_exacto(f, n):
    b = f.read(n) if n else b""
    if len(b) < n:
        raise ConnectionError("cerrado")
    return b


def _marco(op, datos):
    n = len(datos)
    if n < 126:
        cab = struct.pack("!BB", 0x80 | op, n)
    elif n < 65536:
        cab = struct.pack("!BBH", 0x80 | op, 126, n)
    else:
        cab = struct.pack("!BBQ", 0x80 | op, 127, n)
    return cab + datos


def _recibir(f):
    """Un mensaje completo: (opcode, bytes)."""
    partes, op0 = [], None
    while True:
        b1, b2 = _leer_exacto(f, 2)
        fin, op = b1 & 0x80, b1 & 0x0F
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", _leer_exacto(f, 2))[0]
        elif n == 127:
            n = struct.unpack("!Q", _leer_exacto(f, 8))[0]
        if n > MAX:
            raise ValueError("muy_grande")
        mascara = _leer_exacto(f, 4) if b2 & 0x80 else None
        d = _leer_exacto(f, n)
        if mascara:
            d = bytes(c ^ mascara[i % 4] for i, c in enumerate(d))
        if op >= 8:  # control: se atiende aparte
            return op, d
        if op != 0:
            op0 = op
        partes.append(d)
        # (un mensaje en muchos pedazos tampoco puede pasar del tope)
        if sum(len(x) for x in partes) > MAX:
            raise ValueError("muy_grande")
        if fin:
            return op0, b"".join(partes)


def enviar(msg):
    """Manda un mensaje a rivet (desde cualquier hilo). False si no hay rivet conectado."""
    c = estado["cliente"]
    if c is None:
        return False
    try:
        with _lock:
            c.sendall(_marco(1, json.dumps(msg).encode("utf-8")))
        return True
    except OSError:
        return False


def aceptar(manejador):
    """Lo llama el servidor HTTP cuando rivet pide /ws: contesta el saludo de WebSocket y se queda atendiendo
    (en el hilo de esa conexión) hasta que rivet se vaya."""
    h = manejador.headers
    if h.get("Origin"):
        manejador.send_response(403)
        manejador.send_header("Content-Length", "0")
        manejador.end_headers()
        return
    clave = h.get("Sec-WebSocket-Key")
    if not clave or "websocket" not in (h.get("Upgrade") or "").lower():
        manejador.send_response(400)
        manejador.send_header("Content-Length", "0")
        manejador.end_headers()
        return
    _anotar(T("rivet pidió la conexión directa"))
    acepta = base64.b64encode(hashlib.sha1((clave + GUID).encode()).digest()).decode()
    manejador.close_connection = True
    s, f = manejador.connection, manejador.rfile
    s.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Accept: %s\r\n\r\n" % acepta).encode())
    _atender(s, f)


def _atender(s, f):
    yo = None
    try:
        s.settimeout(10)
        # lo primero: el código
        op, d = _recibir(f)
        try:
            m = json.loads(d.decode("utf-8"))
        except ValueError:
            m = {}
        c = str(m.get("codigo") or "")
        from . import servidor
        if m.get("tipo") != "hola" or servidor.revisar_codigo(c) is not None:
            _anotar(T("conexión directa: el código no coincide"))
            s.sendall(_marco(8, struct.pack("!H", 1008)))
            return
        s.settimeout(None)
        # una sola conexión: la nueva reemplaza a la vieja
        viejo = estado["cliente"]
        estado["cliente"] = s
        yo = s
        estado["conectado_en"] = time.monotonic()
        if isinstance(m.get("rivet"), dict):
            estado["rivet"] = m["rivet"]
        if viejo is not None:
            try:
                viejo.shutdown(2)
            except OSError:
                pass
        enviar({"tipo": "listo"})
        _anotar(T("conexión directa con rivet lista"))
        for fn in _al_conectar:
            _pendientes.append(fn)
        for fn in _al_rivet:
            _pendientes.append(fn)
        while True:
            op, d = _recibir(f)
            if op == 8:
                break
            if op == 9:
                with _lock:
                    s.sendall(_marco(10, d))
                continue
            if op != 1:
                continue
            try:
                m = json.loads(d.decode("utf-8"))
            except ValueError:
                continue
            # cualquier mensaje de rivet cuenta como que sigue vivo (al reproducir en sincronía rivet no pide /frame
            # ni /pose: a los 45 s Blender lo daba por cerrado y bloqueaba la toma)
            try:
                from . import sesion
                sesion.latido()
            except Exception:  # noqa: BLE001
                pass
            if m.get("tipo") == "rivet":
                estado["rivet"] = {k: m.get(k) for k in ("toma", "lugar", "lugarNombre", "sucia", "vivo", "camRivet", "camBlender", "rig", "verComo",
                                                       "antes", "copiarDe", "rid", "nueva")}
                for fn in _al_rivet:
                    _pendientes.append(fn)
            elif m.get("tipo") in _al_mensaje:
                # play, pausa o salto que le diste en rivet: se hace en el hilo de Blender
                _pendientes.append(lambda fn=_al_mensaje[m["tipo"]], m=m: fn(m))
    except (OSError, ValueError, ConnectionError):
        pass
    finally:
        if yo is not None and estado["cliente"] is yo:
            estado["cliente"] = None
            estado["rivet_antes"] = estado.get("rivet") or {}  # lo último que contó rivet (¿tenía cambios sin guardar?)
            estado["rivet"] = {}
            for fn in _al_cerrar:
                _pendientes.append(fn)


def apagar():
    enviar({"tipo": "adios"})
    c = estado["cliente"]
    if c is not None:
        # (lo mismo que cuando rivet se desconecta solo: antes, al apagar a mano, no se guardaba lo último de
        # rivet ni se avisaba a los paneles)
        estado["rivet_antes"] = estado.get("rivet") or {}
        for fn in _al_cerrar:
            _pendientes.append(fn)
    estado.update(cliente=None, rivet={})
    if c is not None:
        try:
            c.shutdown(2)
        except OSError:
            pass


# ---------------------------------------------------------------- "algo cambió": con freno (máximo ~30 por segundo)
_cambio = {"pendiente": False, "ultimo": 0.0}


_al_mensaje = {}  # tipo -> fn(mensaje), en el hilo de Blender


def avisar_cambio():
    if estado["cliente"] is not None:
        _cambio["pendiente"] = True


def atender():
    """Lo llama el temporizador de Blender (hilo principal)."""
    while _pendientes:
        fn = _pendientes.pop(0)
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            print("rivet: ws", e)
    ahora = time.monotonic()
    if _cambio["pendiente"] and ahora - _cambio["ultimo"] >= 0.033:
        _cambio["pendiente"] = False
        _cambio["ultimo"] = ahora
        enviar({"tipo": "cambio"})
