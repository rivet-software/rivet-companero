# rivet · compañero
# Un programa chico que corre en TU computadora para que rivet (el plugin de Roblox Studio) pueda guardar
# respaldos y archivos en una carpeta tuya. Un plugin de Roblox no puede escribir en tu disco: este programa sí.
#
# Seguridad:
#   · Solo escucha en 127.0.0.1 (tu propia compu). Nadie de internet ni de tu red puede entrar.
#   · Solo hace caso a quien tenga el código de emparejamiento que este programa te muestra.
#   · No acepta peticiones de páginas web (navegadores): las rechaza aunque traigan el código.
#   · Solo lee y escribe dentro de su carpeta (Documentos/rivet). No corre comandos.
#
# Cómo se usa: python3 rivet_companero.py   (déjalo abierto mientras usas rivet; Ctrl+C lo cierra)
import json, os, re, secrets, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1"
PUERTO = 34873
MAX_CUERPO = 64 * 1024 * 1024
# cuántas copias se quedan por toma, según el tipo
CUANTOS = {"guardado": 30, "automatica": 2, "critica": 10}


def tipo_de(nombre):
    for t in CUANTOS:
        if nombre.endswith(" " + t + ".json"):
            return t
    return "guardado"  # las de antes no traían tipo  # respaldos que se guardan por toma (los más viejos se borran)

CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "rivet")
if len(sys.argv) > 1 and sys.argv[1].startswith("--carpeta="):
    CARPETA = os.path.abspath(sys.argv[1].split("=", 1)[1])
RESPALDOS = os.path.join(CARPETA, "respaldos")
EXPORTADOS = os.path.join(CARPETA, "exportados")
AJUSTES = os.path.join(CARPETA, ".companero.json")


def limpio(nombre, maximo=80):
    n = re.sub(r"[^\w\- .()]", "_", str(nombre), flags=re.UNICODE).replace("..", "_").strip(" .")
    return (n or "sin_nombre")[:maximo]


def dentro(base, ruta):
    base = os.path.realpath(base)
    r = os.path.realpath(ruta)
    return r == base or r.startswith(base + os.sep)


def cargar_codigo():
    os.makedirs(CARPETA, exist_ok=True)
    try:
        with open(AJUSTES, "r", encoding="utf-8") as f:
            c = json.load(f).get("codigo")
            if isinstance(c, str) and len(c) == 6:
                return c
    except Exception:
        pass
    c = "%06d" % secrets.randbelow(1000000)
    with open(AJUSTES, "w", encoding="utf-8") as f:
        json.dump({"codigo": c}, f)
    try:
        os.chmod(AJUSTES, 0o600)
    except Exception:
        pass
    return c


CODIGO = cargar_codigo()


class Manejador(BaseHTTPRequestHandler):
    server_version = "rivet-companero"

    def log_message(self, fmt, *args):
        pass

    def responder(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def permitido(self):
        # 1. solo direcciones de esta compu (evita que una página cambie la dirección por otra: DNS rebinding)
        host = (self.headers.get("Host") or "").lower()
        if host not in ("127.0.0.1:%d" % PUERTO, "localhost:%d" % PUERTO):
            return False, "host"
        # 2. los navegadores siempre mandan Origin o Sec-Fetch-*; Roblox Studio no. Una página web no entra.
        if self.headers.get("Origin") or self.headers.get("Sec-Fetch-Mode") or self.headers.get("Sec-Fetch-Site"):
            return False, "navegador"
        # 3. el código de emparejamiento
        if not secrets.compare_digest(self.headers.get("X-Rivet-Codigo") or "", CODIGO):
            return False, "codigo"
        return True, None

    def leer(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_CUERPO:
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return None

    def do_OPTIONS(self):
        # sin CORS: el navegador no puede ni preguntar
        self.send_response(403)
        self.end_headers()

    def do_GET(self):
        ok, por = self.permitido()
        if not ok:
            return self.responder(403, {"ok": False, "error": por})
        ruta = self.path.split("?", 1)[0]
        if ruta == "/hola":
            return self.responder(200, {"ok": True, "nombre": "rivet-companero", "version": VERSION, "carpeta": CARPETA})
        return self.responder(404, {"ok": False, "error": "no existe"})

    def do_POST(self):
        ok, por = self.permitido()
        if not ok:
            return self.responder(403, {"ok": False, "error": por})
        ruta = self.path.split("?", 1)[0]
        d = self.leer()
        if not isinstance(d, dict):
            return self.responder(400, {"ok": False, "error": "datos"})
        try:
            if ruta == "/respaldo":
                return self.respaldo(d)
            if ruta == "/lista":
                return self.lista(d)
            if ruta == "/traer":
                return self.traer(d)
            if ruta == "/archivo":
                return self.archivo(d)
        except Exception as e:
            return self.responder(500, {"ok": False, "error": str(e)[:200]})
        return self.responder(404, {"ok": False, "error": "no existe"})

    # respaldo de una toma: respaldos/<lugar>/<toma>/<fecha> <tipo>.json
    # tipo: guardado (lo guardaste tú), automatica (cada pocos minutos), critica (sobrecarga, congelón, cierre)
    def respaldo(self, d):
        lugar, toma = limpio(d.get("lugar", "lugar")), limpio(d.get("toma", "toma"))
        carpeta = os.path.join(RESPALDOS, lugar, toma)
        if not dentro(RESPALDOS, carpeta):
            return self.responder(400, {"ok": False, "error": "ruta"})
        os.makedirs(carpeta, exist_ok=True)
        ahora = time.time()
        tipo = d.get("tipo") if d.get("tipo") in CUANTOS else "guardado"
        nombre = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(ahora)) + (".%03d" % int((ahora % 1) * 1000)) + " " + tipo + ".json"
        final = os.path.join(carpeta, nombre)
        tmp = final + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "lugar": d.get("lugar"), "toma": d.get("toma"), "motivo": d.get("motivo"), "tipo": tipo,
                       "cuando": time.time(), "datos": d.get("datos")}, f, ensure_ascii=False)
        os.replace(tmp, final)  # se escribe completo o no se escribe
        # cada tipo se guarda aparte: las automáticas se van reemplazando, las tuyas duran más
        viejos = sorted(x for x in os.listdir(carpeta) if x.endswith(".json") and tipo_de(x) == tipo)
        for x in viejos[:-CUANTOS[tipo]]:
            try:
                os.remove(os.path.join(carpeta, x))
            except Exception:
                pass
        return self.responder(200, {"ok": True, "archivo": os.path.relpath(final, RESPALDOS)})

    def lista(self, d):
        lugar = limpio(d.get("lugar", "lugar"))
        base = os.path.join(RESPALDOS, lugar)
        out = []
        if os.path.isdir(base):
            for toma in sorted(os.listdir(base)):
                c = os.path.join(base, toma)
                if not os.path.isdir(c):
                    continue
                for x in sorted(os.listdir(c), reverse=True):
                    if x.endswith(".json"):
                        p = os.path.join(c, x)
                        out.append({"ruta": os.path.relpath(p, RESPALDOS), "toma": toma, "fecha": x[:19], "tipo": tipo_de(x), "kb": os.path.getsize(p) // 1024})
        return self.responder(200, {"ok": True, "respaldos": out[:300]})

    def traer(self, d):
        p = os.path.join(RESPALDOS, str(d.get("ruta", "")))
        if not dentro(RESPALDOS, p) or not p.endswith(".json") or not os.path.isfile(p):
            return self.responder(404, {"ok": False, "error": "no existe"})
        with open(p, "r", encoding="utf-8") as f:
            return self.responder(200, {"ok": True, "respaldo": json.load(f)})

    # un archivo exportado (por ejemplo el script de Blender): exportados/<nombre>
    def archivo(self, d):
        nombre = limpio(d.get("nombre", "archivo"), 120)
        if not re.search(r"\.(py|bvh|txt|json|csv)$", nombre, re.I):
            return self.responder(400, {"ok": False, "error": "tipo"})
        os.makedirs(EXPORTADOS, exist_ok=True)
        p = os.path.join(EXPORTADOS, nombre)
        if not dentro(EXPORTADOS, p):
            return self.responder(400, {"ok": False, "error": "ruta"})
        with open(p, "w", encoding="utf-8") as f:
            f.write(str(d.get("contenido", "")))
        return self.responder(200, {"ok": True, "ruta": p})


def main():
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    except OSError:
        print("El puerto %d ya está ocupado: ¿ya tienes otro compañero abierto?" % PUERTO)
        sys.exit(1)
    print("rivet · compañero listo")
    print("  Tu código de emparejamiento:  %s" % CODIGO)
    print("  Escríbelo en rivet (Entregar › Respaldos en tu disco). Solo se pide una vez.")
    print("  Tus respaldos van a:  %s" % RESPALDOS)
    print("  Déjalo abierto mientras usas rivet. Ctrl+C lo cierra.")
    sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
