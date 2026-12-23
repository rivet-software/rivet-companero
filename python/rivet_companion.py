# rivet companion (compañero, compagnon…): la versión en Python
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
import base64, hashlib, json, os, re, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "7"
# la versión publicada (la de la página oficial): rivet la compara con la más nueva para avisarte si hay una nueva
LANZAMIENTO = "1.4"
PUERTO = 34873
MAX_CUERPO = 64 * 1024 * 1024
CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "rivet")
if len(sys.argv) > 1 and sys.argv[1].startswith("--carpeta="):
    CARPETA = os.path.abspath(sys.argv[1].split("=", 1)[1])
RESPALDOS = os.path.join(CARPETA, "respaldos")
EXPORTADOS = os.path.join(CARPETA, "exportados")
BIBLIOTECA = os.path.join(CARPETA, "biblioteca")
RECETAS = os.path.join(CARPETA, "recetas")
AJUSTES = os.path.join(CARPETA, ".companero.json")


# cada tipo de respaldo vive en su propia subcarpeta de la toma, y guarda su propia cantidad
TIPOS = {
    "guardado":   ("Guardados", 30),     # los que guardaste tú
    "automatica": ("Automáticos", 10),   # cada pocos minutos; se van reemplazando
    "critica":    ("Críticos", 10),      # sobrecarga, congelón, cerrar sin guardar
}
CARPETA_TIPO = {v[0]: k for k, v in TIPOS.items()}


def tipo_viejo(nombre):
    # los respaldos de antes vivían sueltos en la carpeta de la toma, a veces con el tipo al final del nombre
    for t in TIPOS:
        if nombre.endswith(" " + t + ".json"):
            return t
    return "guardado"


def acomodar(carpeta):
    # mueve los respaldos sueltos de antes a su subcarpeta
    for x in os.listdir(carpeta):
        p = os.path.join(carpeta, x)
        if x.endswith(".json") and os.path.isfile(p):
            t = tipo_viejo(x)
            sub = os.path.join(carpeta, TIPOS[t][0])
            os.makedirs(sub, exist_ok=True)
            try:
                os.replace(p, os.path.join(sub, x[:23] + ".json"))
            except Exception:
                pass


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
CANDADO = threading.Lock()
MALOS = {"n": 0, "hasta": 0.0}


class Manejador(BaseHTTPRequestHandler):
    server_version = "rivet-companero"
    # una conexión que no termina de mandar su pedido se corta a los 30 s (no se queda esperando para siempre)
    timeout = 30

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
        # 3. el código de emparejamiento. Los primeros 5 malos pasan; después cada uno hace esperar el doble
        #    (1 s, 2 s, 4 s… hasta 1 minuto) y mientras tanto no se acepta ninguno: nadie puede probarlos todos.
        cod = self.headers.get("X-Rivet-Codigo")
        if cod is None:
            return False, "codigo"
        with CANDADO:
            if time.monotonic() < MALOS["hasta"]:
                return False, "espera"
            if not secrets.compare_digest(cod, CODIGO):
                MALOS["n"] += 1
                if MALOS["n"] >= 5:
                    MALOS["hasta"] = time.monotonic() + min(2 ** (MALOS["n"] - 5), 60)
                return False, "codigo"
            MALOS["n"] = 0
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
            return self.responder(200, {"ok": True, "nombre": "rivet-companero", "version": VERSION, "lanzamiento": LANZAMIENTO, "carpeta": CARPETA, "oficial": OFICIAL, "funciones": ["biblioteca", "recetas", "studio"]})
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
            if ruta == "/studio":
                return self.studio(d)
            if ruta == "/lista":
                return self.lista(d)
            if ruta == "/traer":
                return self.traer(d)
            if ruta == "/archivo":
                return self.archivo(d)
            if ruta == "/blender":
                return self.blender(d)
            if ruta == "/blenderTomas":
                return self.blender_tomas(d)
            if ruta == "/biblioteca":
                return self.biblioteca(d)
            if ruta == "/recetas":
                return self.recetas(d)
        except Exception as e:
            return self.responder(500, {"ok": False, "error": str(e)[:200]})
        return self.responder(404, {"ok": False, "error": "no existe"})

    # respaldo de una toma: respaldos/<lugar>/<toma>/<Guardados|Automáticos|Críticos>/<fecha>.json
    def respaldo(self, d):
        lugar, toma = limpio(d.get("lugar", "lugar")), limpio(d.get("toma", "toma"))
        tipo = d.get("tipo") if d.get("tipo") in TIPOS else "guardado"
        base = os.path.join(RESPALDOS, lugar, toma)
        carpeta = os.path.join(base, TIPOS[tipo][0])
        if not dentro(RESPALDOS, carpeta):
            return self.responder(400, {"ok": False, "error": "ruta"})
        os.makedirs(carpeta, exist_ok=True)
        acomodar(base)
        ahora = time.time()
        nombre = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(ahora)) + (".%03d" % int((ahora % 1) * 1000)) + ".json"
        final = os.path.join(carpeta, nombre)
        tmp = final + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "lugar": d.get("lugar"), "toma": d.get("toma"), "motivo": d.get("motivo"), "tipo": tipo,
                       "cuando": time.time(), "datos": d.get("datos")}, f, ensure_ascii=False)
        os.replace(tmp, final)  # se escribe completo o no se escribe
        viejos = sorted(x for x in os.listdir(carpeta) if x.endswith(".json"))
        for x in viejos[:-TIPOS[tipo][1]]:
            try:
                os.remove(os.path.join(carpeta, x))
            except Exception:
                pass
        return self.responder(200, {"ok": True, "archivo": "/".join([lugar, toma, TIPOS[tipo][0], nombre])})

    # qué tomas y rigs tiene tu lugar ahora (solo nombres), para que la app ponga aparte los que ya no existen
    def studio(self, d):
        base = os.path.join(RESPALDOS, limpio(d.get("lugar", "lugar")))
        if not dentro(RESPALDOS, base):
            return self.responder(400, {"ok": False, "error": "ruta"})
        os.makedirs(base, exist_ok=True)
        j = {"cuando": time.time()}
        for k in ("tomas", "rigs"):
            if isinstance(d.get(k), list):
                j[k] = [limpio(x) for x in d[k][:5000] if isinstance(x, str)]
        p = os.path.join(base, ".studio.json")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False)
        os.replace(p + ".tmp", p)
        return self.responder(200, {"ok": True})

    def lista(self, d):
        lugar = limpio(d.get("lugar", "lugar"))
        base = os.path.join(RESPALDOS, lugar)
        out = []
        if os.path.isdir(base):
            for toma in sorted(os.listdir(base)):
                c = os.path.join(base, toma)
                if not os.path.isdir(c):
                    continue
                acomodar(c)
                for tipo, (sub, _) in TIPOS.items():
                    cs = os.path.join(c, sub)
                    if not os.path.isdir(cs):
                        continue
                    for x in sorted(os.listdir(cs), reverse=True):
                        if x.endswith(".json"):
                            p = os.path.join(cs, x)
                            out.append({"ruta": "/".join([lugar, toma, sub, x]), "toma": toma, "fecha": x[:19],
                                        "tipo": tipo, "kb": os.path.getsize(p) // 1024})
        out.sort(key=lambda r: r["ruta"].rsplit("/", 1)[-1], reverse=True)
        return self.responder(200, {"ok": True, "respaldos": out[:300]})

    def traer(self, d):
        # exactamente "lugar/toma/<subcarpeta de tipo>/archivo.json", cada parte ya limpia
        partes = str(d.get("ruta", "")).split("/")
        if (len(partes) != 4 or any(not x or ".." in x or x != limpio(x, 200) for x in partes)
                or partes[2] not in CARPETA_TIPO or not partes[3].endswith(".json")):
            return self.responder(404, {"ok": False, "error": "no existe"})
        p = os.path.join(RESPALDOS, *partes)
        if not dentro(RESPALDOS, p) or not os.path.isfile(p):
            return self.responder(404, {"ok": False, "error": "no existe"})
        with open(p, "r", encoding="utf-8") as f:
            return self.responder(200, {"ok": True, "respaldo": json.load(f)})

    # lo último que guardaste en Blender para una toma (el addon lo deja en respaldos/<lugar>/<toma>/Blender/)
    def blender(self, d):
        c = os.path.join(RESPALDOS, limpio(d.get("lugar", "lugar")), limpio(d.get("toma", "toma")), "Blender")
        if not dentro(RESPALDOS, c) or not os.path.isdir(c):
            return self.responder(200, {"ok": True, "hay": False})
        xs = sorted(x for x in os.listdir(c) if x.endswith(".json"))
        if not xs:
            return self.responder(200, {"ok": True, "hay": False})
        with open(os.path.join(c, xs[-1]), "r", encoding="utf-8") as f:
            return self.responder(200, {"ok": True, "hay": True, "archivo": xs[-1], "blender": json.load(f)})

    # qué tomas de este lugar tienen algo guardado en Blender (rivet ve cuáles no tiene: tomas nuevas hechas en Blender)
    def blender_tomas(self, d):
        base = os.path.join(RESPALDOS, limpio(d.get("lugar", "lugar")))
        out = []
        if dentro(RESPALDOS, base) and os.path.isdir(base):
            for toma in sorted(os.listdir(base)):
                c = os.path.join(base, toma, "Blender")
                if os.path.isdir(c):
                    xs = sorted(x for x in os.listdir(c) if x.endswith(".json"))
                    if xs:
                        out.append({"toma": toma, "archivo": xs[-1]})
        return self.responder(200, {"ok": True, "tomas": out[:200]})

    # tu biblioteca de modelos ya rigueados: biblioteca/<nombre>.rbxm (+ <nombre>.json con lo que es)
    # recetas de rivet: recetas/<nombre>.receta (JSON con su autor). Para compartir: manda el archivo;
    # para importar: ponlo en esa carpeta y sale en rivet
    def recetas(self, d):
        os.makedirs(RECETAS, exist_ok=True)
        nombre = limpio(d.get("nombre", "receta"), 80)
        archivo = os.path.join(RECETAS, nombre + ".receta")
        if not dentro(RECETAS, archivo):
            return self.responder(400, {"ok": False, "error": "ruta"})
        accion = d.get("accion", "lista")
        if accion == "guardar":
            r = d.get("receta")
            if not isinstance(r, dict):
                return self.responder(400, {"ok": False, "error": "datos"})
            texto = json.dumps(r, ensure_ascii=False, indent=2, sort_keys=True)
            if len(texto) > 2 * 1024 * 1024:
                return self.responder(400, {"ok": False, "error": "grande"})
            with open(archivo + ".tmp", "w", encoding="utf-8") as f:
                f.write(texto)
            os.replace(archivo + ".tmp", archivo)
            return self.responder(200, {"ok": True, "nombre": nombre, "ruta": archivo})
        if accion == "traer":
            try:
                with open(archivo, "r", encoding="utf-8") as f:
                    r = json.load(f)
            except Exception:
                return self.responder(404, {"ok": False, "error": "no existe"})
            return self.responder(200, {"ok": True, "nombre": nombre, "receta": r})
        if accion == "borrar":
            pap = os.path.join(RECETAS, "papelera")
            os.makedirs(pap, exist_ok=True)
            if os.path.isfile(archivo):
                os.replace(archivo, os.path.join(pap, "%s %s.receta" % (nombre, time.strftime("%Y-%m-%d %H.%M.%S"))))
            return self.responder(200, {"ok": True})
        if accion == "mostrar":
            existe = d.get("nombre") is not None and os.path.isfile(archivo)
            destino = archivo if existe else RECETAS
            try:
                import subprocess
                if sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", destino] if existe else ["open", destino])
                elif os.name == "nt":
                    subprocess.Popen(["explorer.exe", "/select," + destino] if existe else ["explorer.exe", destino])
                else:
                    subprocess.Popen(["xdg-open", RECETAS])
            except Exception:
                pass
            return self.responder(200, {"ok": True, "ruta": destino})
        out = []
        for x in sorted(os.listdir(RECETAS)):
            if not x.lower().endswith(".receta"):
                continue
            p = os.path.join(RECETAS, x)
            try:
                if os.path.getsize(p) > 2 * 1024 * 1024:
                    continue
                with open(p, "r", encoding="utf-8") as f:
                    j = json.load(f)
                e = {"nombre": x[:-7], "cuando": os.path.getmtime(p)}
                for k in ("titulo", "descripcion", "autor", "basadaEn", "id", "version", "piezas"):
                    if k in j:
                        e[k] = j[k]
                out.append(e)
            except Exception:
                pass
            if len(out) >= 500:
                break
        return self.responder(200, {"ok": True, "recetas": out, "carpeta": RECETAS})

    def biblioteca(self, d):
        import base64
        os.makedirs(BIBLIOTECA, exist_ok=True)
        nombre = limpio(d.get("nombre", "modelo"), 80)
        rbxm = os.path.join(BIBLIOTECA, nombre + ".rbxm")
        meta = os.path.join(BIBLIOTECA, nombre + ".json")
        if not dentro(BIBLIOTECA, rbxm):
            return self.responder(400, {"ok": False, "error": "ruta"})
        accion = d.get("accion", "lista")
        if accion == "guardar":
            try:
                datos = base64.b64decode(str(d.get("rbxm", "")), validate=True)
            except Exception:
                datos = b""
            if not datos:
                return self.responder(400, {"ok": False, "error": "datos"})
            with open(rbxm + ".tmp", "wb") as f:
                f.write(datos)
            os.replace(rbxm + ".tmp", rbxm)
            with open(meta, "w", encoding="utf-8") as f:
                json.dump({"v": 1, "nombre": nombre, "cuando": time.time(), "info": d.get("info")}, f, ensure_ascii=False)
            return self.responder(200, {"ok": True, "nombre": nombre, "ruta": rbxm})
        if accion == "traer":
            if not os.path.isfile(rbxm):
                return self.responder(404, {"ok": False, "error": "no existe"})
            with open(rbxm, "rb") as f:
                return self.responder(200, {"ok": True, "nombre": nombre, "rbxm": base64.b64encode(f.read()).decode("ascii")})
        if accion == "borrar":
            pap = os.path.join(BIBLIOTECA, "papelera")
            os.makedirs(pap, exist_ok=True)
            sello = time.strftime("%Y-%m-%d %H.%M.%S")
            for x, ext in ((rbxm, "rbxm"), (meta, "json")):
                if os.path.isfile(x):
                    os.replace(x, os.path.join(pap, "%s %s.%s" % (nombre, sello, ext)))
            return self.responder(200, {"ok": True})
        out = []
        for x in sorted(os.listdir(BIBLIOTECA)):
            if x.lower().endswith(".rbxm"):
                n = x[:-5]
                p = os.path.join(BIBLIOTECA, x)
                e = {"nombre": n, "kb": os.path.getsize(p) // 1024, "cuando": os.path.getmtime(p)}
                try:
                    with open(os.path.join(BIBLIOTECA, n + ".json"), "r", encoding="utf-8") as f:
                        e["info"] = json.load(f).get("info")
                except Exception:
                    pass
                out.append(e)
        return self.responder(200, {"ok": True, "modelos": out[:500], "carpeta": BIBLIOTECA})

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


# ---- firma: este archivo trae al final la firma de rivet (la pone firma/firmar.py). Si alguien lo cambió, lo dice al abrir.
PAGINA = "https://github.com/rivet-software/rivet-companero/releases/latest"
# curva P-256 y la llave pública de rivet
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
_K = (0x8312c9fe8e90b63dbe4b4734f29761804df2179373e47bd35cf80a897eae952a,
      0x9b1b9d7d3c92f777c0e073b39d3199319a8523f6bc77260a6f173da2e13b990a)


def _suma(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % _P == 0:
            return None
        m = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, _P) % _P
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, _P) % _P
    x = (m * m - a[0] - b[0]) % _P
    return x, (m * (a[0] - x) - a[1]) % _P


def _por(k, p):
    r = None
    while k:
        if k & 1:
            r = _suma(r, p)
        p = _suma(p, p)
        k >>= 1
    return r


def vale(mensaje, firma):
    try:
        b = base64.b64decode(firma, validate=True)
    except ValueError:
        return False
    if len(b) != 64:
        return False
    r, s = int.from_bytes(b[:32], "big"), int.from_bytes(b[32:], "big")
    if not (0 < r < _N and 0 < s < _N):
        return False
    w = pow(s, -1, _N)
    z = int.from_bytes(hashlib.sha256(mensaje).digest(), "big")
    p = _suma(_por(z * w % _N, _G), _por(r * w % _N, _K))
    return p is not None and p[0] % _N == r


def es_oficial():
    try:
        with open(os.path.abspath(__file__), "rb") as f:
            b = f.read()
    except OSError:
        return False
    marca = b"\n# rivet-" + b"firma: "
    i = b.rfind(marca)
    return i >= 0 and vale(b"rivet:python\n" + b[:i], b[i + len(marca):].strip())


OFICIAL = es_oficial()


# textos en el idioma de la compu (o el que elegiste en la app: Documentos/rivet/.idioma); si no es uno de los 6, inglés
TEXTOS = {
    "no_oficial": {"es": "Cuidado: esta copia no es la oficial. Le falta la firma de rivet o alguien la cambió. Bájala otra vez de:",
                   "en": "Careful: this copy is not the official one. It lacks rivet's signature or someone changed it. Download it again from:",
                   "pt": "Cuidado: esta cópia não é a oficial. Falta a assinatura do rivet ou alguém a alterou. Baixe de novo em:",
                   "fr": "Attention : cette copie n’est pas l’officielle. Il lui manque la signature de rivet ou quelqu’un l’a modifiée. Télécharge-la à nouveau sur :",
                   "it": "Attenzione: questa copia non è quella ufficiale. Manca la firma di rivet o qualcuno l’ha modificata. Scaricala di nuovo da:",
                   "ru": "Осторожно: это неофициальная копия. В ней нет подписи rivet или её кто-то изменил. Скачайте её заново:"},
    "ocupado": {"es": "El puerto %d ya está ocupado: ¿ya tienes otro compañero abierto?", "en": "Port %d is already in use: do you already have another companion open?",
                "pt": "A porta %d já está ocupada: você já tem outro companheiro aberto?", "fr": "Le port %d est déjà occupé : as-tu déjà un autre compagnon ouvert ?",
                "it": "La porta %d è già occupata: hai già un altro compagno aperto?", "ru": "Порт %d уже занят: возможно, у вас уже открыт другой компаньон?"},
    "listo": {"es": "rivet compañero listo", "en": "rivet companion ready", "pt": "Companheiro do rivet pronto", "fr": "Compagnon de rivet prêt",
              "it": "Compagno di rivet pronto", "ru": "Компаньон rivet готов"},
    "codigo": {"es": "Tu código de emparejamiento:", "en": "Your pairing code:", "pt": "Seu código de pareamento:", "fr": "Ton code d’appairage :",
               "it": "Il tuo codice di abbinamento:", "ru": "Ваш код сопряжения:"},
    "escribe": {"es": "Escríbelo en rivet (Conexiones › rivet compañero). Solo se pide una vez.",
                "en": "Type it in rivet (Connections › rivet companion). You only need to do this once.",
                "pt": "Digite no rivet (Conexões › Companheiro do rivet). Só é pedido uma vez.",
                "fr": "Saisis-le dans rivet (Connexions › Compagnon de rivet). Il n’est demandé qu’une fois.",
                "it": "Scrivilo in rivet (Connessioni › Compagno di rivet). Viene chiesto solo una volta.",
                "ru": "Введите его в rivet (Подключения › Компаньон rivet). Это нужно сделать только один раз."},
    "van": {"es": "Tus respaldos van a:", "en": "Your backups go to:", "pt": "Seus backups vão para:", "fr": "Tes sauvegardes vont dans :",
            "it": "I tuoi backup vanno in:", "ru": "Резервные копии сохраняются в:"},
    "abierto": {"es": "Déjalo abierto mientras usas rivet. Ctrl+C lo cierra.", "en": "Leave it open while you use rivet. Ctrl+C closes it.",
                "pt": "Deixe aberto enquanto usa o rivet. Ctrl+C fecha.", "fr": "Laisse-le ouvert pendant que tu utilises rivet. Ctrl+C le ferme.",
                "it": "Lascialo aperto mentre usi rivet. Ctrl+C lo chiude.", "ru": "Не закрывайте, пока работаете в rivet. Ctrl+C закрывает его."},
}


def idioma():
    v = os.environ.get("RIVET_IDIOMA", "")
    if v in TEXTOS["listo"]:
        return v
    try:
        with open(os.path.join(CARPETA, ".idioma"), encoding="utf-8") as f:
            v = f.read().strip()
        if v in TEXTOS["listo"]:
            return v
    except OSError:
        pass
    import locale
    for v in (os.environ.get("LANG", ""), (locale.getlocale()[0] or "")):
        if v[:2].lower() in TEXTOS["listo"]:
            return v[:2].lower()
    return "en"


def T(clave):
    return TEXTOS[clave][idioma()]


def main():
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    except OSError:
        print(T("ocupado") % PUERTO)
        sys.exit(1)
    print(T("listo"))
    if not OFICIAL:
        print("  ! " + T("no_oficial"))
        print("    " + PAGINA)
    print("  %s  %s" % (T("codigo"), CODIGO))
    print("  " + T("escribe"))
    print("  %s  %s" % (T("van"), RESPALDOS))
    print("  " + T("abierto"))
    sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
