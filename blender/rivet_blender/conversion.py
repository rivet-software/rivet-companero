# rivet · conversión entre Roblox y Blender
# Roblox: Y arriba, el frente es -Z. Blender: Z arriba, el frente es -Y. 1 stud = 1 unidad de Blender.
# K cambia los ejes y es su propia inversa (K @ K = I), así que sirve de ida y de regreso.
import json
import math
from mathutils import Euler, Matrix, Vector

K = Matrix(((-1, 0, 0), (0, 0, 1), (0, 1, 0)))


def de_roblox(c):
    """12 números de un CFrame de Roblox (x, y, z, r00..r22) -> Matrix 4x4 de Blender."""
    R = Matrix(((c[3], c[4], c[5]), (c[6], c[7], c[8]), (c[9], c[10], c[11])))
    m = (K @ R @ K).to_4x4()
    m.translation = K @ Vector((c[0], c[1], c[2]))
    return m


def a_roblox(m):
    """Matrix 4x4 de Blender -> 12 números de un CFrame de Roblox (sin escala)."""
    R = K @ m.to_3x3().normalized() @ K
    p = K @ m.translation
    return [p.x, p.y, p.z,
            R[0][0], R[0][1], R[0][2],
            R[1][0], R[1][1], R[1][2],
            R[2][0], R[2][1], R[2][2]]


# curvas de rivet (Roblox) <-> interpolación de Blender
A_BLENDER = {"Linear": "LINEAR", "Constant": "CONSTANT", "Sine": "SINE", "Quad": "QUAD", "Cubic": "CUBIC",
             "Quart": "QUART", "Quint": "QUINT", "Expo": "EXPO", "Circ": "CIRC", "Back": "BACK",
             "Bounce": "BOUNCE", "Bezier": "BEZIER"}
DIR_A_BLENDER = {"In": "EASE_IN", "Out": "EASE_OUT", "InOut": "EASE_IN_OUT"}
A_RIVET = {v: k for k, v in A_BLENDER.items()}
DIR_A_RIVET = {v: k for k, v in DIR_A_BLENDER.items()}


def curva_a_rivet(kp):
    """La interpolación de una clave de Blender como curva de rivet: (tipo, dirección)."""
    ip = kp.interpolation
    if ip == "BEZIER":
        # manijas automáticas = la curva suave de rivet; manijas movidas a mano no se pueden igualar: se hornea
        if kp.handle_right_type in ("AUTO", "AUTO_CLAMPED") and kp.handle_left_type in ("AUTO", "AUTO_CLAMPED"):
            return "Bezier", "InOut"
        return None, None
    if ip in ("LINEAR", "CONSTANT"):
        return A_RIVET[ip], "In"
    t = A_RIVET.get(ip)
    if not t:
        return None, None  # ELASTIC u otra: se hornea
    ea = kp.easing
    if ea == "AUTO":
        ea = "EASE_OUT" if ip in ("BACK", "BOUNCE") else "EASE_IN"
    return t, DIR_A_RIVET.get(ea, "In")


# CFrames de Roblox tal cual (sin cambiar ejes), para hacer cuentas como las haría Roblox
def cf(c):
    m = Matrix(((c[3], c[4], c[5], c[0]), (c[6], c[7], c[8], c[1]), (c[9], c[10], c[11], c[2]), (0, 0, 0, 1)))
    return m


def lista_cf(m):
    return [m[0][3], m[1][3], m[2][3], m[0][0], m[0][1], m[0][2], m[1][0], m[1][1], m[1][2], m[2][0], m[2][1], m[2][2]]


# ---------------------------------------------------------------- huesos a lo largo de su pieza (addon 1.21+)
# O de cada hueso (ob["rivet_ejes"]): un giro de 90°/180° en el espacio del hueso, v_rivet = O @ v_hueso.
def ejes(ob):
    """{hueso: O (Matrix 4x4)} de este Armature (vacío en los de antes). Con la llave "", su escala: un Armature tuyo
    puede ir escalado en Object Mode (los de Mixamo vienen a 0.01) y lo que un hueso se desplaza va en sus unidades,
    pero rivet lo cuenta en studs."""
    try:
        t = json.loads(ob.get("rivet_ejes") or "{}")
    except (ValueError, TypeError):
        t = {}
    E = {n: Matrix((v[0:3], v[3:6], v[6:9])).to_4x4() for n, v in t.items() if isinstance(v, list) and len(v) == 9}
    s = escala(ob)
    if abs(s - 1) > 1e-4:
        E[""] = s
    return E


def escala(ob):
    """Cuánto está escalado el Armature (parejo)."""
    e = ob.matrix_world.to_scale()
    s = (abs(e.x) + abs(e.y) + abs(e.z)) / 3
    return s if s > 1e-6 else 1.0


def poner_mundo(ob, m):
    """Lleva el objeto a ese lugar y giro sin quitarle su escala (rivet no manda escala)."""
    e = ob.matrix_world.to_scale()
    ob.matrix_world = m @ Matrix.Diagonal((e.x, e.y, e.z, 1.0))


def _por(m, s):
    m = m.copy()
    m.translation = m.translation * s
    return m


def a_blender(E, n, m):
    """Un giro de rivet (como matrix_basis de su marco) -> matrix_basis de este hueso."""
    O = E.get(n)
    if "" in E:
        m = _por(m, 1 / E[""])
    return m if O is None else O.transposed() @ m @ O


def a_rivet(E, n, m):
    """matrix_basis de este hueso -> el giro como lo cuenta rivet (en su marco)."""
    O = E.get(n)
    if "" in E:
        m = _por(m, E[""])
    return m if O is None else O @ m @ O.transposed()



def eje_rivet(E, n, i):
    """El eje i (0 X, 1 Y, 2 Z) de este hueso es el eje j del marco de rivet, con signo s: (j, s)."""
    O = E.get(n)
    if O is None:
        return i, 1.0
    v = O.to_3x3() @ Vector([1.0 if k == i else 0.0 for k in range(3)])
    j = max(range(3), key=lambda k: abs(v[k]))
    return j, (1.0 if v[j] > 0 else -1.0)


def eje_hueso(E, n, j):
    """Al revés: el eje j del marco de rivet es el eje i de este hueso, con signo s: (i, s)."""
    O = E.get(n)
    if O is None:
        return j, 1.0
    v = O.to_3x3().transposed() @ Vector([1.0 if k == j else 0.0 for k in range(3)])
    i = max(range(3), key=lambda k: abs(v[k]))
    return i, (1.0 if v[i] > 0 else -1.0)


def orden_rivet(E, n, orden):
    """Un orden de Euler (como "XYZ") de este hueso, con las letras del marco de rivet."""
    if E.get(n) is None or not isinstance(orden, str) or len(orden) != 3:
        return orden
    return "".join("XYZ"[eje_rivet(E, n, "XYZ".index(x))[0]] if x in "XYZ" else x for x in orden)


def orden_hueso(E, n, orden):
    if E.get(n) is None or not isinstance(orden, str) or len(orden) != 3:
        return orden
    return "".join("XYZ"[eje_hueso(E, n, "XYZ".index(x))[0]] if x in "XYZ" else x for x in orden)


def es_permutacion(O):
    """¿O solo cambia ejes de lugar y de signo? (los huesos de rivet siempre; si no, no se puede ir canal por canal)"""
    if O is None:
        return True
    M = O.to_3x3()
    for r in range(3):
        for c in range(3):
            x = abs(M[r][c])
            if x > 1e-4 and abs(x - 1.0) > 1e-4:
                return False
    return True


def canales_a_blender(E, n, ch):
    """Los canales de rivet de una clave (px, py, pz, rx, ry, rz en grados: el C1 medido desde su descanso, o el
    CFrame del mundo) -> (orden Euler, lugar, giro) del hueso u objeto de Blender, número por número.
    rivet gira Rx·Ry·Rz (Euler XYZ de Roblox); con los ejes de Blender eso es Rx(-rx)·Rz(ry)·Ry(rz) (orden YZX), y el
    hueso girado a lo largo de su pieza (O) solo cambia ejes de lugar y de signo. Así las curvas son las mismas que en
    rivet y Blender las mezcla igual entre claves."""
    px, py, pz, rx, ry, rz = ch
    a, b, c = math.radians(rx), math.radians(ry), math.radians(rz)
    s = 1 / E.get("", 1.0)
    m = (-px * s, pz * s, py * s)
    i0, s0 = eje_hueso(E, n, 0)
    i1, s1 = eje_hueso(E, n, 1)
    i2, s2 = eje_hueso(E, n, 2)
    eul = [0.0, 0.0, 0.0]
    eul[i0] = -a * s0
    eul[i2] = b * s2
    eul[i1] = c * s1
    loc = [0.0, 0.0, 0.0]
    loc[i0] = s0 * m[0]
    loc[i1] = s1 * m[1]
    loc[i2] = s2 * m[2]
    orden = "XYZ"[i1] + "XYZ"[i2] + "XYZ"[i0]
    return orden, Vector(loc), Euler(eul, orden)
