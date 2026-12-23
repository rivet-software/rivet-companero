# rivet para Blender: conecta Blender con rivet (el animador de Roblox Studio) en tu propia compu.
#   · rivet manda una toma -> aquí sale como Armature (o se pone en el que ya estaba emparejado) en una acción nueva.
#   · Animas en Blender -> rivet la trae de regreso (con un botón o "en vivo": cada vez que cambias una clave).
#   · Exportar un rig tuyo (huesos, controles, IK y restricciones) para armarlo en Roblox Studio.
#   · Exportar tu malla de verdad (.fbx) para el importador 3D de Studio: rivet la pega a ese rig.
# El panel está en la vista 3D: barra lateral (N) › pestaña "rivet".
import os
import sys
import time
import zlib
import bpy

from . import idioma, servidor, animacion, comps, rig, vestir, malla, r6ik, sesion, tomas, blends, ws, navegar, taller
from . import deslizadores, jalar, fisica, firma
from .idioma import T

# al recargar el addon (Recargar scripts, o al instalar una versión nueva sin cerrar Blender) se recargan también sus
# partes; si no, Blender se queda con las viejas en memoria
if "_cargado" in globals():
    import importlib
    for _m in (idioma, firma, servidor, conversion if "conversion" in globals() else None, r6ik, animacion, comps, rig, vestir, malla, sesion, tomas, blends, ws, navegar):
        if _m is not None:
            importlib.reload(_m)
_cargado = True
from . import conversion  # noqa: E402

bl_info = {
    "name": "rivet · Blender",
    "author": "rivet",
    "version": (1, 38, 5),
    "blender": (4, 2, 0),
    "location": "3D Viewport › Sidebar (N) › rivet",
    "description": "Connects Blender with rivet, the Roblox Studio animator",
    "category": "Animation",
}

S = servidor.estado


# ---------------------------------------------------------------- dónde se guarda el código de emparejamiento
def _carpeta():
    try:
        return bpy.utils.extension_path_user(__package__, create=True)
    except Exception:
        p = os.path.join(bpy.utils.user_resource("CONFIG"), "rivet")
        os.makedirs(p, exist_ok=True)
        return p


def leer_codigo():
    try:
        with open(os.path.join(_carpeta(), "codigo.txt"), encoding="utf-8") as f:
            c = f.read().strip()
            if 4 <= len(c) <= 32:
                return c
    except OSError:
        pass
    c = servidor.codigo_nuevo()
    guardar_codigo(c)
    return c


def guardar_codigo(c):
    try:
        # (solo tú lo puedes leer: otro usuario de la compu no se entera del código)
        ruta = os.path.join(_carpeta(), "codigo.txt")
        fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(c)
        try:
            os.chmod(ruta, 0o600)
        except OSError:
            pass
    except OSError:
        pass


# ---------------------------------------------------------------- lo que rivet puede pedir
def _armaduras():
    l = []
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE":
            ad = ob.animation_data
            l.append({"nombre": ob.name, "actor": ob.get("rivet_actor") or "", "huesos": len(ob.data.bones),
                      "accion": ad.action.name if ad and ad.action else ""})
    return l


@servidor.ruta("/hola")
def _hola(args, cuerpo):
    datos = servidor.en_blender(lambda: {"armaduras": _armaduras(), "escena": bpy.context.scene.name,
                                         "fps": bpy.context.scene.render.fps})
    servidor.anotar(T("rivet se conectó"))
    datos.update(nombre="rivet-blender", oficial=firma.oficial(), version=servidor.VERSION, blender=bpy.app.version_string,
                 lanzamiento=".".join(str(n) for n in bl_info["version"]))
    return datos


def huella(actor=None):
    """Un número que cambia cuando cambia cualquier clave de los Armatures emparejados (o del pedido)."""
    h = 0
    for ob in bpy.data.objects:
        if ob.type != "ARMATURE" or not ob.get("rivet_actor"):
            continue
        if actor and ob.get("rivet_actor") != actor:
            continue
        ad = ob.animation_data
        # crc32 y no hash(): hash() de Python cambia cada vez que abres Blender, y rivet creería que algo cambió
        h = zlib.crc32((ad.action.name if ad and ad.action else "").encode(), h)
        for fc in animacion.curvas_de(ob):
            for kp in fc.keyframe_points:
                h = zlib.crc32(("%.3f %.5f %s %s" % (kp.co.x, kp.co.y, kp.interpolation, kp.easing)).encode(), h)
    return h


@servidor.ruta("/rev")
def _rev(args, cuerpo):
    sesion.latido()
    return {"rev": servidor.en_blender(huella, None, espera=10)}


@servidor.ruta("/guardar")
def _guardar(args, cuerpo):
    # guardaste en rivet: también se guarda el .blend de esa toma
    toma = (cuerpo or {}).get("toma") if isinstance(cuerpo, dict) else None
    return {"guardado": servidor.en_blender(blends.guardar, toma, espera=30)}


@servidor.ruta("/estado")
def _estado(args, cuerpo):
    # rivet avisa si está en vivo o si se cerró (toma cerrada, en vivo apagado, rivet cerrado)
    cuerpo = cuerpo if isinstance(cuerpo, dict) else {}
    if cuerpo.get("vivo"):
        def abrir():
            r = sesion.abrir(cuerpo.get("toma") or "", huella(None))
            r["sinc"] = float(bpy.context.scene.get("rivet_sinc_cuando") or 0)
            animacion.mostrar_una_vez(cuerpo.get("toma") or "")
            return r
        r = servidor.en_blender(abrir, espera=10)
        servidor.anotar(T("rivet en vivo"))
        return r
    servidor.en_blender(lambda: sesion.cerrar(str(cuerpo.get("motivo") or "rivet se cerró"), huella(None)), espera=10)
    servidor.anotar(T("rivet se cerró"))
    return {}


@servidor.ruta("/pose")
def _pose(args, cuerpo):
    # una sola pregunta cada cuarto de segundo: la pose de ahorita, el frame y si cambió alguna clave
    sesion.latido()

    def todo():
        r = animacion.pose_ahora(bool(isinstance(cuerpo, dict) and cuerpo.get("propia")))
        r["rev"] = huella(None)
        r["cerrado"] = sesion.cerrado()
        r["toma"] = bpy.context.scene.get("rivet_toma_vivo") or ""
        return r
    return servidor.en_blender(todo, espera=10)


@servidor.ruta("/ver")
def _ver(args, cuerpo):
    if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("actores"), list):
        raise ValueError("pose_rara")
    return servidor.en_blender(animacion.ver_pose, cuerpo, espera=10)


@servidor.ruta("/frame")
def _frame(args, cuerpo):
    f = (cuerpo or {}).get("frame") if isinstance(cuerpo, dict) else None
    if not isinstance(f, (int, float)):
        raise ValueError("frame")
    sesion.latido()
    return {"frame": servidor.en_blender(animacion.ir_a_frame, f, espera=10)}


@servidor.ruta("/toma")
def _toma(args, cuerpo):
    if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("actores"), list):
        raise ValueError("toma_rara")
    def recibir():
        if not animacion.completar_mallas(cuerpo):
            return {"faltanMallas": True, "nuevos": [], "emparejados": [], "claves": 0, "sueltos": 0}
        # cada toma en su .blend: se guarda el de antes y se abre (o se crea) el de esta toma
        b = {}
        try:
            b = blends.asegurar(cuerpo.get("lugar"), cuerpo.get("nombre"), cuerpo.get("antes"), cuerpo.get("copiarDe"),
                                cuerpo.get("rid"), cuerpo.get("nueva"))
        except Exception as e:  # noqa: BLE001 — si no se pudo cambiar de archivo, la toma llega al que está abierto
            print("rivet: .blend de la toma", e)
            b = {"error": str(e)}
        # en vivo, al cambiar de toma: si el .blend de esa toma tiene trabajo que rivet no tiene, no se le encima
        sc = bpy.context.scene
        if cuerpo.get("vivo") and b.get("cambio") and not b.get("nuevo") and sc.get("rivet_huella_rivet") \
                and str(huella(None)) != str(sc["rivet_huella_rivet"]):
            return {"conflicto": True, "blend": b, "nuevos": [], "emparejados": [], "claves": 0, "sueltos": 0}
        r = animacion.recibir(cuerpo)
        animacion.anotar_toma(cuerpo)
        tomas.anotar_rivet(huella(None))
        r["blend"] = b
        if b.get("nuevo"):
            with blends.callado():
                bpy.ops.wm.save_mainfile()
        return r
    r = servidor.en_blender(recibir)
    servidor.anotar(T("llegó la toma {}", cuerpo.get("nombre", "")))
    return {"resumen": r, "rev": servidor.en_blender(huella, None)}


@servidor.ruta("/blend")
def _blend(args, cuerpo):
    """¿Esta toma tiene .blend? Con borrar=1 (POST): se manda a la papelera de rivet (no se borra)."""
    d = cuerpo if isinstance(cuerpo, dict) else {}
    lugar, toma = d.get("lugar") or args.get("lugar"), d.get("toma") or args.get("toma")
    if not lugar or not toma:
        raise ValueError("falta_toma")
    if d.get("borrar"):
        r = servidor.en_blender(blends.a_papelera, str(lugar), str(toma))
        if r.get("movido"):
            servidor.anotar(T("a la papelera: {}", toma))
        return r
    return {"existe": blends.existe(str(lugar), str(toma))}


@servidor.ruta("/traer")
def _traer(args, cuerpo):
    def traer():
        if args.get("quitadas") == "1":
            # (rivet 0.864+: sabe quitar las claves que borras aquí)
            if not bpy.context.scene.get("rivet_sabe_quitar"):
                bpy.context.scene["rivet_sabe_quitar"] = 1
            animacion.no_llego(args.get("actor"), args.get("tengo") or "")
        r = animacion.traer(args.get("actor") or None, args.get("hornear") == "1", args.get("propia") == "1",
                            args.get("quitadas") == "1")
        # (solo este personaje: los demás todavía no se los lleva rivet)
        animacion.anotar_traido(r, huella(None))
        tomas.anotar_rivet(huella(None), r.get("armadura"))
        return r
    r = servidor.en_blender(traer)
    servidor.anotar(T("rivet trajo {}", r.get("armadura", "")))
    r["rev"] = servidor.en_blender(huella, None)
    return r


@servidor.ruta("/rig")
def _rig(args, cuerpo):
    r = servidor.en_blender(rig.exportar, args.get("armadura") or None, args.get("actor") or None, args.get("propio") == "1")
    servidor.anotar(T("rivet trajo el rig {}", r.get("nombre", "")))
    return r


@servidor.ruta("/malla")
def _malla(args, cuerpo):
    r = servidor.en_blender(rig.malla_real, args.get("armadura") or None)
    servidor.anotar(T("rivet trajo la malla de {}", r.get("armadura", "")))
    return r


def _ensenar_archivo(archivo, carpeta):
    """Abre la carpeta con el archivo ya marcado (para arrastrarlo directo a Studio)."""
    import subprocess
    import sys
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", archivo])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(archivo)])
        else:
            bpy.ops.wm.path_open(filepath=carpeta)
    except Exception:  # noqa: BLE001
        try:
            bpy.ops.wm.path_open(filepath=carpeta)
        except Exception:  # noqa: BLE001
            pass


@servidor.ruta("/fbx")
def _fbx(args, cuerpo):
    # rivet no pudo subir la malla: la saca en .fbx para el Import 3D de Studio (ahí sube Studio con tu clic)
    def sacar():
        arm = bpy.data.objects.get(args.get("armadura") or "")
        carpeta = os.path.join(os.path.expanduser("~"), "Documents", "rivet", "mallas")
        os.makedirs(carpeta, exist_ok=True)
        r = malla.exportar(arm, os.path.join(carpeta, bpy.path.clean_name(arm.name if arm else "personaje") + "_roblox.fbx"))
        _ensenar_archivo(r["archivo"], carpeta)
        return r
    r = servidor.en_blender(sacar)
    servidor.anotar(T("malla para Studio en {}", r.get("archivo", "")))
    return r


# ---------------------------------------------------------------- preferencias
_cam = {"desde_rivet": False}
CAMARA_EN = {"RIVET": (True, False), "BLENDER": (False, True), "AMBOS": (True, True), "NINGUNA": (False, False)}


def _camara_cambio(self, _context):
    # elegiste aquí qué cámara se ve al reproducir: rivet lo pone igual en su barra de abajo
    if _cam["desde_rivet"]:
        return
    r, b = CAMARA_EN.get(self.camara_en, (True, False))
    ws.enviar({"tipo": "camara", "rivet": r, "blender": b})


_ver = {"desde_rivet": False}


def _ver_como_cambio(self, _context):
    # elegiste aquí cómo se ven los huesos del taller: rivet lo pone igual en su taller
    if not _ver["desde_rivet"]:
        ws.enviar({"tipo": "verComo", "como": "uniones" if self.ver_como == "UNIONES" else "huesos"})
    try:
        _redibujar()
    except Exception:  # noqa: BLE001
        pass


def _idioma_cambio(_self, _context):
    # elegiste otro idioma: los botones y ayudas se vuelven a armar en ese idioma (fuera de este momento, con un temporizador)
    idioma.olvidar()
    if not bpy.app.timers.is_registered(_reidiomar):
        bpy.app.timers.register(_reidiomar, first_interval=0.05)


_IDIOMAS_ITEMS = (("AUTO", "Automático", "El idioma de Blender; si Blender está en inglés, el de tu compu"),) + tuple(
    (c, n, n) for c, n in idioma.IDIOMAS)


class RIVET_preferencias(bpy.types.AddonPreferences):
    bl_idname = __package__
    idioma: bpy.props.EnumProperty(name="Idioma", description="El idioma del addon", items=_IDIOMAS_ITEMS,
                                   default="AUTO", update=_idioma_cambio)
    rig_r6: bpy.props.StringProperty(
        name="Rig R6", subtype="FILE_PATH",
        description=("Tu rig R6 IK (R6IKFIX.blend). Los personajes R6 que mande rivet llegan con este rig. "
                     "Si lo dejas vacío, se busca en Descargas, Documentos y Escritorio"))
    vivo_auto: bpy.props.BoolProperty(
        name="Ofrecer en vivo al conectar", default=True,
        description=("Cuando rivet y Blender se encuentran, Blender te pregunta si quieres trabajar en vivo la toma que tienes "
                     "en rivet (si los dos tienen cambios distintos, rivet te pregunta quién manda)"))

    camara_en: bpy.props.EnumProperty(
        name="Cámara al reproducir",
        description="Qué cámara ves al reproducir la toma (se pone igual en rivet, abajo a la derecha)",
        items=(("RIVET", "rivet", "rivet mira por su cámara; Blender se queda con tu vista"),
               ("BLENDER", "Blender", "Blender mira por la cámara de la toma; rivet se queda con tu vista"),
               ("AMBOS", "rivet y Blender", "Los dos miran por la cámara"),
               ("NINGUNA", "Ninguna", "Los dos se quedan con tu vista")),
        default="RIVET", update=_camara_cambio)
    ver_como: bpy.props.EnumProperty(
        name="Ver como",
        description="Cómo se ven los huesos del taller (se pone igual en rivet)",
        items=(("HUESOS", "Huesos", "Cada hueso como en Blender: de donde gira a su punta"),
               ("UNIONES", "Joints", "Una bolita donde gira cada pieza y una rayita a la de arriba")),
        default="HUESOS", update=_ver_como_cambio)
    jalar: bpy.props.BoolProperty(
        name="Al mover, sigue unida", default=True, update=lambda s, c: jalar.todos(),
        description=("Al mover una pieza (G) se dobla su cadena, como en rivet. Apágalo para separarla y moverla libre"))
    ver_desl: bpy.props.BoolProperty(
        name="Verlos también en la vista", default=False, update=lambda s, c: jalar.todos(),
        description=("Muestra los controles de las barritas sobre el personaje: así los eliges y ves sus claves en la "
                     "línea de tiempo"))
    clave_completa: bpy.props.BoolProperty(
        name="Clave automática con los 3 ejes", default=True, update=lambda s, c: _clave_completa(),
        description=("Apaga \"Only Insert Needed\" de la clave automática de Blender: si no, una clave guarda solo los ejes "
                     "que cambiaron y una clave intermedia puede mover la pose final (como rivet: cada clave guarda todo)"))

    def draw(self, context):
        L = self.layout
        # el nombre y la descripción de Blender no se pueden traducir: aquí van en tu idioma
        L.label(text=T("Conecta Blender con rivet, el animador de Roblox Studio"), icon="LINKED")
        L.prop(self, "idioma", text=T("Idioma"))
        L.prop(self, "rig_r6", text=T("Rig R6"))
        L.prop(self, "vivo_auto", text=T("Ofrecer en vivo al conectar"))
        L.prop(self, "camara_en", text=T("Cámara al reproducir"))
        L.prop(self, "ver_como", text=T("Ver como"))
        L.prop(self, "clave_completa", text=T("Clave automática con los 3 ejes"))
        r = r6ik.ruta_rig()
        L.label(text=T("Se usa: {}", r) if r else T("No encontré R6IKFIX.blend: los R6 llegan con el rig de rivet"),
                icon="CHECKMARK" if r else "INFO")


# ---------------------------------------------------------------- panel
class RIVET_PT_panel(bpy.types.Panel):
    bl_label = "rivet"
    bl_idname = "RIVET_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "rivet"

    def draw(self, context):
        L = self.layout
        unido = ws.conectado()
        if not firma.oficial():
            # renglones cortos: el panel es angosto
            caja = L.box()
            caja.alert = True
            caja.label(text=T("Esta copia no es la oficial"), icon="ERROR")
            caja.label(text=T("Alguien cambió sus archivos"))
            caja.label(text=T("o le falta la firma de rivet"))
            caja.operator("wm.url_open", text=T("Ir a la página oficial"), icon="URL").url = firma.PAGINA
        if S["servidor"] and not unido:
            # (el código solo hace falta mientras no están conectados)
            L.label(text=T("Esperando a rivet"), icon="LINKED")
            caja = L.box()
            caja.label(text=T("Código para rivet:"))
            fila = caja.row()
            fila.scale_y = 1.6
            fila.label(text=S["codigo"])
            fila = caja.row(align=True)
            fila.operator("rivet.copiar_codigo", icon="COPYDOWN")
            fila.operator("rivet.codigo_nuevo", icon="FILE_REFRESH")
            L.label(text=T("En rivet: Conexiones › Blender"))
            if S.get("ultimo"):
                L.label(text=S["ultimo"], icon="INFO")
            L.operator("rivet.apagar", icon="PAUSE")
        elif not S["servidor"]:
            if S.get("error"):
                L.label(text=S["error"], icon="ERROR")
            L.operator("rivet.prender", icon="PLAY")
        sesion.dibujar(L)
        if unido:
            rv = ws.estado.get("rivet") or {}
            caja = L.box()
            # renglones cortos: el panel es angosto y Blender corta lo que no cabe
            caja.label(text=T("Conectado con rivet"), icon="LINKED")
            if rv.get("toma"):
                caja.label(text=T("Toma: {}", rv["toma"]), icon="SEQUENCE")
                if rv.get("sucia"):
                    caja.label(text=T("Sin guardar en rivet"), icon="INFO")
            else:
                caja.label(text=T("Sin toma abierta"), icon="SEQUENCE")
            if rv.get("vivo"):
                caja.label(text=T("En vivo"), icon="REC")
            elif rv.get("toma"):
                caja.operator("rivet.vivo_ahora", icon="PLAY")
            else:
                caja.operator("rivet.en_vivo", icon="PLAY")
            p = _prefs()
            if p is not None:
                caja.prop(p, "camara_en", text=T("Cámara"))
                caja.prop(p, "vivo_auto", text=T("Ofrecer en vivo al conectar"))
            caja.operator("rivet.apagar", icon="PAUSE")
        p = _prefs()
        if p is not None and context.active_object is not None and context.active_object.get("rivet_actor"):
            L.prop(p, "jalar", text=T("Al mover, sigue unida"))
        L.separator()
        if not unido:
            L.label(text=T("Sin internet o sin Studio:"))
            L.operator("rivet.abrir_toma", icon="FILE_FOLDER")
            L.operator("rivet.nueva_toma", icon="ADD")
            if context.scene.get("rivet_toma_vivo"):
                L.label(text=T("Toma: {}", context.scene["rivet_toma_vivo"]), icon="SEQUENCE")
                L.label(text=T("{} la deja para rivet", "Cmd+S" if sys.platform == "darwin" else "Ctrl+S"), icon="INFO")
        if blends.de_rivet():
            L.label(text=T("Este .blend es solo de esta toma"), icon="FILE_BLEND")
        ob = context.active_object
        if ob is not None and ob.type == "ARMATURE" and animacion.tiene_ik(ob):
            L.separator()
            si = animacion.ik_prendido(ob)
            if ob.get("rivet_ik_r15"):
                # el mismo botón que en rivet (Pose › Pies fijos): prendido = IK de piernas
                L.operator("rivet.ik", text=T("Pies fijos al mover el cuerpo"), icon="CHECKBOX_HLT" if si else "CHECKBOX_DEHLT", depress=si).si = not si
            else:
                L.label(text=T("Piernas: los pies siguen a sus placas") if si else T("Piernas: se mueven solas (sin IK)"), icon="CON_KINEMATIC")
                L.operator("rivet.ik", text=T("Apagar IK de piernas") if si else T("Prender IK de piernas"), icon="PAUSE" if si else "PLAY").si = not si
        L.separator()
        L.label(text=T("Ropa y texturas de tu personaje:"))
        L.operator("rivet.vestir", icon="MATCLOTH")


class RIVET_OT_copiar(bpy.types.Operator):
    bl_idname = "rivet.copiar_codigo"
    bl_label = "Copiar"
    bl_description = "Copia el código para pegarlo en rivet"

    def execute(self, context):
        context.window_manager.clipboard = S["codigo"]
        self.report({"INFO"}, T("Código copiado"))
        return {"FINISHED"}


class RIVET_OT_nuevo(bpy.types.Operator):
    bl_idname = "rivet.codigo_nuevo"
    bl_label = "Otro código"
    bl_description = "Cambia el código: rivet tendrá que escribir el nuevo"

    def execute(self, context):
        c = servidor.codigo_nuevo()
        guardar_codigo(c)
        S["codigo"] = c
        ws.estado["codigo"] = c
        # (el viejo deja de servir ya: antes seguía valiendo hasta reiniciar Blender y el nuevo se rechazaba)
        servidor.estado["codigo"] = c
        ws.apagar()
        return {"FINISHED"}


class RIVET_OT_prender(bpy.types.Operator):
    bl_idname = "rivet.prender"
    bl_label = "Conectar con rivet"

    def execute(self, context):
        servidor.prender(leer_codigo())
        return {"FINISHED"}


class RIVET_OT_apagar(bpy.types.Operator):
    bl_idname = "rivet.apagar"
    bl_label = "Desconectar"

    def execute(self, context):
        servidor.apagar()
        return {"FINISHED"}


class RIVET_OT_exportar_rig(bpy.types.Operator):
    bl_idname = "rivet.exportar_rig"
    bl_label = "Revisar mi rig"
    bl_description = "Revisa el Armature elegido y te dice qué se podrá pasar a Roblox Studio"

    def execute(self, context):
        try:
            r = rig.exportar(None)
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, T("{}: {} huesos, {} controles, {} restricciones. Ahora en rivet: + › Rig de Blender",
            r["nombre"], len(r["huesos"]), sum(1 for h in r["huesos"] if h.get("forma")), len(r["restricciones"])))
        return {"FINISHED"}


class RIVET_OT_exportar_malla(bpy.types.Operator):
    bl_idname = "rivet.exportar_malla"
    bl_label = "Exportar malla para Studio…"
    bl_description = ("Guarda tu personaje (malla y huesos que deforman) en un .fbx listo para el importador 3D de Roblox Studio. "
                      "En rivet, la malla se pega sola a tu rig de Blender")
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.fbx", options={"HIDDEN"})

    def invoke(self, context, event):
        # sin ventana de elegir: va siempre a Documentos/rivet/mallas y te abre la carpeta con el archivo marcado
        arm = malla.armadura(context)
        nombre = bpy.path.clean_name(arm.name if arm else "personaje")
        carpeta = os.path.join(os.path.expanduser("~"), "Documents", "rivet", "mallas")
        os.makedirs(carpeta, exist_ok=True)
        self.filepath = os.path.join(carpeta, nombre + "_roblox.fbx")
        res = self.execute(context)
        if "FINISHED" in res:
            _ensenar_archivo(self.filepath, carpeta)
        return res

    def execute(self, context):
        try:
            r = malla.exportar(malla.armadura(context), self.filepath)
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        txt = T("Listo: {} mallas y {} huesos en {}. En Studio: Import 3D (escala: Stud)", r["mallas"], r["huesos"], os.path.basename(r["archivo"]))
        if r["avisos"]:
            txt += " " + T("Ojo:") + " " + "; ".join(r["avisos"])
        self.report({"WARNING"} if r["avisos"] else {"INFO"}, txt)
        return {"FINISHED"}


class RIVET_OT_vestir(bpy.types.Operator):
    bl_idname = "rivet.vestir"
    bl_label = "Vestir con lo de Studio…"
    bl_description = ("Elige el archivo que exportaste en Studio (clic derecho en tu personaje › Save / Export › Export as glTF). "
                      "Las mallas y texturas se pegan a los huesos del Armature elegido")
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.glb;*.gltf;*.obj;*.fbx", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        arm = context.view_layer.objects.active
        if arm is None or arm.type != "ARMATURE":
            arms = [o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("rivet_cajas")]
            arm = arms[0] if len(arms) == 1 else None
        try:
            r = vestir.vestir(arm, self.filepath)
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Listo: {} mallas, {} pegadas a sus huesos", r["mallas"], r["pegadas"]))
        return {"FINISHED"}


class RIVET_OT_desbloquear(bpy.types.Operator):
    bl_idname = "rivet.desbloquear"
    bl_label = "Desbloquear (trabajar sin rivet)"
    bl_description = ("Deja mover los personajes de rivet aunque rivet esté cerrado. "
                      "Cuando rivet vuelva, te pregunta si traer estos cambios o quedarte con los de rivet")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        sesion.desbloquear()
        return {"FINISHED"}


_tomas_items = []


def _items_tomas(self, context):
    # Blender pide que la lista viva fuera de la función (si no, los textos se pierden)
    global _tomas_items
    _tomas_items = []
    rv = ws.estado.get("rivet") or {}
    if ws.conectado() and rv.get("toma"):
        _tomas_items.append(("__rivet__", "● " + (T("Abierta en rivet ahora: {} (sin guardar)", rv["toma"]) if rv.get("sucia") else T("Abierta en rivet ahora: {}", rv["toma"])),
                             T("La que tienes abierta en rivet: se abre su .blend y entran los dos en vivo"), 999))
    for i, t in enumerate(tomas.lista()[:200]):
        cuando = time.strftime("%d/%m %H:%M", time.localtime(t["cuando"]))
        _tomas_items.append((t["ruta"], "%s  ·  %s" % (t["toma"], cuando), T("Lugar: {}", t["lugar"]), i))
    if not _tomas_items:
        _tomas_items.append(("", T("No hay tomas guardadas por el rivet compañero"), "", 0))
    return _tomas_items


class RIVET_OT_abrir_toma(bpy.types.Operator):
    bl_idname = "rivet.abrir_toma"
    bl_label = "Abrir toma de rivet…"
    bl_description = ("Abre aquí una toma que guardó el rivet compañero en tu compu (no necesita internet ni Studio). "
                      "Cuando vuelvas a rivet en vivo, te pregunta si traer lo que hiciste aquí")
    bl_property = "toma"
    bl_options = {"REGISTER", "UNDO"}
    toma: bpy.props.EnumProperty(name="Toma", items=_items_tomas)

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if not self.toma:
            return {"CANCELLED"}
        if self.toma == "__rivet__":
            rv = ws.estado.get("rivet") or {}
            if not ws.conectado() or not rv.get("toma"):
                self.report({"ERROR"}, T("rivet ya no está conectado"))
                return {"CANCELLED"}
            try:
                blends.asegurar(str(rv.get("lugar") or ""), str(rv["toma"]), *_extras_rivet(rv["toma"]))
            except Exception as e:  # noqa: BLE001
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            pedir_vivo()
            self.report({"INFO"}, T("Toma «{}»: elige en rivet quién manda y entran en vivo", rv["toma"]))
            return {"FINISHED"}
        try:
            res, b = tomas.abrir(self.toma)
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        rv = ws.estado.get("rivet") or {}
        if ws.conectado() and rv.get("toma") == b.get("nombre"):
            # rivet tiene abierta esta misma toma: se pregunta quién manda y entran en vivo
            pedir_vivo()
            self.report({"INFO"}, T("Toma «{}»: elige en rivet quién manda y entran en vivo", rv["toma"]))
            return {"FINISHED"}
        if ws.conectado():
            # rivet está abierto con otra toma (o en el menú): te pregunta allá si la abre o la dejas aquí aparte
            _auto["pedida"] = (str(rv.get("lugar") or ""), str(rv.get("toma") or ""))  # no ofrecer la de rivet encima
            pedir_vivo("abiertaEnBlender")
            self.report({"INFO"}, T("Toma «{}» abierta. rivet te pregunta si la abre en vivo o la dejas aquí", b.get("nombre", "")))
            return {"FINISHED"}
        self.report({"INFO"}, T("Toma «{}»: {} personaje(s), {} claves. Guarda tu .blend para no perderla",
            b.get("nombre", ""), len(res["nuevos"]) + len(res["emparejados"]), res["claves"]))
        return {"FINISHED"}


def pedir_vivo(tipo="abrir"):
    """Blender le dice a rivet: quiero trabajar en vivo con esta toma (rivet pregunta quién manda).
    tipo "abiertaEnBlender": abriste aquí una toma que rivet no tiene abierta (rivet te pregunta si la abre)."""
    sc = bpy.context.scene
    toma = sc.get("rivet_toma_vivo") or (blends.de_rivet() or ("", ""))[1]
    hr = str(sc.get("rivet_huella_rivet") or "")
    cambios = bool(hr) and str(huella(None)) != hr
    guardado = time.strftime("%H:%M", time.localtime(os.path.getmtime(bpy.data.filepath))) if bpy.data.filepath and os.path.exists(bpy.data.filepath) else ""
    # cuántos personajes de rivet hay aquí: si no hay ninguno, rivet manda los suyos sin preguntar
    n = sum(1 for o in sc.objects if o.type == "ARMATURE" and o.get("rivet_actor") and not str(o["rivet_actor"]).endswith("(viejo)"))
    return ws.enviar({"tipo": tipo, "toma": str(toma or ""), "lugar": str(sc.get("rivet_lugar") or ""), "personajes": n,
                      "cambios": cambios, "guardado": guardado, "sinGuardar": bool(bpy.data.is_dirty),
                      "sinc": float(sc.get("rivet_sinc_cuando") or 0)})


class RIVET_OT_en_vivo(bpy.types.Operator):
    bl_idname = "rivet.en_vivo"
    bl_label = "Trabajar en vivo con rivet"
    bl_description = ("Iguala esta escena con la toma de rivet y entran los dos en vivo. Si solo un lado tiene cambios, se usa ese; "
                      "si los dos tienen cambios distintos, rivet te pregunta con cuál te quedas")

    @classmethod
    def poll(cls, context):
        return ws.conectado()

    def execute(self, context):
        if not pedir_vivo():
            self.report({"ERROR"}, T("rivet no está conectado"))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Igualando con rivet… (si los dos tienen cambios, rivet te pregunta)"))
        return {"FINISHED"}


_lugares_items = []


def _items_lugares(self, context):
    global _lugares_items
    _lugares_items = [(l, tomas.nombre_lugar(l), T("Place de Roblox de donde vienen esos personajes")) for l in tomas.lugares()] or [("", T("Ninguno"), "")]
    return _lugares_items


class RIVET_OT_nueva_toma(bpy.types.Operator):
    bl_idname = "rivet.nueva_toma"
    bl_label = "Nueva toma para rivet…"
    bl_description = ("Empieza una toma nueva con tus personajes de rivet (cada uno en una acción nueva; la de antes se queda). "
                      "Al guardar tu .blend, rivet la puede crear en su place aunque Blender esté cerrado")
    bl_options = {"REGISTER", "UNDO"}
    nombre: bpy.props.StringProperty(name="Nombre", default="Toma de Blender")
    lugar: bpy.props.EnumProperty(name="Place", items=_items_lugares)

    def invoke(self, context, event):
        if not tomas.lugares():
            self.report({"ERROR"}, T("Primero manda un personaje desde rivet (o usa Abrir toma de rivet…): así se sabe de qué place es"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.prop(self, "nombre")
        if len(tomas.lugares()) > 1:
            self.layout.prop(self, "lugar")
        self.layout.label(text=T("Personajes:") + " " + ", ".join(a for (_o, a, l) in tomas.personajes() if l == (self.lugar or tomas.lugares()[0])))

    def execute(self, context):
        try:
            ns = tomas.nueva(self.nombre, self.lugar or tomas.lugares()[0])
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Toma «{}» con {}. Anima y guarda (Cmd+S): rivet la crea en su place", self.nombre.strip(), ", ".join(ns)))
        return {"FINISHED"}


class RIVET_OT_ik(bpy.types.Operator):
    bl_idname = "rivet.ik"
    bl_label = "IK de piernas"
    bl_options = {"REGISTER", "UNDO"}
    si: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        ob = context.active_object
        if ob is None or not animacion.tiene_ik(ob):
            return {"CANCELLED"}
        animacion.cambiar_ik(ob, self.si)
        return {"FINISHED"}


CLASES = (RIVET_preferencias, RIVET_OT_en_vivo, RIVET_OT_nueva_toma, RIVET_OT_abrir_toma, RIVET_OT_desbloquear, RIVET_OT_ik, RIVET_OT_exportar_malla, RIVET_OT_vestir, RIVET_PT_panel, RIVET_OT_copiar, RIVET_OT_nuevo, RIVET_OT_prender, RIVET_OT_apagar, RIVET_OT_exportar_rig)


@bpy.app.handlers.persistent
def _al_guardar(*_a):
    # Cmd+S: lo de la toma también queda para rivet (en la carpeta del compañero), aunque cierres Blender
    try:
        n = tomas.guardar_para_rivet(huella)
        if n:
            print("rivet: guardado para rivet", n)
    except Exception as e:  # noqa: BLE001 — guardar tu .blend nunca debe fallar por esto
        print("rivet: guardar para rivet", e)
    # el rig del taller (su .blend): queda para rivet, que al conectarse pregunta si lo pone al día
    try:
        dr = blends.de_rivet()
        if dr and blends.es_rig(dr[1]):
            hecho = tomas.guardar_rig_para_rivet(dr[0], dr[1], str(dr[1])[len(blends.RIG):],
                                                 blends.por_rivet() or taller._en_taller())
            if hecho:
                print("rivet: rig guardado para rivet", hecho)
                if ws.conectado():
                    ws.enviar({"tipo": "rigGuardado", "toma": str(dr[1]), "lugar": str(dr[0])})
    except Exception as e:  # noqa: BLE001
        print("rivet: guardar rig para rivet", e)
    # y se le avisa a rivet (si está conectado): en vivo guarda la toma; si trabajas aparte, la trae al abrirla
    try:
        sc = bpy.context.scene
        toma = sc.get("rivet_toma_vivo") or (blends.de_rivet() or ("", ""))[1]
        if ws.conectado() and toma and not blends.por_rivet():
            ws.enviar({"tipo": "guardado", "toma": str(toma), "lugar": str(sc.get("rivet_lugar") or "")})
    except Exception as e:  # noqa: BLE001
        print("rivet: avisar guardado", e)


def _clave_completa():
    # "Only Insert Needed" (de fábrica prendido en Blender 4.1+) guarda solo los ejes que cambiaron: una clave
    # intermedia termina moviendo la pose final. El addon lo apaga mientras su opción esté prendida.
    try:
        ad = bpy.context.preferences.addons.get(__package__)
        if ad and not ad.preferences.clave_completa:
            return
        ed = bpy.context.preferences.edit
        if getattr(ed, "use_auto_keyframe_insert_needed", False):
            ed.use_auto_keyframe_insert_needed = False
            print("rivet: apagué 'Only Insert Needed' de la clave automática (cada clave guarda los 3 ejes)")
    except Exception as e:  # noqa: BLE001
        print("rivet: clave completa", e)


def _revisar():
    _clave_completa()
    # rigs R15 hechos con un addon anterior: la rodilla pasa de bolita a flecha (como en rivet)
    try:
        for ob in bpy.data.objects:
            if ob.type == "ARMATURE" and ob.get("rivet_ik_r15"):
                animacion.rodillas_flecha(ob)
    except Exception as e:  # noqa: BLE001
        print("rivet: flecha", e)
    try:
        blends.revisar_recuperar()
    except Exception as e:  # noqa: BLE001 — el temporizador nunca debe morir por esto
        print("rivet: recuperar", e)
    return sesion.revisar(huella)


_repro = {"si": None, "frame": None}


def _reproduciendo():
    try:
        return any(w.screen and w.screen.is_animation_playing for w in bpy.context.window_manager.windows)
    except Exception:  # noqa: BLE001
        return False


def _vigilar_play():
    """Play, pausa o salto que le das en Blender: se le pasa a rivet (con la conexión directa)."""
    if not ws.conectado():
        _repro["si"] = None
        # (al conectarse otra vez, el Bucle y la Auto-clave de rivet mandan: no se le regresan los de aquí)
        _repro["modo"] = _repro["auto"] = None
        return
    si = _reproduciendo()
    sc = bpy.context.scene
    # abriste otro .blend (el de la toma): su Bucle y su Auto-clave no son un cambio tuyo. Antes se comparaban
    # con los del archivo anterior y le apagaban a rivet la Auto-clave (o le prendían el Bucle) al entrar en vivo
    clave = (bpy.data.filepath, sc.name)
    if _repro.get("clave") != clave:
        _repro["clave"] = clave
        _repro["modo"] = _repro["auto"] = None
    f = sc.frame_current
    ahora = time.monotonic()
    # el bucle: cambiaste en Blender cómo termina de reproducir (Playback > Loop): rivet prende o apaga su Bucle
    modo = sc.playback_loop_mode
    if _repro.get("modo") is not None and modo != _repro["modo"]:
        ws.enviar({"tipo": "bucle", "si": modo in ("INFINITE", "BOUNCE")})
    _repro["modo"] = modo
    # la auto-clave (el botón rojo de la línea de tiempo): rivet prende o apaga la suya
    ak = bool(sc.tool_settings.use_keyframe_insert_auto)
    if _repro.get("auto") is not None and ak != _repro["auto"]:
        ws.enviar({"tipo": "autoclave", "si": ak})
    _repro["auto"] = ak
    if si != _repro["si"]:
        if si and sc.sync_mode == "NONE":
            # "Play Every Frame": si la compu no alcanza los 60 fps, Blender se va atrasando y rivet (que va a
            # tiempo real) se le adelanta. Saltándose frames, los dos van al mismo tiempo.
            sc.sync_mode = "FRAME_DROP"
        if _repro["si"] is not None:
            ws.enviar({"tipo": "reproduce", "si": si, "frame": f})
        _repro["si"] = si
        _repro["sinc"] = ahora
    elif si and _repro["frame"] is not None and (f < _repro["frame"] or f - _repro["frame"] > 30):
        # regresaste al inicio (o saltaste a otro frame) mientras se reproduce
        ws.enviar({"tipo": "salto", "frame": f})
        _repro["sinc"] = ahora
    elif si and ahora - (_repro.get("sinc") or 0) > 1.0:
        # cada segundo: dónde va Blender, para que rivet no se adelante ni se atrase (rivet solo se mueve si
        # se separaron más de unos frames)
        ws.enviar({"tipo": "salto", "frame": f, "sinc": True})
        _repro["sinc"] = ahora
    _repro["frame"] = f


def _ventana_para_play():
    for w in bpy.context.window_manager.windows:
        if w.screen:
            for ar in w.screen.areas:
                if ar.type in ("VIEW_3D", "DOPESHEET_EDITOR", "TIMELINE"):
                    return w, ar
            return w, None
    return None, None


def _rivet_reproducir(m):
    """rivet le dio play o pausa: Blender hace lo mismo, desde el mismo frame."""
    si = bool(m.get("si"))
    sc = bpy.context.scene
    if m.get("frame") is not None:
        sc.frame_set(int(m["frame"]))
    if si != _reproduciendo():
        w, ar = _ventana_para_play()
        if w is None:
            return
        kw = {"window": w, "screen": w.screen}
        if ar is not None:
            kw["area"] = ar
        with bpy.context.temp_override(**kw):
            if si:
                bpy.ops.screen.animation_play()
            else:
                bpy.ops.screen.animation_cancel(restore_frame=False)
    # que el vigilante no lo regrese como si lo hubieras hecho tú
    _repro["si"], _repro["frame"] = si, sc.frame_current
    # (y que no corrija el tiempo apenas arranca: al empezar Blender va un poco atrás)
    _repro["sinc"] = time.monotonic()


def _rivet_salto(m):
    if m.get("frame") is None:
        return
    sc = bpy.context.scene
    sc.frame_set(int(m["frame"]))
    _repro["frame"] = sc.frame_current


def _rivet_bucle(m):
    """rivet prendió o apagó su Bucle (o empezó en vivo): Blender hace lo mismo."""
    sc = bpy.context.scene
    si = bool(m.get("si"))
    if si and sc.playback_loop_mode not in ("INFINITE", "BOUNCE"):
        sc.playback_loop_mode = "INFINITE"
    elif not si and sc.playback_loop_mode in ("INFINITE", "BOUNCE"):
        sc.playback_loop_mode = "STOP_END_FRAME"
    _repro["modo"] = sc.playback_loop_mode  # (que el vigilante no se lo regrese a rivet)


def _rivet_autoclave(m):
    """rivet prendió o apagó su Auto-clave (o empezó en vivo): Blender hace lo mismo."""
    sc = bpy.context.scene
    si = bool(m.get("si"))
    if bool(sc.tool_settings.use_keyframe_insert_auto) != si:
        sc.tool_settings.use_keyframe_insert_auto = si
    _repro["auto"] = si  # (que el vigilante no se lo regrese a rivet)


ws._al_mensaje["bucle"] = _rivet_bucle
ws._al_mensaje["autoclave"] = _rivet_autoclave
ws._al_mensaje["reproducir"] = _rivet_reproducir
ws._al_mensaje["salto"] = _rivet_salto


def _camara_de_rivet():
    """rivet contó qué cámara se ve al reproducir: el panel de aquí se pone igual."""
    rv = ws.estado.get("rivet") or {}
    if "camRivet" not in rv or rv.get("camRivet") is None:
        return
    clave = {v: k for k, v in CAMARA_EN.items()}.get((bool(rv.get("camRivet")), bool(rv.get("camBlender"))))
    p = _prefs()
    if p is None or clave is None or p.camara_en == clave:
        return
    _cam["desde_rivet"] = True
    try:
        p.camara_en = clave
    finally:
        _cam["desde_rivet"] = False
    _redibujar()


def _ver_como_de_rivet():
    """rivet contó cómo se ven los huesos en su taller: aquí se ven igual."""
    rv = ws.estado.get("rivet") or {}
    v = rv.get("verComo")
    if v not in ("huesos", "uniones"):
        return
    clave = "UNIONES" if v == "uniones" else "HUESOS"
    p = _prefs()
    if p is None or p.ver_como == clave:
        return
    _ver["desde_rivet"] = True
    try:
        p.ver_como = clave
    finally:
        _ver["desde_rivet"] = False


_vista = {"si": False, "antes": []}


def _vista_camara():
    """Con "Blender" (o los dos): al reproducir (play o espacio), la vista 3D mira por la cámara de la toma y se
    queda así al parar (como cámara de rivet). Arrastrar la línea de tiempo no la activa. Para salir, gira la vista."""
    p = _prefs()
    quiere = p is not None and CAMARA_EN.get(p.camara_en, (True, False))[1]
    try:
        moviendo = any(w.screen and w.screen.is_animation_playing and not w.screen.is_scrubbing
                       for w in bpy.context.window_manager.windows)
    except Exception:  # noqa: BLE001
        moviendo = _reproduciendo()
    if moviendo and quiere and not _vista["si"]:
        if bpy.context.scene.camera is None:
            return
        for w in bpy.context.window_manager.windows:
            for ar in w.screen.areas:
                if ar.type == "VIEW_3D":
                    r3 = ar.spaces.active.region_3d
                    if r3.view_perspective == "CAMERA":
                        continue
                    _vista["antes"] = [x for x in _vista.get("antes", []) if x[0] != r3]
                    _vista["antes"].append((r3, r3.view_perspective, r3.view_location.copy(), r3.view_rotation.copy(),
                                            r3.view_distance))
                    r3.view_perspective = "CAMERA"
                    # que el recuadro de la cámara llene la vista (como en rivet), no chiquito en medio
                    reg = next((rg for rg in ar.regions if rg.type == "WINDOW"), None)
                    if reg is not None:
                        try:
                            with bpy.context.temp_override(window=w, area=ar, region=reg):
                                bpy.ops.view3d.view_center_camera()
                        except Exception:  # noqa: BLE001
                            pass
                    ar.tag_redraw()
        _vista.update(si=True, puesta=True)
    elif _vista["si"] and not moviendo:
        _vista.update(si=False)
    if not quiere and _vista.get("puesta"):
        # cambiaste la cámara a "rivet" (o ninguna): la vista de Blender sale de la cámara
        # (regresa a donde estabas viendo antes de entrar a la cámara)
        _vista["puesta"] = False
        for r3, per, loc, rot, dist in _vista.get("antes", []):
            try:
                if r3.view_perspective == "CAMERA":
                    r3.view_perspective = per
                    r3.view_location, r3.view_rotation, r3.view_distance = loc, rot, dist
            except (ReferenceError, AttributeError):
                pass
        _vista["antes"] = []
        _redibujar()


_rig_vivo = {"t": 0.0}


def _vigilar_rig():
    # cada segundo: si cambiaste el rig de un personaje que está en rivet, rivet lo pone al día (Blender manda)
    import time
    if not ws.conectado() or time.time() - _rig_vivo["t"] < 1.0:
        return
    _rig_vivo["t"] = time.time()
    for nombre in rig.vigilar():
        ws.enviar({"tipo": "rig", "armadura": nombre})
        servidor.anotar(T("rivet: el rig {} cambió", nombre))


# ---------------------------------------------------------------- lo elegido, igual en los dos (taller de rivet en vivo)
# Eliges un hueso aquí y en el taller de rivet se elige su pieza; eliges una pieza en el taller y aquí se elige su hueso.
_eleccion = {"ultimo": None}


def _arm_de_actor(actor):
    for o in bpy.data.objects:
        if o.type == "ARMATURE" and o.get("rivet_actor") == actor:
            return o
    return None


def _hueso_activo(ob):
    b = ob.data.edit_bones.active if ob.mode == "EDIT" else ob.data.bones.active
    return b.name if b and not b.name.startswith("rivet") else None


def _vigilar_eleccion():
    rv = ws.estado.get("rivet") or {}
    if not (ws.conectado() and rv.get("vivo") and rv.get("rig")):
        return
    ob = bpy.context.view_layer.objects.active
    if not (ob and ob.type == "ARMATURE" and ob.get("rivet_actor")) or ob.mode not in ("POSE", "EDIT"):
        return
    clave = (ob.name, taller.elegido(ob))
    if clave != _eleccion["ultimo"]:
        _eleccion["ultimo"] = clave
        # (hueso "": diste clic afuera; en el taller tampoco queda nada elegido)
        ws.enviar({"tipo": "hueso", "armadura": str(ob.get("rivet_actor")), "hueso": clave[1] or ""})


def _rivet_elegir(m):
    ob = _arm_de_actor(m.get("armadura"))
    n = m.get("hueso") or None
    if ob is None or (n is not None and n not in ob.data.bones):
        return
    if taller.elegido(ob) == n:
        # ya está así (p. ej. rivet repite lo que Blender le dijo): no se toca, así no se pierde lo demás elegido
        _eleccion["ultimo"] = (ob.name, n)
        return
    if ob.mode == "EDIT":
        E = ob.data.edit_bones
        for eb in E:
            eb.select = eb.select_head = eb.select_tail = False
        eb = E.get(n) if n else None
        if eb:
            eb.select = eb.select_head = eb.select_tail = True
            E.active = eb
    else:
        for pb in ob.pose.bones:
            try:
                pb.select = pb.name == n  # Blender 5: lo elegido está en el hueso de la pose
            except AttributeError:
                pb.bone.select = pb.name == n
        if n:
            ob.data.bones.active = ob.data.bones[n]
    _eleccion["ultimo"] = (ob.name, n)  # (no se le regresa a rivet)
    _redibujar()


ws._al_mensaje["elegir"] = _rivet_elegir


def _ws_tick():
    try:
        ws.atender()
        _vigilar_play()
        _vista_camara()
        _vigilar_rig()
        _vigilar_eleccion()
        taller.tick()
        jalar.tick()
    except Exception as e:  # noqa: BLE001
        print("rivet: ws", e)
    # sin rivet conectado no hay nada que vigilar tan seguido: Blender descansa (antes 33 veces por segundo siempre)
    return 0.03 if ws.conectado() else 0.1


def _prefs():
    try:
        return bpy.context.preferences.addons[__package__].preferences
    except (KeyError, AttributeError):
        return None


_auto = {"pedida": None, "preguntando": 0}


def _auto_vivo():
    """En vivo solo: rivet tiene una toma abierta y no está en vivo -> Blender abre su .blend y pide entrar en vivo
    (una vez por toma: si apagas en vivo en rivet, no se vuelve a prender hasta que cambies de toma)."""
    rv = ws.estado.get("rivet") or {}
    toma = rv.get("toma")
    clave = (str(rv.get("lugar") or ""), str(toma or ""))
    if not toma:
        _auto["pedida"] = None
        return
    p = _prefs()
    if p is not None and not p.vivo_auto:
        return
    if rv.get("vivo"):
        _auto["pedida"] = clave
        return
    if _auto["pedida"] == clave or not ws.conectado():
        return
    q = _rigs.get("quiero")
    if rv.get("rig") and q and time.time() < _rigs.get("quiero_hasta", 0) and str(toma) == blends.RIG + q:
        # lo abriste desde el panel Rigs de Blender: se entra en vivo de una vez, sin preguntar
        _rigs["quiero"] = None
        _auto["pedida"] = clave
        _entrar_vivo(clave[0], clave[1])
        return
    _auto["pedida"] = clave
    if time.time() - _auto["preguntando"] < 300:
        # ya hay una pregunta abierta (pasaste del taller a la toma): esa misma cambia sola, no se encima otra
        return
    if bpy.app.background:
        _entrar_vivo(clave[0], clave[1])
        return
    # Blender te pregunta (una vez por toma): nunca cambia de archivo sin que digas que sí
    wm = bpy.context.window_manager
    win = wm.windows[0] if wm.windows else None
    if win is None:
        return
    try:
        with bpy.context.temp_override(window=win, screen=win.screen):
            bpy.ops.rivet.preguntar_vivo("INVOKE_DEFAULT", toma=clave[1], lugar=clave[0], sucia=bool(rv.get("sucia")), rig=bool(rv.get("rig")))
    except Exception as e:  # noqa: BLE001
        print("rivet: preguntar en vivo", e)


def _extras_rivet(toma):
    """Lo que rivet dice de su toma abierta para que su .blend la siga: (nombre de antes, copia de, código del rig, código si es nueva)."""
    rv = ws.estado.get("rivet") or {}
    if str(rv.get("toma") or "") != str(toma or ""):
        return (None, None, None, None)
    return (rv.get("antes") or None, rv.get("copiarDe") or None, rv.get("rid") or None, rv.get("nueva") or None)


def _entrar_vivo(lugar, toma):
    try:
        blends.asegurar(lugar, toma, *_extras_rivet(toma))
    except Exception as e:  # noqa: BLE001
        servidor.anotar(T("no pude abrir el .blend de {}:", toma) + " " + str(e))
        return False
    pedir_vivo()
    servidor.anotar(T("entrando en vivo con {}", toma))
    return True


class RIVET_OT_preguntar_vivo(bpy.types.Operator):
    bl_idname = "rivet.preguntar_vivo"
    bl_label = "rivet está abierto"
    bl_description = "Trabajar en vivo con la toma que tienes abierta en rivet"
    bl_options = {"INTERNAL"}
    toma: bpy.props.StringProperty()
    lugar: bpy.props.StringProperty()
    sucia: bpy.props.BoolProperty()
    rig: bpy.props.BoolProperty()

    def invoke(self, context, event):
        _auto["preguntando"] = time.time()
        try:
            return context.window_manager.invoke_props_dialog(self, width=380, title=T("rivet está abierto"), confirm_text=T("Sí, en vivo"))
        except TypeError:  # Blender viejo: sin título ni texto del botón
            return context.window_manager.invoke_props_dialog(self, width=380)

    def cancel(self, context):
        _auto["preguntando"] = 0

    def _al_dia(self):
        """Lo que rivet tiene abierto ahora (pudo cambiar con la pregunta abierta)."""
        rv = ws.estado.get("rivet") or {}
        if not rv.get("toma"):
            return (self.toma, self.lugar, self.sucia, self.rig)
        return (str(rv["toma"]), str(rv.get("lugar") or ""), bool(rv.get("sucia")), bool(rv.get("rig")))

    def draw(self, context):
        L = self.layout
        toma, lugar, sucia, rig_ = self._al_dia()
        if rig_:
            nombre = toma[len(blends.RIG):] if blends.es_rig(toma) else toma
            L.label(text=T("En rivet estás editando el rig «{}» en el taller.", nombre), icon="ARMATURE_DATA")
            L.label(text=T("¿Trabajarlo en vivo aquí?"))
            if blends.de_rivet() != (lugar, toma):
                L.label(text=T("Blender guarda lo que tienes y abre el .blend de ese rig."), icon="FILE_BLEND")
            return
        L.label(text=T("En rivet tienes abierta «{}» (sin guardar).", toma) if sucia else T("En rivet tienes abierta «{}».", toma), icon="LINKED")
        L.label(text=T("¿Trabajarla en vivo aquí?"))
        actual = blends.de_rivet()
        if actual != (lugar, toma):
            L.label(text=T("Blender guarda lo que tienes y abre el .blend de esa toma."), icon="FILE_BLEND")

    def execute(self, context):
        _auto["preguntando"] = 0
        if not ws.conectado():
            self.report({"ERROR"}, T("rivet ya no está conectado"))
            return {"CANCELLED"}
        toma, lugar, _s, _r = self._al_dia()
        if _entrar_vivo(lugar, toma):
            self.report({"INFO"}, T("En vivo con rivet: «{}»", toma))
        return {"FINISHED"}


class RIVET_OT_vivo_ahora(bpy.types.Operator):
    bl_idname = "rivet.vivo_ahora"
    bl_label = "En vivo con rivet"
    bl_description = ("Abre el .blend de lo que tienes abierto en rivet (la toma o el rig del taller) y entran los dos en vivo. "
                      "Sirve si cerraste la pregunta sin querer")

    @classmethod
    def poll(cls, context):
        return ws.conectado()

    def execute(self, context):
        rv = ws.estado.get("rivet") or {}
        toma = rv.get("toma")
        if not toma:
            self.report({"ERROR"}, T("En rivet no hay nada abierto"))
            return {"CANCELLED"}
        if _entrar_vivo(str(rv.get("lugar") or ""), str(toma)):
            self.report({"INFO"}, T("En vivo con rivet: «{}»", toma))
        return {"FINISHED"}


def _boton_cabecera(self, context):
    """Botón fijo arriba en el visor mientras rivet tenga algo abierto y no estén en vivo: si la pregunta se cerró
    por un clic de más, entras con un clic."""
    if not ws.conectado():
        return
    rv = ws.estado.get("rivet") or {}
    if not rv.get("toma") or rv.get("vivo"):
        return
    self.layout.operator("rivet.vivo_ahora", text=T("En vivo con rivet"), icon="LINKED")


# ---------------------------------------------------------------- qué es cada hueso (como «¿Qué es?» del taller de rivet)
# Se guarda en el hueso (propiedad "rivet_tipo"). En vivo con el taller, rivet lo toma y ya no te pregunta.
TIPOS_HUESO = (("pierna", "Pierna"), ("brazo", "Brazo"), ("torso", "Torso"), ("cabeza", "Cabeza"), ("cola", "Cola"),
               ("ala", "Ala"), ("mandibula", "Mandíbula"), ("ojo", "Ojo"), ("suelto", "Suelto"))


def _arm_rivet(context):
    ob = context.active_object
    return ob if ob and ob.type == "ARMATURE" and ob.get("rivet_actor") else None


def _huesos_elegidos(context, ob):
    """Los huesos elegidos (Pose o Edit Mode), con el activo primero."""
    if ob.mode == "EDIT":
        act = ob.data.edit_bones.active
        sel = [b for b in ob.data.edit_bones if b.select]
    else:
        act = ob.data.bones.active
        # (Blender 5: lo elegido está en el hueso de la pose; antes, en el hueso)
        sel = [pb.bone for pb in ob.pose.bones if getattr(pb, "select", None) or getattr(pb.bone, "select", False)]
    lista = ([act] if act else []) + [b for b in sel if b != act]
    return [b for b in lista if not b.name.startswith("rivet")]


class RIVET_OT_tipo_hueso(bpy.types.Operator):
    bl_idname = "rivet.tipo_hueso"
    bl_label = "Qué es este hueso"
    bl_description = "Le dice a rivet qué es (como «¿Qué es?» del taller): a los huesos elegidos"
    bl_options = {"REGISTER", "UNDO"}
    tipo: bpy.props.StringProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return _arm_rivet(context) is not None

    def execute(self, context):
        ob = _arm_rivet(context)
        hs = _huesos_elegidos(context, ob)
        if not hs:
            self.report({"ERROR"}, T("Elige un hueso"))
            return {"CANCELLED"}
        for b in hs:
            if self.tipo:
                b["rivet_tipo"] = self.tipo
            elif "rivet_tipo" in b:
                del b["rivet_tipo"]
        for a in context.screen.areas:
            a.tag_redraw()
        return {"FINISHED"}


class RIVET_PT_hueso(bpy.types.Panel):
    bl_label = "Qué es"
    bl_idname = "RIVET_PT_hueso"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "rivet rigs"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        return _arm_rivet(context) is not None

    def draw(self, context):
        L = self.layout
        ob = _arm_rivet(context)
        hs = _huesos_elegidos(context, ob)
        if not hs:
            L.label(text=T("Elige un hueso (Pose o Edit Mode)"), icon="INFO")
            return
        b = hs[0]
        L.label(text=b.name if len(hs) == 1 else T("{} y {} más", b.name, len(hs) - 1), icon="BONE_DATA")
        ahora = b.get("rivet_tipo")
        g = L.grid_flow(columns=3, even_columns=True, align=True)
        for tid, nombre in TIPOS_HUESO:
            op = g.operator("rivet.tipo_hueso", text=T(nombre), depress=(ahora == tid))
            op.tipo = tid
        fila = L.row()
        fila.enabled = ahora is not None
        fila.operator("rivet.tipo_hueso", text=T("Quitar"), icon="X").tipo = ""
        if ahora is None:
            L.label(text=T("Sin decir: rivet te lo pregunta"), icon="QUESTION")


CLASES = CLASES + (RIVET_OT_preguntar_vivo, RIVET_OT_vivo_ahora, RIVET_OT_tipo_hueso, RIVET_PT_hueso)

# ---------------------------------------------------------------- panel N › rivet › Rigs
# Con rivet conectado: los rigs de tu lugar (los mismos de rivet › Rigs › Editar un rig) y los de tu biblioteca; «Taller»
# le pide a rivet que lo abra en su taller y Blender entra en vivo con su .blend. «Mandar a rivet» arma en el lugar el
# Armature que hiciste aquí. Sin rivet: los .blend de tus rigs, para trabajarlos y que rivet los ponga al día al volver.
_rigs = {"lugar": [], "total": 0, "taller": None, "cuando": 0.0, "aviso": "", "quiero": None, "quiero_hasta": 0.0}
MAX_FILAS = 8


def _pedir_rigs():
    if ws.conectado():
        ws.enviar({"tipo": "pedirRigs"})


def _rivet_rigs(m):
    _rigs["lugar"] = [x for x in (m.get("lugar") or []) if isinstance(x, dict) and x.get("n")]
    _rigs["total"] = int(m.get("total") or len(_rigs["lugar"]))
    _rigs["taller"] = m.get("taller")
    _rigs["cuando"] = time.time()
    _redibujar()


def _rivet_aviso(m):
    _rigs["aviso"] = str(m.get("texto") or "")
    servidor.anotar(_rigs["aviso"])
    _redibujar()


def _rivet_rig_creado(m):
    if m.get("malla"):
        _rigs["aviso"] = T("«{}» ya está en tu lugar de rivet con su malla: dale Subir en rivet para que se quede", m.get("modelo") or m.get("armadura") or "")
    else:
        _rigs["aviso"] = T("«{}» ya está en tu lugar de rivet", m.get("modelo") or m.get("armadura") or "")
    _redibujar()


def _biblioteca():
    """Los rigs de tu biblioteca (Documentos/rivet/biblioteca): solo se leen los nombres."""
    c = os.path.join(os.path.expanduser("~"), "Documents", "rivet", "biblioteca")
    try:
        return sorted((os.path.splitext(x)[0] for x in os.listdir(c) if x.endswith(".rbxm")), key=str.lower)
    except OSError:
        return []


def _rigs_en_blender():
    """Los .blend de rigs que ya trabajaste con el taller: [(carpeta del lugar, rig, ruta)]."""
    base = blends.carpeta()
    out = []
    try:
        for lugar in sorted(os.listdir(base)):
            c = os.path.join(base, lugar, "rigs")
            if not os.path.isdir(c):
                continue
            for x in sorted(os.listdir(c), key=str.lower):
                if x.endswith(".blend"):
                    out.append((lugar, x[:-6], os.path.join(c, x)))
    except OSError:
        pass
    return out


def _al_rivet_rigs():
    # rivet cambió de toma o de taller: la lista se pone al día (sin pedirla a cada rato)
    if ws.conectado() and time.time() - _rigs["cuando"] > 20:
        _rigs["cuando"] = time.time()
        _pedir_rigs()


ws._al_mensaje["rigs"] = _rivet_rigs
ws._al_mensaje["aviso"] = _rivet_aviso
ws._al_mensaje["rigCreado"] = _rivet_rig_creado
ws._al_conectar.append(_pedir_rigs)
ws._al_rivet.append(_al_rivet_rigs)
ws._al_cerrar.append(lambda: _rigs.update(lugar=[], total=0, taller=None, cuando=0.0, quiero=None))


class RIVET_OT_rigs_lista(bpy.types.Operator):
    bl_idname = "rivet.rigs_lista"
    bl_label = "Volver a pedir la lista"
    bl_description = "Le pide a rivet otra vez los rigs de tu lugar"

    @classmethod
    def poll(cls, context):
        return ws.conectado()

    def execute(self, context):
        _rigs["aviso"] = ""
        _pedir_rigs()
        return {"FINISHED"}


class RIVET_OT_abrir_rig(bpy.types.Operator):
    bl_idname = "rivet.abrir_rig"
    bl_label = "Taller"
    bl_description = ("Lo abre en el taller de rivet y aquí entran en vivo con su .blend (el tuyo se guarda antes). "
                      "Lo que cambies en los dos lados se ve en el otro; en rivet, Guardar lo pasa a tu modelo")
    nombre: bpy.props.StringProperty()
    id: bpy.props.IntProperty()
    de: bpy.props.StringProperty(default="lugar")

    @classmethod
    def poll(cls, context):
        return ws.conectado()

    def execute(self, context):
        if not ws.enviar({"tipo": "abrirRig", "nombre": self.nombre, "id": self.id, "de": self.de}):
            self.report({"ERROR"}, T("rivet no está conectado"))
            return {"CANCELLED"}
        _rigs["quiero"] = self.nombre
        _rigs["quiero_hasta"] = time.time() + 30
        _rigs["aviso"] = ""
        self.report({"INFO"}, T("Abriendo «{}» en el taller de rivet…", self.nombre))
        return {"FINISHED"}


def _arm_elegido(context):
    # el Armature que elegiste, o el de la malla que elegiste
    ob = context.active_object
    if ob is None:
        return None
    if ob.type == "ARMATURE":
        return ob
    if ob.type == "MESH":
        for m in ob.modifiers:
            if m.type == "ARMATURE" and m.object:
                return m.object
        if ob.parent and ob.parent.type == "ARMATURE":
            return ob.parent
    return None


class RIVET_OT_rig_nuevo(bpy.types.Operator):
    bl_idname = "rivet.rig_nuevo"
    bl_label = "Mandar a rivet como rig nuevo"
    bl_description = ("Arma en tu lugar de Roblox Studio el Armature elegido (huesos, controles y restricciones). "
                      "Queda en rivet › Rigs › Editar un rig, y lo que le cambies aquí se pone al día allá")

    copia: bpy.props.BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return ws.conectado() and _arm_elegido(context) is not None

    def execute(self, context):
        ob = _arm_elegido(context)
        if ob.get("rivet_actor"):
            if not self.copia:
                return {"CANCELLED"}
            for k in list(ob.keys()):  # copia nueva: se olvida del rig que ya estaba en rivet
                if k.startswith("rivet"):
                    del ob[k]
        try:
            r = rig.exportar(ob.name)
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if not r["huesos"]:
            self.report({"ERROR"}, T("Ese Armature no tiene huesos"))
            return {"CANCELLED"}
        if not ws.enviar({"tipo": "rigNuevo", "armadura": ob.name}):
            self.report({"ERROR"}, T("rivet no está conectado"))
            return {"CANCELLED"}
        _rigs["aviso"] = T("Armando «{}» en rivet…", ob.name)
        self.report({"INFO"}, _rigs["aviso"])
        return {"FINISHED"}


class RIVET_OT_malla_actualizar(bpy.types.Operator):
    bl_idname = "rivet.malla_actualizar"
    bl_label = "Actualizar malla en rivet"
    bl_description = ("Cambiaste la malla de este modelo: rivet pone la nueva en el mismo rig (sin copias). "
                      "Tus tomas y claves no se tocan; luego te guía para subirla a Roblox")

    @classmethod
    def poll(cls, context):
        ob = _arm_elegido(context)
        return ws.conectado() and ob is not None and bool(ob.get("rivet_actor"))

    def execute(self, context):
        ob = _arm_elegido(context)
        if not ws.enviar({"tipo": "mallaNueva", "armadura": ob.name}):
            self.report({"ERROR"}, T("rivet no está conectado"))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Mandando la malla nueva de «{}» a rivet…", ob.name))
        return {"FINISHED"}


class RIVET_OT_abrir_rig_blend(bpy.types.Operator):
    bl_idname = "rivet.abrir_rig_blend"
    bl_label = "Abrir"
    bl_description = ("Abre aquí el .blend de este rig (el tuyo se guarda antes). Al guardarlo con Cmd+S, "
                      "rivet te pregunta si lo pone al día la próxima vez que se conecten")
    lugar: bpy.props.StringProperty()
    rig: bpy.props.StringProperty()

    def execute(self, context):
        try:
            blends.asegurar(self.lugar, blends.RIG + self.rig)
        except Exception as e:  # noqa: BLE001
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Rig «{}» abierto. Cmd+S lo deja para rivet", self.rig))
        return {"FINISHED"}


def _filas(L, nombres, buscar, de, icono):
    """Hasta MAX_FILAS renglones (nombre + Taller); regresa cuántos coinciden."""
    b = buscar.strip().lower()
    hay = [x for x in nombres if not b or b in x[0].lower()]
    col = L.column(align=True)
    for (n, i, ic) in hay[:MAX_FILAS]:
        fila = col.split(factor=0.66, align=True)  # el nombre manda: es lo que buscas
        fila.label(text=n, icon=ic or icono)
        op = fila.operator("rivet.abrir_rig", text=T("Taller"), icon="TOOL_SETTINGS")
        op.nombre, op.id, op.de = n, i, de
    if len(hay) > MAX_FILAS:
        col.label(text=T("y {} más: búscalo arriba", len(hay) - MAX_FILAS))
    return len(hay)


class RIVET_PT_rigs(bpy.types.Panel):
    bl_label = "Rigs"
    bl_idname = "RIVET_PT_rigs"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "rivet rigs"
    bl_order = 0

    def draw(self, context):
        L = self.layout
        wm = context.window_manager
        p = _prefs()
        if p is not None:
            fila = L.row(align=True)
            fila.label(text=T("Ver como"))
            fila.prop(p, "ver_como", expand=True)
        if ws.conectado():
            rv = ws.estado.get("rivet") or {}
            if rv.get("rig") and rv.get("toma"):
                L.label(text=T("En el taller de rivet: {}", str(rv["toma"])[len(blends.RIG):]), icon="TOOL_SETTINGS")
            ob = _arm_elegido(context)
            if ob is not None and ob.get("rivet_actor"):
                L.label(text=T("«{}» ya está en rivet", ob.name), icon="LINKED")
                L.label(text=T("Huesos y controles se ponen al día solos"))
                L.operator("rivet.malla_actualizar", icon="FILE_REFRESH")
                L.operator("rivet.rig_nuevo", text=T("Mandar otra copia a rivet"), icon="DUPLICATE").copia = True
            elif ob is not None:
                L.operator("rivet.rig_nuevo", text=T("Mandar «{}» a rivet", ob.name), icon="EXPORT")
            else:
                L.label(text=T("Para mandar tu modelo a rivet, elígelo en la escena"), icon="INFO")
            fila = L.row(align=True)
            fila.prop(wm, "rivet_rigs_buscar", text="", icon="VIEWZOOM")
            fila.operator("rivet.rigs_lista", text="", icon="FILE_REFRESH")
            caja = L.box()
            caja.label(text=T("En tu lugar ({})", _rigs["total"]) if _rigs["cuando"] else T("En tu lugar"), icon="WORLD")
            if not _rigs["cuando"]:
                caja.label(text=T("Abre la ventana de rivet para ver tus rigs"), icon="INFO")
            elif not _rigs["lugar"]:
                caja.label(text=T("No hay modelos con rig en tu lugar"))
            else:
                n = _filas(caja, [(x["n"], int(x.get("id") or 0), "OUTLINER_OB_ARMATURE" if x.get("pj") else "ARMATURE_DATA")
                                  for x in _rigs["lugar"]], wm.rivet_rigs_buscar, "lugar", "ARMATURE_DATA")
                if not n:
                    caja.label(text=T("Ninguno se llama así"))
            bib = _biblioteca()
            if bib:
                caja = L.box()
                caja.label(text=T("Tu biblioteca ({})", len(bib)), icon="ASSET_MANAGER")
                if not _filas(caja, [(x, 0, None) for x in bib], wm.rivet_rigs_buscar, "biblioteca", "ARMATURE_DATA"):
                    caja.label(text=T("Ninguno se llama así"))
            if _rigs["aviso"]:
                L.label(text=_rigs["aviso"], icon="INFO")
        else:
            L.label(text=T("Conecta con rivet para ver los rigs de tu lugar"), icon="UNLINKED")
            rs = _rigs_en_blender()
            if rs:
                caja = L.box()
                caja.label(text=T("Tus rigs en Blender (sin rivet):"), icon="FILE_BLEND")
                for (lugar, n, _r) in rs[:MAX_FILAS * 2]:
                    fila = caja.row(align=True)
                    fila.label(text=n, icon="ARMATURE_DATA")
                    op = fila.operator("rivet.abrir_rig_blend", icon="FILE_FOLDER")
                    op.lugar, op.rig = lugar, n
        L.separator()
        # siempre dice con qué personaje trabajan los botones de abajo (si hay varios, el que elijas)
        caja = L.box()
        arm = malla.armadura(context)
        if arm is None:
            caja.label(text=T("Elige tu personaje en la escena (su Armature o su malla)"), icon="INFO")
            return
        ms = malla.mallas_de(arm)
        caja.label(text=T("Personaje: {}", arm.name), icon="OUTLINER_OB_ARMATURE")
        if ms:
            caja.label(text=T("Malla: {}", ", ".join(m.name for m in ms[:3]) + ("…" if len(ms) > 3 else "")), icon="MESH_DATA")
        else:
            caja.label(text=T("No tiene malla pegada"), icon="ERROR")
        caja.operator("rivet.exportar_rig", icon="CHECKMARK")
        if ms:
            caja.operator("rivet.exportar_malla", text=T("Sacar archivo para Studio"), icon="EXPORT")


CLASES = CLASES + (RIVET_OT_rigs_lista, RIVET_OT_abrir_rig, RIVET_OT_rig_nuevo, RIVET_OT_malla_actualizar, RIVET_OT_abrir_rig_blend, RIVET_PT_rigs)
CLASES = CLASES + deslizadores.CLASES


def _redibujar():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()


ws._al_rivet.append(_redibujar)
ws._al_rivet.append(_auto_vivo)
ws._al_rivet.append(_camara_de_rivet)
ws._al_rivet.append(_ver_como_de_rivet)
ws._al_cerrar.append(_redibujar)
ws._al_cerrar.append(lambda: _auto.update(pedida=None))
# rivet se volvió a conectar (recargaste el plugin, o lo cerraste y abriste): Blender vuelve a preguntar
ws._al_conectar.append(lambda: _auto.update(pedida=None))


@bpy.app.handlers.persistent
def _al_cambiar(*_a):
    # algo cambió en Blender (claves, pose, frame): se le avisa a rivet al instante (si no es rivet el que lo cambió)
    if not servidor.estado.get("aplicando"):
        ws.avisar_cambio()


def _reidiomar():
    # los botones, ayudas y opciones se registran otra vez, ya en el idioma nuevo (las preferencias y el botón de WASD se
    # quedan: sus textos se ponen al dibujar)
    idioma.olvidar()
    for c in reversed(CLASES[1:]):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
    for c in CLASES[1:]:
        idioma.traducir_clase(c)
        bpy.utils.register_class(c)
    try:
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:
                a.tag_redraw()
    except AttributeError:
        pass
    return None


def register():
    # el idioma: al principio sin preferencias todavía (automático); si elegiste otro, se vuelven a poner los textos
    idioma.olvidar()
    deslizadores.register()
    for c in CLASES:
        idioma.traducir_clase(c)
        bpy.utils.register_class(c)
    bpy.types.WindowManager.rivet_rigs_buscar = bpy.props.StringProperty(name="Buscar", description="Busca un rig por su nombre")
    antes = idioma.actual()
    idioma.olvidar()
    if idioma.actual() != antes:
        bpy.app.timers.register(_reidiomar, first_interval=0.01)
    navegar.register()
    taller.register()
    # al principio de la cabecera: en una ventana angosta lo del final no se ve
    bpy.types.VIEW3D_HT_header.prepend(_boton_cabecera)
    if not bpy.app.timers.is_registered(servidor.atender_cola):
        bpy.app.timers.register(servidor.atender_cola, persistent=True)
    if _al_guardar not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(_al_guardar)
    for lista in (bpy.app.handlers.load_post, bpy.app.handlers.load_factory_startup_post):
        if animacion.olvidar_sinc not in lista:
            lista.append(animacion.olvidar_sinc)
    if not bpy.app.timers.is_registered(_revisar):
        bpy.app.timers.register(_revisar, first_interval=2.0, persistent=True)
    if not bpy.app.timers.is_registered(_ws_tick):
        bpy.app.timers.register(_ws_tick, persistent=True)
    if not bpy.app.timers.is_registered(fisica.revisar):
        bpy.app.timers.register(fisica.revisar, first_interval=1.5, persistent=True)
    # (deshacer y rehacer también son cambios: se avisan al instante)
    for lista in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.frame_change_post,
                  bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _al_cambiar not in lista:
            lista.append(_al_cambiar)
    # se conecta solo al abrir Blender (sin internet: solo 127.0.0.1)
    if not bpy.app.background or os.environ.get("RIVET_PRUEBA"):
        servidor.prender(leer_codigo())


def unregister():
    servidor.apagar()
    deslizadores.unregister()
    try:
        navegar.unregister()
    except Exception as e:  # noqa: BLE001
        print("rivet: navegar", e)
    try:
        taller.unregister()
    except Exception as e:  # noqa: BLE001
        print("rivet: taller", e)
    try:
        bpy.types.VIEW3D_HT_header.remove(_boton_cabecera)
    except Exception:  # noqa: BLE001
        pass
    if bpy.app.timers.is_registered(servidor.atender_cola):
        bpy.app.timers.unregister(servidor.atender_cola)
    if bpy.app.timers.is_registered(_revisar):
        bpy.app.timers.unregister(_revisar)
    if bpy.app.timers.is_registered(_ws_tick):
        bpy.app.timers.unregister(_ws_tick)
    if bpy.app.timers.is_registered(fisica.revisar):
        bpy.app.timers.unregister(fisica.revisar)
    for lista in (bpy.app.handlers.load_post, bpy.app.handlers.load_factory_startup_post):
        if animacion.olvidar_sinc in lista:
            lista.remove(animacion.olvidar_sinc)
    for lista in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.frame_change_post,
                  bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        for h in list(lista):
            if getattr(h, "__name__", "") == "_al_cambiar" and getattr(h, "__module__", "") == __name__:
                lista.remove(h)
    for h in list(bpy.app.handlers.save_post):
        if getattr(h, "__name__", "") == "_al_guardar" and getattr(h, "__module__", "") == __name__:
            bpy.app.handlers.save_post.remove(h)
    for c in reversed(CLASES):
        bpy.utils.unregister_class(c)
    try:
        del bpy.types.WindowManager.rivet_rigs_buscar
    except AttributeError:
        pass
