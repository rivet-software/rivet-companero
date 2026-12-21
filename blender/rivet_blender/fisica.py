# rivet · física secundaria en Blender, con el mismo cálculo que rivet (Restricciones: pasoFisica / hornearSeg).
# Una pieza con física (antena, cola, pelo) rebota sola cuando se mueve lo demás. Como en rivet, la física sale
# ENTRE claves: de una clave a la siguiente se ve todo el rebote hasta que se calma, apretado en ese tramo (claves
# juntas = rebote rápido; separadas = lento). En cada clave ya está quieta.
# Cómo está armado: cada hueso con física tiene un hueso escondido "rivet cfis· <hueso>" cuyo giro (claves en cada
# frame, que calcula este archivo) se le suma al hueso con un Copy Rotation local «después». Tus claves no se tocan,
# y lo de aquí nunca va a rivet (rivet calcula su propia física).
import json
import math
import bpy
from mathutils import Matrix, Quaternion, Vector

PREF = "rivet cfis· "
RESTR = "rivet comp física"
# (hz, amortiguado, tope en grados, cuánto la jala su unión) — igual que Rs.FISICA
FISICA = {"suave": (1.5, 0.28, 60.0, 1.2), "normal": (2.6, 0.34, 42.0, 0.9), "firme": (4.6, 0.45, 20.0, 0.5)}
_cache = {}  # nombre del Armature -> {id de tramo: {hueso: {v: (w, x, y, z)}}}
_ocupado = [False]


def lista(ob):
    try:
        return [x for x in json.loads(ob.get("rivet_fisica") or "[]") if x.get("h") in ob.pose.bones]
    except ValueError:
        return []


def _meta(c, P, T, D0, abajo):
    L = (T - P).length
    d = T - P
    if D0 is not None and D0.length > 1e-4 and d.length > 1e-6:
        q = d.normalized().lerp(D0.normalized(), 0.6)
        if q.length > 1e-3:
            d = q.normalized() * L
    if c.get("cae"):
        q = d + abajo * (0.45 * L)
        if q.length > 1e-4:
            d = q.normalized() * L
    return P + d


def _paso(pr, P0, M0, P, M, x, v, dt, L):
    hz, z, tope, arr = pr
    r = (M - P).length
    n = max(1, min(120, math.ceil(dt * 240)))
    h, w = dt / n, 2 * math.pi * hz
    q = x - P0
    jala = (P - P0) / n * arr * r / max(L or r, r, 1e-6)
    a0, a1 = M0 - P0, M - P
    for i in range(1, n + 1):
        D = a0.lerp(a1, i / n)
        q = q - jala
        v = v + ((D - q) * (w * w) - v * (2 * z * w)) * h
        q = q + v * h
        if q.length > 1e-4:
            u = q.normalized()
            q = u * r
            v = v - u * v.dot(u)
    if a1.length > 1e-6 and q.length > 1e-6:
        rot = a1.rotation_difference(q)
        if rot.angle > math.radians(tope):
            q = Quaternion(rot.axis, math.radians(tope)) @ a1
            v = v * 0.5
    return P + q, v


def _hondo(pb):
    n, x = 0, pb.parent
    while x is not None:
        n += 1
        x = x.parent
    return n


def _largos(ob, fis):
    """El largo de toda la cadena con física (como largoFisica): lo de arriba con física + lo más largo de abajo."""
    con = {x["h"] for x in fis}
    bs = ob.data.bones
    L = {}
    for h in con:
        tot = bs[h].length
        p = bs[h].parent
        while p is not None and p.name in con:
            tot += p.length
            p = p.parent

        def abajo(b, k):
            if k > 64:
                return 0.0
            return max([c.length + abajo(c, k + 1) for c in b.children if c.name in con] or [0.0])
        L[h] = tot + abajo(bs[h], 0)
    return L


def _curvas(ob):
    from .animacion import curvas_de
    return curvas_de(ob)


def _mia(fc):
    dp = fc.data_path
    return dp.startswith('pose.bones["rivet ')


def _claves(ob):
    """Los frames con clave (de tus curvas) y qué hay en cada uno (para saber qué tramos cambiaron)."""
    por = {}
    for fc in _curvas(ob):
        if _mia(fc):
            continue
        for kp in fc.keyframe_points:
            f = int(round(kp.co.x))
            por.setdefault(f, []).append("%s%d:%.5f:%s:%.4f:%.4f" % (fc.data_path, fc.array_index, kp.co.y, kp.interpolation,
                                                                  kp.handle_left.y, kp.handle_right.y))
    fs = sorted(por)
    return fs, {f: "|".join(sorted(v)) for f, v in por.items()}


def _fcurve(ob, dp, i):
    act = ob.animation_data.action
    try:
        from bpy_extras import anim_utils
        cb = anim_utils.action_ensure_channelbag_for_slot(act, ob.animation_data.action_slot)
        fc = cb.fcurves.find(dp, index=i)
        return fc or cb.fcurves.new(dp, index=i, group_name="rivet física")
    except Exception:  # noqa: BLE001 — Blender de antes de las acciones con ranuras
        fc = act.fcurves.find(dp, index=i)
        return fc or act.fcurves.new(dp, index=i, action_group="rivet física")


def _tramo(ob, sc, fis, largos, a, b, fps, abajo):
    """Simula el tramo de la clave a a la b (como Rs.hornearSeg): la pose va de a a b en ≤0.2 s y luego se queda,
    y la física se calma. Regresa {hueso: {v: cuaternión local}} y cuántos pasos (nv)."""
    span = (b - a) / fps
    Vt = min(max(span * 1.6, 0.6), 1.8)
    nv = max(2, int(math.floor(Vt * fps / 2 + 0.5)) * 2)
    nm = max(2, int(math.floor(min(0.2, 0.3 * Vt) * fps + 0.5)))
    pbs = ob.pose.bones
    orden = sorted(fis, key=lambda x: _hondo(pbs[x["h"]]))
    con = {x["h"] for x in fis}
    est = {}
    res = {x["h"]: {} for x in fis}
    g0 = None
    limpio = {}
    for v in range(0, nv + 1, 2):
        u = min(v / nm, 1.0)
        u = u * u * (3 - 2 * u)
        g = int(math.floor(a + (b - a) * u + 0.5))
        if g != g0:
            sc.frame_set(g)
            limpio = {x["h"]: (pbs[x["h"]].matrix.copy(), pbs[x["h"]].tail.copy()) for x in fis}
            g0 = g
        C = {}
        for c in orden:
            h = c["h"]
            pb = pbs[h]
            p = pb.parent
            while p is not None and p.name not in con:
                p = p.parent
            Cp = C.get(p.name) if p is not None else None
            if Cp is None:
                Cp = Matrix.Identity(4)
            B, tail = limpio[h]
            Bact = Cp @ B
            P = Bact.translation.copy()
            T = Cp @ tail
            if (T - P).length < 1e-5:
                C[h] = Cp
                res[h][v] = Quaternion()
                continue
            M = _meta(c, P, T, tail - B.translation, abajo)
            pr = FISICA.get(c.get("modo")) or FISICA["normal"]
            e = est.get(h)
            if e is None:
                x, vel = M.copy(), Vector()
            else:
                x, vel = _paso(pr, e[0], e[1], P, M, e[2], e[3], 2.0 / fps, largos.get(h))
            est[h] = (P, M, x, vel)
            Q = (T - P).rotation_difference(x - P)
            w = max(0.0, min(1.0, float(c.get("w") or 1.0)))
            if w < 1:
                Q = Quaternion().slerp(Q, w)
            C[h] = Matrix.Translation(P) @ Q.to_matrix().to_4x4() @ Matrix.Translation(-P) @ Cp
            Br = Bact.to_quaternion()
            res[h][v] = Br.inverted() @ Q @ Br
    return res, nv


def hornear(ob, forzar=False):
    """Calcula la física de los tramos que cambiaron y escribe las claves de los huesos escondidos."""
    fis = lista(ob)
    if not fis or not ob.animation_data or not ob.animation_data.action or _ocupado[0]:
        return False
    pbs = ob.pose.bones
    fis = [c for c in fis if (PREF + c["h"]) in pbs]
    if not fis:
        return False
    sc = bpy.context.scene
    fps = sc.render.fps / (sc.render.fps_base or 1.0)
    fs, porF = _claves(ob)
    ajuste = json.dumps(fis, sort_keys=True) + "%.3f" % fps
    firma = ajuste + "#" + ",".join("%d=%s" % (f, porF[f]) for f in fs)
    if not forzar and ob.get("rivet_fisica_firma") == firma:
        return False
    cache = _cache.setdefault(ob.name, {})
    if cache.get("_ajuste") != ajuste or forzar:
        cache.clear()
        cache["_ajuste"] = ajuste
    ids = ["%d:%d:%s|%s" % (fs[i], fs[i + 1], porF[fs[i]], porF[fs[i + 1]]) for i in range(len(fs) - 1)]
    faltan = [i for i, x in enumerate(ids) if x not in cache]
    _ocupado[0] = True
    from . import servidor
    antes = servidor.estado.get("aplicando")
    servidor.estado["aplicando"] = True
    f0 = sc.frame_current
    mudos = []
    try:
        if faltan:
            for pb in pbs:
                for k in pb.constraints:
                    if k.name == RESTR and not k.mute:
                        k.mute = True
                        mudos.append(k)
            largos = _largos(ob, fis)
            abajo = (ob.matrix_world.inverted().to_3x3() @ Vector((0, 0, -1))).normalized()
            for i in faltan:
                cache[ids[i]] = _tramo(ob, sc, fis, largos, fs[i], fs[i + 1], fps, abajo)
            for k in mudos:
                k.mute = False
            mudos = []
        vale = set(ids) | {"_ajuste"}
        for k in [k for k in cache if k not in vale]:
            del cache[k]
        # las claves de cada hueso escondido: un frame por frame, de la primera clave a la última
        for c in fis:
            h = c["h"]
            q_ant = Quaternion()
            fr, qs = [], []
            for i in range(len(fs) - 1):
                a, b = fs[i], fs[i + 1]
                r, nv = cache[ids[i]]
                tabla = r.get(h, {})
                for f in range(a, b):
                    g = (f - a) / max(b - a, 1) * nv
                    g0 = int(math.floor(g / 2)) * 2
                    t = (g - g0) / 2
                    k0 = tabla.get(g0, Quaternion())
                    k1 = tabla.get(g0 + 2)
                    q = k0.slerp(k1, t) if k1 is not None else k0.copy()
                    u = (f - a) / max(b - a, 1)
                    if u > 0.8:
                        s = min(max((u - 0.8) / 0.2, 0.0), 1.0)
                        q = q.slerp(Quaternion(), s * s * (3 - 2 * s))
                    q.make_compatible(q_ant)
                    q_ant = q
                    fr.append(f)
                    qs.append(q)
            if fs:
                q = Quaternion()
                q.make_compatible(q_ant)
                fr.append(fs[-1])
                qs.append(q)
            dp = 'pose.bones["%s"].rotation_quaternion' % (PREF + h)
            pbs[PREF + h].rotation_mode = "QUATERNION"
            for j in range(4):
                fc = _fcurve(ob, dp, j)
                fc.keyframe_points.clear()
                if not fr:
                    continue
                fc.keyframe_points.add(len(fr))
                co = []
                for f, q in zip(fr, qs):
                    co += [float(f), q[j]]
                fc.keyframe_points.foreach_set("co", co)
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
                fc.update()
        ob["rivet_fisica_firma"] = firma
    finally:
        for k in mudos:
            k.mute = False
        sc.frame_set(f0)
        servidor.estado["aplicando"] = antes
        _ocupado[0] = False
    return True


def rango():
    """Como rivet: se reproduce (y da la vuelta en bucle) hasta tu ÚLTIMA clave, no hasta el final de la toma. Se
    pone el rango de vista previa de Blender (el naranja de la línea de tiempo) de 0 a esa clave."""
    sc = bpy.context.scene
    if not sc.get("rivet_toma_vivo"):
        return
    if sc.use_preview_range and not sc.get("rivet_rango"):
        return  # un rango que pusiste tú: se respeta
    ult = None
    for ob in sc.objects:
        ad = ob.animation_data
        if not ad or not ad.action:
            continue
        try:
            fcs = _curvas(ob) if ob.type == "ARMATURE" else list(getattr(ad.action, "fcurves", []) or [])
        except Exception:  # noqa: BLE001
            continue
        for fc in fcs:
            if _mia(fc) or not len(fc.keyframe_points):
                continue
            x = fc.keyframe_points[-1].co.x
            if ult is None or x > ult:
                ult = x
    a = sc.frame_start
    if ult is None or int(round(ult)) <= a:
        if sc.get("rivet_rango"):
            sc.use_preview_range = False
            del sc["rivet_rango"]
        return
    b = int(round(ult))
    if not sc.use_preview_range or sc.frame_preview_start != a or sc.frame_preview_end != b:
        sc.use_preview_range = True
        sc.frame_preview_start = a
        sc.frame_preview_end = b
        sc["rivet_rango"] = True


def revisar():
    """Cada segundo: si cambiaste claves en Blender (o llegaron de rivet), recalcula lo que cambió."""
    try:
        from . import servidor
        if servidor.estado.get("aplicando"):
            return 1.0
        scr = bpy.context.screen
        if scr is not None and scr.is_animation_playing:
            return 1.0
        if bpy.context.object is not None and bpy.context.object.mode == "EDIT":
            return 1.0
        try:
            rango()
        except Exception as e:  # noqa: BLE001
            print("rivet: rango", e)
        for ob in bpy.data.objects:
            if ob.type == "ARMATURE" and ob.get("rivet_fisica") and ob.name in bpy.context.view_layer.objects:
                try:
                    hornear(ob)
                except Exception as e:  # noqa: BLE001
                    print("rivet: física", e)
    except Exception as e:  # noqa: BLE001
        print("rivet: física", e)
    return 1.0
