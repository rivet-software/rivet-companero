# rivet a Blender · barritas de los deslizadores
# Un deslizador de rivet llega como un hueso que solo se mueve de lado, de 0 a 1 (comps.py: Limit Location
# "rivet comp deslizador"). Aquí cada uno sale como una barrita en la barra lateral (N › rivet), igual que la tira de
# arriba de la toma en rivet: la arrastras y el hueso se mueve, sus piezas con él. En vivo, rivet lo ve al momento.
import bpy

from . import comps
from .idioma import T

NOMBRE = comps.RESTR + " deslizador"


def _restr(pb):
    for c in pb.constraints:
        if c.name == NOMBRE and c.type == "LIMIT_LOCATION":
            return c
    return None


def _eje(pb):
    """(índice del eje local, dónde queda el 100%) del deslizador; None si el hueso no es uno."""
    k = _restr(pb)
    if k is None:
        return None
    for i, b in enumerate("xyz"):
        mn, mx = getattr(k, "min_" + b), getattr(k, "max_" + b)
        fin = mx if abs(mx) > 1e-6 else mn
        if abs(fin) > 1e-6:
            return i, fin
    return None


def _leer(self):
    e = _eje(self)
    if not e:
        return 0.0
    i, fin = e
    return max(0.0, min(1.0, self.location[i] / fin))


def _poner(self, v):
    e = _eje(self)
    if not e:
        return
    i, fin = e
    loc = list(self.location)
    loc[i] = v * fin
    self.location = loc
    sc = bpy.context.scene
    # con la grabación automática prendida (el puntito rojo de la línea de tiempo) queda su clave, como al moverlo
    if sc.tool_settings.use_keyframe_insert_auto:
        try:
            self.keyframe_insert("location", frame=sc.frame_current, group=self.name)
        except (RuntimeError, TypeError):
            pass


def deslizadores(ob):
    return [pb for pb in ob.pose.bones if _restr(pb) is not None]


def _armaduras(context):
    ob = context.active_object
    obs = [ob] if ob is not None and ob.type == "ARMATURE" and ob.get("rivet_actor") else []
    obs += [o for o in context.scene.objects if o.type == "ARMATURE" and o.get("rivet_actor") and o not in obs]
    return [o for o in obs if deslizadores(o)]


def _claves(ob, pbs):
    """{deslizador: los frames donde tiene clave}"""
    from . import animacion
    rutas = {pb.path_from_id("location"): pb.name for pb in pbs}
    r = {pb.name: set() for pb in pbs}
    for c in animacion.curvas_de(ob):
        n = rutas.get(c.data_path)
        if n is not None:
            r[n].update(round(k.co.x) for k in c.keyframe_points)
    return r


class RIVET_OT_clave_deslizador(bpy.types.Operator):
    bl_idname = "rivet.clave_deslizador"
    bl_label = "Clave del deslizador"
    bl_description = "Pone la clave de este deslizador en este frame; si ya hay una, la quita"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    personaje: bpy.props.StringProperty()
    hueso: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.personaje)
        pb = ob.pose.bones.get(self.hueso) if ob is not None and ob.type == "ARMATURE" else None
        if pb is None:
            return {"CANCELLED"}
        f = context.scene.frame_current
        try:
            if f in _claves(ob, [pb])[pb.name]:
                pb.keyframe_delete("location", frame=f, group=pb.name)
            else:
                pb.keyframe_insert("location", frame=f, group=pb.name)
        except (RuntimeError, TypeError) as e:
            self.report({"WARNING"}, str(e))
            return {"CANCELLED"}
        for w in context.window_manager.windows:
            for a in w.screen.areas:
                a.tag_redraw()
        return {"FINISHED"}


class RIVET_PT_deslizadores(bpy.types.Panel):
    bl_label = "Deslizadores"
    bl_idname = "RIVET_PT_deslizadores"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "rivet"
    bl_order = 0

    @classmethod
    def poll(cls, context):
        return bool(_armaduras(context))

    def draw(self, context):
        L = self.layout
        f = context.scene.frame_current
        obs = _armaduras(context)
        for ob in obs:
            if len(obs) > 1 or ob != context.active_object:  # (sin esto las barritas parecían del que tienes elegido)
                L.label(text=ob.name, icon="ARMATURE_DATA")
            col = L.column(align=True)
            pbs = deslizadores(ob)
            claves = _claves(ob, pbs)
            for pb in pbs:
                fila = col.row(align=True)
                fila.prop(pb, "rivet_desl", text=pb.name, slider=True)
                # el puntito de Blender: rombo lleno = clave en este frame, rombo vacío = tiene claves en otros
                fr = claves[pb.name]
                op = fila.operator("rivet.clave_deslizador", text="", emboss=False,
                                   icon="DECORATE_KEYFRAME" if f in fr else "DECORATE_ANIMATE" if fr else "DECORATE")
                op.personaje, op.hueso = ob.name, pb.name
        L.label(text=T("Arrastra: mueve sus piezas"), icon="INFO")
        try:
            L.prop(context.preferences.addons[__package__].preferences, "ver_desl", text=T("Verlos también en la vista"))
        except (KeyError, AttributeError):
            pass


CLASES = (RIVET_OT_clave_deslizador, RIVET_PT_deslizadores)


def register():
    bpy.types.PoseBone.rivet_desl = bpy.props.FloatProperty(
        name="Deslizador", description="Cuánto está puesto este deslizador de rivet (de 0 a 1)",
        min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, subtype="FACTOR", get=_leer, set=_poner,
        options=set())  # (sin clave propia: la clave va en el hueso, que es lo que lee rivet)


def unregister():
    try:
        del bpy.types.PoseBone.rivet_desl
    except AttributeError:
        pass
