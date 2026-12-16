# rivet · Blender sigue a rivet.
#   · rivet cierra la toma, apaga "en vivo" o se cierra (o deja de contestar unos segundos): los personajes de rivet
#     quedan bloqueados (no se pueden elegir) para que no los muevas por accidente.
#   · Se anota la huella de las claves al cerrar: si al volver rivet algo cambió en Blender, rivet te pregunta
#     qué hacer (nunca se sincroniza solo encima de lo otro).
#   · El panel tiene "Desbloquear" para trabajar en Blender sin rivet (esos cambios también se avisan al volver).
# Todo se guarda en la escena (sobrevive a guardar y abrir el .blend).
import time
import bpy

from .idioma import T

SILENCIO = 6.0  # segundos sin saber de rivet (estando en vivo) para darlo por cerrado
SILENCIO_CONECTADO = 45.0  # lo mismo, pero con la conexión directa todavía abierta (Studio trabado, no cerrado)

estado = {"vivo": False, "ultimo": 0.0}


def _objetos():
    """Los personajes y cosas de rivet (no los viejos ni la fuente escondida)."""
    for ob in bpy.data.objects:
        if ob.get("rivet_fuente"):
            continue
        a = ob.get("rivet_actor") or ob.get("rivet_suelto")
        if a and not str(a).endswith("(viejo)"):
            yield ob
            yield from ob.children_recursive


def _bloquear(si):
    vl = bpy.context.view_layer
    for ob in _objetos():
        if si:
            if ob.mode != "OBJECT" and vl.objects.active == ob:
                try:
                    bpy.ops.object.mode_set(mode="OBJECT")
                except Exception:  # noqa: BLE001
                    pass
            if not ob.hide_select:
                ob["rivet_bloq"] = 1
                ob.hide_select = True
            try:
                ob.select_set(False)
            except RuntimeError:
                pass
        elif ob.get("rivet_bloq"):
            ob.hide_select = False
            del ob["rivet_bloq"]


def cerrado():
    sc = bpy.context.scene
    return bool(sc.get("rivet_cerrado"))


def cerrar(motivo, huella):
    """rivet se fue: bloquea y anota la huella de ahorita."""
    sc = bpy.context.scene
    estaba_vivo = estado.get("vivo")
    estado["vivo"] = False
    if sc.get("rivet_cerrado"):
        return
    sc["rivet_cerrado"] = time.strftime("%H:%M")
    sc["rivet_motivo"] = motivo
    sc["rivet_huella_cierre"] = str(huella)
    _bloquear(True)
    # el .blend de la toma se guarda solo: así puedes cerrar Blender sin que te pregunte (tu trabajo ya quedó)
    try:
        from . import blends
        if blends.de_rivet() and bpy.data.filepath and bpy.data.is_dirty:
            blends.guardar()
    except Exception as e:  # noqa: BLE001
        print("rivet: guardar al cerrar", e)
    # rivet se cerró de golpe estando en vivo (no lo apagaste tú): lo de aquí queda para rivet, aunque Blender
    # también se cierre después. Al volver a abrir rivet, te ofrece cargar esto en vez de su copia de recuperación.
    try:
        from . import ws
        rv = ws.estado.get("rivet") or ws.estado.get("rivet_antes") or {}
    except Exception:  # noqa: BLE001
        rv = {}
    # (si rivet contó que tenía todo guardado, no hace falta)
    if estaba_vivo and motivo not in ("en vivo apagado", "toma cerrada") and rv.get("sucia") is not False and not rv.get("rig"):
        try:
            from . import tomas
            tomas.guardar_para_rivet(lambda _x: huella, forzar=True, motivo="rivet se cerró")
        except Exception as e:  # noqa: BLE001
            print("rivet: respaldo para rivet", e)
    for w in bpy.context.window_manager.windows:
        for ar in w.screen.areas:
            ar.tag_redraw()


def desbloquear():
    """Para trabajar en Blender sin rivet: se puede mover todo; al volver rivet, se avisa lo que cambió."""
    sc = bpy.context.scene
    sc["rivet_sin_rivet"] = time.strftime("%H:%M")
    _bloquear(False)


def abrir(toma, huella):
    """rivet volvió (o se prendió en vivo). Regresa si Blender tiene cambios que rivet no ha visto."""
    sc = bpy.context.scene
    estado["vivo"] = True
    estado["ultimo"] = time.monotonic()
    r = {"cambios": None, "toma": sc.get("rivet_toma_vivo") or ""}
    h0 = sc.get("rivet_huella_cierre")
    if sc.get("rivet_cerrado") and h0 is not None and str(h0) != str(huella):
        r["cambios"] = sc.get("rivet_sin_rivet") or sc.get("rivet_cerrado")
    for k in ("rivet_cerrado", "rivet_motivo", "rivet_huella_cierre", "rivet_sin_rivet"):
        if k in sc:
            del sc[k]
    _bloquear(False)
    return r


def latido():
    estado["ultimo"] = time.monotonic()


def revisar(huella_fn):
    """Temporizador: si rivet estaba en vivo y dejó de contestar, se da por cerrado."""
    # con la conexión directa abierta, Studio sigue vivo aunque se trabe un rato (p. ej. cuando guarda su copia
    # de auto-recovery): se le espera más. Si Studio se cierra o truena, la conexión se cae y cuenta lo normal.
    limite = SILENCIO
    try:
        from . import ws
        if ws.conectado():
            limite = SILENCIO_CONECTADO
    except Exception:  # noqa: BLE001
        pass
    if estado["vivo"] and time.monotonic() - estado["ultimo"] > limite:
        try:
            cerrar("rivet dejó de contestar", huella_fn(None))
        except Exception as e:  # noqa: BLE001
            print("rivet: cerrar", e)
            estado["vivo"] = False
    return 1.0


def dibujar(L):
    sc = bpy.context.scene
    if not sc.get("rivet_cerrado"):
        return
    caja = L.box()
    if sc.get("rivet_sin_rivet"):
        caja.label(text=T("Trabajando sin rivet desde las {}", sc["rivet_sin_rivet"]), icon="UNLOCKED")
        caja.label(text=T("Al volver, rivet te pregunta qué hacer con esto"))
    else:
        caja.label(text=T("rivet está cerrado ({})", sc["rivet_cerrado"]), icon="LOCKED")
        caja.label(text=T("Tus personajes de rivet están bloqueados"))
        caja.operator("rivet.desbloquear", icon="UNLOCKED")
