# rivet a Blender · firma
# Al prender, el addon revisa sus propios archivos contra la firma de rivet (firma.txt, la pone firma/firmar.py del
# repositorio). Si alguien los cambió, o la copia no salió de la página oficial, el panel lo dice y rivet también.
# El addon es GPL: cualquiera puede cambiarlo, pero su copia ya no se presenta como la oficial. Quien cambie el código
# también podría quitar esta revisión: para comprobar desde afuera están SHA256SUMS.txt y "gh attestation verify".
import base64
import hashlib
import os

PAGINA = "https://github.com/rivet-software/rivet-companero/releases/latest"
# curva P-256 y la llave pública de rivet
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
_K = (0x8312c9fe8e90b63dbe4b4734f29761804df2179373e47bd35cf80a897eae952a,
      0x9b1b9d7d3c92f777c0e073b39d3199319a8523f6bc77260a6f173da2e13b990a)
_estado = {"oficial": None}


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


def _revisar(base):
    archivos = {}
    for carpeta, dirs, nombres in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in nombres:
            r = os.path.relpath(os.path.join(carpeta, n), base).replace(os.sep, "/")
            if n == ".DS_Store" or n.startswith("._") or r == "firma.txt":
                continue
            with open(os.path.join(carpeta, n), "rb") as f:
                archivos[r] = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(base, "firma.txt"), encoding="ascii") as f:
        firma = f.read().strip()
    return vale(("rivet:blender\n" + "".join("%s  %s\n" % (archivos[r], r) for r in sorted(archivos))).encode(), firma)


def oficial():
    if _estado["oficial"] is None:
        try:
            _estado["oficial"] = _revisar(os.path.dirname(os.path.abspath(__file__)))
        except (OSError, ValueError):
            _estado["oficial"] = False
    return _estado["oficial"]
