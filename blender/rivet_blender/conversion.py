# rivet · conversión entre Roblox y Blender
# Roblox: Y arriba, el frente es -Z. Blender: Z arriba, el frente es -Y. 1 stud = 1 unidad de Blender.
# K cambia los ejes y es su propia inversa (K @ K = I), así que sirve de ida y de regreso.
from mathutils import Matrix, Vector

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
