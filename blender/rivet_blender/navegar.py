# rivet · moverse en la vista 3D de Blender como en Studio
# Con el botón "Moverse con WASD" prendido (arriba de la vista 3D) y el mouse encima de la vista: W/A/S/D
# adelante/izquierda/atrás/derecha, E subir, Q bajar, Shift despacio; clic derecho apretado + mover el mouse =
# voltear, y con el clic derecho apretado la rueda cambia la velocidad. Con Cmd/Ctrl/Alt las letras siguen
# siendo atajos de Blender. Apagado, no hace nada.
import time
import bpy
from mathutils import Quaternion, Vector

from .idioma import T

TECLAS = {"W": (0, 0, -1), "S": (0, 0, 1), "A": (-1, 0, 0), "D": (1, 0, 0), "E": (0, 1, 0), "Q": (0, -1, 0)}
SENS = 0.004  # radianes por pixel al voltear
estado = {"prendido": False, "vel": 16.0}


def _vista_bajo_mouse(ctx, event):
    """El área y la región 3D que están bajo el mouse (o None)."""
    for ar in ctx.window.screen.areas:
        if ar.type != "VIEW_3D":
            continue
        for rg in ar.regions:
            if rg.type == "WINDOW" and rg.x <= event.mouse_x < rg.x + rg.width and rg.y <= event.mouse_y < rg.y + rg.height:
                return ar, rg
    return None, None


class RIVET_OT_navegar(bpy.types.Operator):
    """Prendido: W/A/S/D para moverte y Q/E para bajar/subir (con el mouse encima de la vista 3D), clic derecho apretado para voltear, Shift despacio, rueda con clic derecho = velocidad. Apágalo para usar esas teclas como atajos de Blender"""
    bl_idname = "rivet.navegar"
    bl_label = "Moverse con WASD"

    def invoke(self, context, event):
        if estado["prendido"]:
            estado["prendido"] = False  # el que ya corre lo ve y se apaga
            _redibujar(context)
            return {"FINISHED"}
        estado["prendido"] = True
        self.volando = False
        self.teclas = set()
        self.r3k = self.areak = None
        self.r3 = None
        self.area = None
        self.t = time.monotonic()
        self.timer = context.window_manager.event_timer_add(1 / 60, window=context.window)
        context.window_manager.modal_handler_add(self)
        _redibujar(context)
        return {"RUNNING_MODAL"}

    def _empezar(self, context, event, ar):
        r3 = ar.spaces.active.region_3d
        if r3.view_perspective == "CAMERA":
            r3.view_perspective = "PERSP"  # sale de la cámara desde donde está la cámara
        if r3.view_perspective == "ORTHO":
            r3.view_perspective = "PERSP"
        # que el centro de giro sea el ojo (voltear como en Studio, no girar alrededor de un punto)
        adelante = r3.view_rotation @ Vector((0, 0, -1))
        self.dist0 = r3.view_distance
        ojo = r3.view_location - adelante * r3.view_distance
        r3.view_distance = 0.0
        r3.view_location = ojo
        self.r3, self.area = r3, ar
        self.volando = True
        self.ult = (event.mouse_x, event.mouse_y)
        self.t = time.monotonic()

    def _terminar(self):
        r3 = self.r3
        if r3 is not None:
            try:
                adelante = r3.view_rotation @ Vector((0, 0, -1))
                r3.view_location = r3.view_location + adelante * self.dist0
                r3.view_distance = self.dist0
            except (ReferenceError, AttributeError):
                pass
        self.volando = False
        self.r3 = None

    def _acabar(self, context):
        if self.volando:
            self._terminar()
        context.window_manager.event_timer_remove(self.timer)
        _redibujar(context)
        return {"CANCELLED"}

    def _teclas(self, context, event):
        """W/A/S/D/Q/E con el mouse encima de una vista 3D: moverse (con o sin clic derecho). Regresa True si las usó."""
        if event.type not in TECLAS:
            return False
        if event.value == "RELEASE":
            if event.type in self.teclas:
                self.teclas.discard(event.type)
                return True
            return False
        if event.value != "PRESS" or event.ctrl or event.alt or event.oskey:
            return False
        if not self.volando:
            ar, _rg = _vista_bajo_mouse(context, event)
            if ar is None:
                return False
            r3 = ar.spaces.active.region_3d
            if r3.view_perspective == "CAMERA":
                r3.view_perspective = "PERSP"  # sale de la cámara desde donde está la cámara
            self.r3k, self.areak = r3, ar
        self.teclas.add(event.type)
        self.t = time.monotonic()
        return True

    def modal(self, context, event):
        if not estado["prendido"]:
            return self._acabar(context)
        if self._teclas(context, event):
            return {"RUNNING_MODAL"}
        if event.type == "TIMER":
            ahora = time.monotonic()
            dt = min(0.1, ahora - self.t)
            self.t = ahora
            r3, ar = (self.r3, self.area) if self.volando else (getattr(self, "r3k", None), getattr(self, "areak", None))
            if self.teclas and r3 is not None:
                d = Vector()
                for k in self.teclas:
                    d += Vector(TECLAS[k])
                try:
                    if d.length:
                        vel = estado["vel"] * (0.25 if event.shift else 1.0)
                        mov = r3.view_rotation @ Vector((d.x, 0, d.z))
                        mov.z += d.y  # Q/E: abajo/arriba del mundo
                        if mov.length:
                            r3.view_location = r3.view_location + mov.normalized() * vel * dt
                            ar.tag_redraw()
                except (ReferenceError, AttributeError):
                    self.teclas = set()
            return {"PASS_THROUGH"}
        if not self.volando:
            if event.type == "RIGHTMOUSE" and event.value == "PRESS" and not (event.ctrl or event.alt or event.oskey):
                ar, _rg = _vista_bajo_mouse(context, event)
                if ar is not None:
                    self._empezar(context, event, ar)
                    return {"RUNNING_MODAL"}
            return {"PASS_THROUGH"}
        # clic derecho apretado: el mouse voltea la vista y la rueda cambia la velocidad
        try:
            r3 = self.r3
            r3.view_rotation
        except (ReferenceError, AttributeError):
            self._terminar()
            return {"PASS_THROUGH"}
        if event.type == "RIGHTMOUSE" and event.value == "RELEASE":
            self.r3k, self.areak = self.r3, self.area
            self._terminar()
            return {"RUNNING_MODAL"}
        if event.type in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
            dx = event.mouse_x - self.ult[0]
            dy = event.mouse_y - self.ult[1]
            self.ult = (event.mouse_x, event.mouse_y)
            q = r3.view_rotation
            giro = Quaternion((0, 0, 1), -dx * SENS)  # de lado, alrededor de "arriba" del mundo
            lado = q @ Vector((1, 0, 0))
            q2 = giro @ Quaternion(lado, dy * SENS) @ q
            # sin darse la vuelta de cabeza
            if (q2 @ Vector((0, 1, 0))).z > 0.02:
                r3.view_rotation = q2
            else:
                r3.view_rotation = giro @ q
            self.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE"):
            estado["vel"] = max(1.0, min(400.0, estado["vel"] * (1.25 if event.type == "WHEELUPMOUSE" else 0.8)))
            return {"RUNNING_MODAL"}
        if event.type in ("LEFT_SHIFT", "RIGHT_SHIFT"):
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}


def _redibujar(context):
    try:
        for ar in context.window.screen.areas:
            if ar.type == "VIEW_3D":
                ar.tag_redraw()
    except AttributeError:
        pass


def boton(self, context):
    """El botón arriba de la vista 3D."""
    self.layout.operator("rivet.navegar", text=T("Moverse con WASD"), icon="VIEW_PAN", depress=estado["prendido"])


CLASES = (RIVET_OT_navegar,)


@bpy.app.handlers.persistent
def _al_abrir(*_a):
    # al abrir otro archivo Blender corta el modo: el botón se ve apagado
    estado["prendido"] = False


def register():
    for c in CLASES:
        bpy.utils.register_class(c)
    bpy.types.VIEW3D_HT_header.prepend(boton)  # al principio: en ventanas angostas el final no se ve
    if _al_abrir not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(_al_abrir)


def unregister():
    estado["prendido"] = False
    for h in list(bpy.app.handlers.load_pre):
        if getattr(h, "__name__", "") == "_al_abrir" and getattr(h, "__module__", "") == __name__:
            bpy.app.handlers.load_pre.remove(h)
    try:
        bpy.types.VIEW3D_HT_header.remove(boton)
    except ValueError:
        pass
    for c in reversed(CLASES):
        bpy.utils.unregister_class(c)
