# rivet · firma de las descargas oficiales.
#   python3 firma/firmar.py firmar <archivo>…      firma en su lugar .zip de Mac, .exe, .py y el .zip del addon
#   python3 firma/firmar.py revisar <archivo>…     comprueba la firma (solo necesita firma/publica.pem)
#
# La llave privada NO está en este repositorio: vive en el secreto RIVET_FIRMA de GitHub (o en ~/.rivet/firma-privada.pem
# de quien publica). Quien cambie un archivo ya no puede volver a firmarlo, y la app o el addon lo dicen al abrir.
# Límite honesto: quien cambia el código también puede quitar la revisión. Por eso además están SHA256SUMS.txt y la
# constancia de GitHub (gh attestation verify), que se comprueban desde afuera y no dependen de la copia que tienes.
#
# Qué se firma (ECDSA P-256 con SHA-256, 64 bytes r||s):
#   mac / blender: "rivet:<tipo>\n" + una línea "<sha256>  <ruta>\n" por archivo, en orden
#   windows / python: "rivet:<tipo>\n" + los bytes del archivo antes de la firma
import base64
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PUBLICA = os.path.join(AQUI, "publica.pem")
MARCA_EXE = b"\nRIVET-FIRMA-1:"  # y luego 88 letras en base64
MARCA_PY = b"\n# rivet-firma: "
MAC = "PkgInfo"  # macOS deja este archivo fuera de su propio sello, así agregarlo no rompe codesign
ADDON = "firma.txt"


def privada():
    s = os.environ.get("RIVET_FIRMA")
    if s:
        f = tempfile.NamedTemporaryFile("w", delete=False)
        os.chmod(f.name, 0o600)
        f.write(s.replace("\r\n", "\n").strip() + "\n")
        f.close()
        return f.name, True
    p = os.path.expanduser("~/.rivet/firma-privada.pem")
    if os.path.exists(p):
        return p, False
    sys.exit("Falta la llave: pon el secreto RIVET_FIRMA en GitHub (Settings › Secrets and variables › Actions)")


def der_a_64(d):
    i = 2 if d[1] < 128 else 3
    r = []
    for _ in range(2):
        n = d[i + 1]
        r.append(int.from_bytes(d[i + 2:i + 2 + n], "big").to_bytes(32, "big"))
        i += 2 + n
    return b"".join(r)


def de_64_a_der(b):
    def ent(x):
        x = x.lstrip(b"\0") or b"\0"
        x = (b"\0" + x) if x[0] & 128 else x
        return b"\x02" + bytes([len(x)]) + x
    c = ent(b[:32]) + ent(b[32:])
    return b"\x30" + bytes([len(c)]) + c


def firmar_bytes(m):
    p, borrar = privada()
    try:
        d = subprocess.run(["openssl", "dgst", "-sha256", "-sign", p], input=m, capture_output=True, check=True).stdout
    finally:
        if borrar:
            os.unlink(p)
    return base64.b64encode(der_a_64(d))


def revisar_bytes(m, firma):
    try:
        b = base64.b64decode(firma, validate=True)
        if len(b) != 64:
            return False
    except ValueError:
        return False
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(de_64_a_der(b))
    try:
        return subprocess.run(["openssl", "dgst", "-sha256", "-verify", PUBLICA, "-signature", f.name], input=m, capture_output=True).returncode == 0
    finally:
        os.unlink(f.name)


def lista(tipo, archivos):
    return ("rivet:%s\n" % tipo + "".join("%s  %s\n" % (hashlib.sha256(archivos[r]).hexdigest(), r) for r in sorted(archivos))).encode()


def cuenta(tipo, r):
    n = r.split("/")[-1]  # (.DS_Store y ._algo los crea la Mac solita; nadie los usa)
    if not n or n == ".DS_Store" or n.startswith("._"):
        return False
    return r != MAC if tipo == "mac" else (r != ADDON and "__pycache__/" not in r)


def tipo_de(ruta):
    n = os.path.basename(ruta)
    if n.endswith(".exe"):
        return "windows"
    if n.endswith(".py"):
        return "python"
    return "mac" if "mac" in n else "blender"


def leer(ruta):
    """tipo, mensaje, firma (o None), y lo que hace falta para agregarla"""
    tipo = tipo_de(ruta)
    if tipo in ("mac", "blender"):
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            raiz = nombres[0].split("/")[0] + ("/Contents/" if tipo == "mac" else "/")
            fir = raiz + (MAC if tipo == "mac" else ADDON)
            datos = {n[len(raiz):]: z.read(n) for n in nombres if n.startswith(raiz) and cuenta(tipo, n[len(raiz):])}
            firma = z.read(fir).strip() if fir in nombres else None
        return tipo, lista(tipo, datos), firma, fir
    with open(ruta, "rb") as f:
        b = f.read()
    marca = MARCA_EXE if tipo == "windows" else MARCA_PY
    i = b.rfind(marca)
    if i >= 0 and re.fullmatch(rb"[A-Za-z0-9+/=]{88}\n?", b[i + len(marca):]):
        return tipo, ("rivet:%s\n" % tipo).encode() + b[:i], b[i + len(marca):].strip(), b[:i]
    return tipo, ("rivet:%s\n" % tipo).encode() + b, None, b


def firmar(ruta):
    tipo, m, vieja, extra = leer(ruta)
    f = firmar_bytes(m)
    if tipo in ("mac", "blender"):
        if vieja is not None:
            tmp = ruta + ".tmp"
            with zipfile.ZipFile(ruta) as a, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as b:
                for x in a.infolist():
                    if x.filename != extra:
                        b.writestr(x, a.read(x))
            os.replace(tmp, ruta)
        x = zipfile.ZipInfo(extra, (2026, 1, 1, 0, 0, 0))
        x.external_attr = 0o100644 << 16
        x.compress_type = zipfile.ZIP_DEFLATED
        with zipfile.ZipFile(ruta, "a") as z:
            z.writestr(x, f + b"\n")
    else:
        with open(ruta, "wb") as s:
            s.write(extra + (MARCA_EXE + f if tipo == "windows" else MARCA_PY + f + b"\n"))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("firmar", "revisar"):
        sys.exit(__doc__ or "uso: firmar.py firmar|revisar <archivo>…")
    mal = 0
    for r in sys.argv[2:]:
        if sys.argv[1] == "firmar":
            firmar(r)
        _t, m, f, _e = leer(r)
        ok = f is not None and revisar_bytes(m, f)
        print(("✓ firma de rivet  " if ok else "✗ SIN firma válida  ") + r)
        mal += not ok
    sys.exit(1 if mal else 0)
