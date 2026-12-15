# rivet · tu malla de verdad para Roblox Studio.
# exportar(armadura, archivo) guarda el Armature y las mallas que mueve en un .fbx con lo que pide el importador 3D de Roblox:
#   · Z adelante y Y arriba (igual que el resto de rivet), escala de unidades FBX, sin huesos "leaf", sin animación;
#   · solo los huesos que deforman (los controles se quedan en el rig de rivet), con los mismos nombres:
#     en Studio cada hueso de la malla sigue a la parte de tu rig que se llama igual.
# Avisa lo que Roblox no acepta: más de 4 huesos por vértice, mallas de más de 20 000 triángulos.
import os
import bpy

from .idioma import T

MAX_TRIANGULOS = 20000
MAX_INFLUENCIAS = 4


def armadura(context):
    ob = context.view_layer.objects.active
    if ob is not None and ob.type == "MESH":
        for m in ob.modifiers:
            if m.type == "ARMATURE" and m.object:
                return m.object
        if ob.parent and ob.parent.type == "ARMATURE":
            return ob.parent
    if ob is not None and ob.type == "ARMATURE":
        return ob
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    emparejados = [o for o in arms if o.get("rivet_actor")]
    if len(emparejados) == 1:
        return emparejados[0]
    return arms[0] if len(arms) == 1 else None


def mallas_de(arm):
    l = []
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.hide_get():
            continue
        if ob.parent == arm or any(m.type == "ARMATURE" and m.object == arm for m in ob.modifiers):
            l.append(ob)
    return l


def revisar(arm, mallas):
    avisos = []
    for ob in mallas:
        me = ob.data
        tris = sum(max(0, len(p.vertices) - 2) for p in me.polygons)
        if tris > MAX_TRIANGULOS:
            avisos.append(T("{} tiene {} triángulos (Roblox acepta {} por malla)", ob.name, tris, MAX_TRIANGULOS))
        if ob.vertex_groups:
            deforman = {b.name for b in arm.data.bones if b.use_deform}
            nombres = {g.index: g.name for g in ob.vertex_groups}
            muchos = sum(1 for v in me.vertices if sum(1 for g in v.groups if g.weight > 0 and nombres.get(g.group) in deforman) > MAX_INFLUENCIAS)
            if muchos:
                avisos.append(T("{}: {} vértices con más de {} huesos (Roblox usa los 4 más fuertes)", ob.name, muchos, MAX_INFLUENCIAS))
    return avisos


def exportar(arm, archivo):
    if arm is None or arm.type != "ARMATURE":
        raise ValueError(T("Elige el Armature de tu personaje (o su malla)"))
    mallas = mallas_de(arm)
    if not mallas:
        raise ValueError(T("{} no mueve ninguna malla visible", arm.name))
    if not archivo.lower().endswith(".fbx"):
        archivo += ".fbx"
    avisos = revisar(arm, mallas)
    ctx = bpy.context
    if ctx.object and ctx.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    antes = [o for o in ctx.view_layer.objects if o.select_get()]
    activo = ctx.view_layer.objects.active
    try:
        for o in antes:
            o.select_set(False)
        for o in [arm] + mallas:
            o.select_set(True)
        ctx.view_layer.objects.active = arm
        bpy.ops.export_scene.fbx(
            filepath=archivo, use_selection=True, object_types={"ARMATURE", "MESH"},
            apply_scale_options="FBX_SCALE_UNITS", axis_forward="Z", axis_up="Y",
            use_mesh_modifiers=True, mesh_smooth_type="FACE", use_tspace=False,
            add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
            use_armature_deform_only=True, armature_nodetype="NULL",
            bake_anim=False, path_mode="COPY", embed_textures=True)
    finally:
        for o in ctx.view_layer.objects:
            o.select_set(o in antes)
        ctx.view_layer.objects.active = activo
    return {"archivo": archivo, "mallas": len(mallas), "huesos": sum(1 for b in arm.data.bones if b.use_deform),
            "avisos": avisos}
