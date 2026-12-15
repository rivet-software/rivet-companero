# rivet · vestir: ponerle a tu Armature de rivet la ropa y texturas reales de tu personaje.
# En Studio: elige tu personaje › clic derecho › Save / Export › Export as glTF (o File › Export Selection para .obj).
# Aquí: rivet › "Vestir con lo de Studio…" y elige ese archivo. Cada malla se pega al hueso de la parte más cercana
# y las cajitas de rivet se esconden.
# Ojo: Roblox solo deja exportar lo que es tuyo (subido por ti o tu grupo). Ropa y accesorios del Marketplace no salen.
import json
import math
import bpy
from mathutils import Matrix, Vector
from .conversion import de_roblox
from .idioma import T


def _caja_mundo(ob):
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def vestir(arm, ruta):
    if arm is None or arm.type != "ARMATURE":
        raise ValueError(T("Elige el Armature de tu personaje (el que mandó rivet)"))
    cajas = json.loads(arm.get("rivet_cajas") or "[]")
    if not cajas:
        raise ValueError(T("Este Armature no lo armó rivet: primero manda tu toma desde rivet"))
    antes = set(bpy.data.objects)
    ext = ruta.lower().rsplit(".", 1)[-1]
    if ext in ("glb", "gltf"):
        bpy.ops.import_scene.gltf(filepath=ruta)
    elif ext == "obj":
        bpy.ops.wm.obj_import(filepath=ruta)
    elif ext == "fbx":
        bpy.ops.import_scene.fbx(filepath=ruta)
    else:
        raise ValueError(T("Usa un archivo .glb, .gltf, .obj o .fbx exportado de Studio"))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    mallas = [o for o in nuevos if o.type == "MESH"]
    if not mallas:
        for o in nuevos:
            bpy.data.objects.remove(o, do_unlink=True)
        raise ValueError(T("El archivo no trae mallas (¿Roblox no dejó exportarlas por permisos?)"))
    # los importadores ponen Y arriba -> Z arriba de otra forma que rivet: medio giro en Z los empareja
    sc = bpy.context.scene
    f0 = sc.frame_current
    # todo se pega en la pose de descanso: sin animación, el Armature donde lo puso rivet
    ad = arm.animation_data
    accion = ad.action if ad else None
    if ad:
        ad.action = None
    mw_arm = arm.matrix_world.copy()
    if arm.get("rivet_raiz0"):
        arm.matrix_world = de_roblox(json.loads(arm["rivet_raiz0"]))
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    giro = Matrix.Rotation(math.pi, 4, "Z")
    raices = [o for o in nuevos if o.parent is None or o.parent not in nuevos]
    for o in raices:
        o.matrix_world = giro @ o.matrix_world
    bpy.context.view_layer.update()
    # dónde deben quedar (las cajas de rivet en reposo, en el mundo)
    centros = []
    for c in cajas:
        m = de_roblox(c["cf"])
        centros.append((c["hueso"], m.translation.copy(), max(c["t"])))
    lo_c = Vector((min(p.x for _, p, _ in centros), min(p.y for _, p, _ in centros), min(p.z for _, p, _ in centros)))
    hi_c = Vector((max(p.x for _, p, _ in centros), max(p.y for _, p, _ in centros), max(p.z for _, p, _ in centros)))
    lo_m, hi_m = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for o in mallas:
        a, b = _caja_mundo(o)
        lo_m = Vector((min(lo_m.x, a.x), min(lo_m.y, a.y), min(lo_m.z, a.z)))
        hi_m = Vector((max(hi_m.x, b.x), max(hi_m.y, b.y), max(hi_m.z, b.z)))
    # Studio exporta en studs y en su lugar del mundo: ya queda encima. Si vino muy chico o muy grande
    # (otra unidad, como metros) se ajusta por el tamaño y el centro.
    alto_c = (hi_c.z - lo_c.z) + 1.0
    alto_m = hi_m.z - lo_m.z
    esc = 1.0
    ajuste = Matrix.Identity(4)
    if alto_m > 1e-4 and (alto_c / alto_m > 2.2 or alto_c / alto_m < 0.45):
        esc = alto_c / alto_m
        cen_c = (lo_c + hi_c) / 2
        cen_m = (lo_m + hi_m) / 2
        ajuste = Matrix.Translation(cen_c) @ Matrix.Scale(esc, 4) @ Matrix.Translation(-cen_m)
    for o in raices:
        o.matrix_world = ajuste @ o.matrix_world
    bpy.context.view_layer.update()
    # cada malla al hueso de la pieza más cercana (o se reparte si viene con su propio rig)
    pegadas = 0
    for o in mallas:
        if any(m.type == "ARMATURE" for m in o.modifiers):
            # trae su propio esqueleto: se cambia al nuestro si los huesos se llaman igual
            for m in o.modifiers:
                if m.type == "ARMATURE":
                    m.object = arm
        a, b = _caja_mundo(o)
        c = (a + b) / 2
        mejor, hueso = 1e18, None
        for h, p, _ in centros:
            d = (p - c).length
            if d < mejor:
                mejor, hueso = d, h
        if hueso and not any(m.type == "ARMATURE" for m in o.modifiers):
            mw = o.matrix_world.copy()
            o.parent = arm
            o.parent_type = "BONE"
            o.parent_bone = hueso
            bpy.context.view_layer.update()
            o.matrix_world = mw
            pegadas += 1
        o["rivet_ropa"] = True
        for col in list(o.users_collection):
            col.objects.unlink(o)
        for col in arm.users_collection:
            col.objects.link(o)
    # los demás objetos que trajo el archivo (vacíos, su esqueleto) se quitan
    for o in nuevos:
        if o.type != "MESH" and o.name in bpy.data.objects:
            hijos = [x for x in o.children]
            for x in hijos:
                mw = x.matrix_world.copy()
                if x.parent is o:
                    x.parent = None
                    x.matrix_world = mw
            if o.type in ("EMPTY", "ARMATURE"):
                bpy.data.objects.remove(o, do_unlink=True)
    # las cajitas de rivet se esconden (no se borran)
    for o in bpy.data.objects:
        if o.parent == arm and o.get("rivet_pieza"):
            o.hide_set(True)
            o.hide_render = True
    arm.data.pose_position = "POSE"
    if ad:
        ad.action = accion
        if accion is not None:
            try:
                ad.action_slot = accion.slots[0]
            except Exception:
                pass
    else:
        arm.matrix_world = mw_arm
    sc.frame_set(f0)
    return {"mallas": len(mallas), "pegadas": pegadas, "escala": round(esc, 3)}
