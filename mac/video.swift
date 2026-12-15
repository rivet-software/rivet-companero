// rivet compañero (Mac): video a animación
// Eliges un video tuyo (o de quien sea) y el compañero detecta el cuerpo en cada cuadro con Apple Vision,
// en tu propia compu, sin internet. Lo convierte en un archivo BVH (el formato de mocap de siempre) que rivet
// importa en tu personaje, y que también abre Blender.
//
// Solo en Mac con macOS 14 o más nuevo: Apple trae el detector de cuerpo en 3D dentro del sistema.
// Seguridad: rivet NO puede decirle al compañero qué archivo abrir. Tú eliges el video en la ventana de macOS.
import AppKit
import AVFoundation
import Foundation
import UniformTypeIdentifiers
import Vision
import simd

typealias V3 = SIMD3<Float>

let VIDEO_MAX_SEGUNDOS = 60.0
let VIDEO_FPS = 30.0
let VIDEOS = CARPETA.appendingPathComponent("videos")

// ---------------------------------------------------------------- estado del trabajo (uno a la vez)
final class Video {
    static let candado = NSLock()
    static var estado = "nada" // nada | eligiendo | procesando | listo | cancelado | error
    static var avance = 0.0
    static var mensaje = ""
    static var nombre = ""
    static var bvh: String?
    static var cuadros = 0
    static var conPersona = 0
    static var segundos = 0.0
    static var archivo = ""

    static var disponible: Bool {
        if #available(macOS 14.0, *) { return true }
        return false
    }
    static func poner(_ cambios: () -> Void) {
        candado.lock(); cambios(); candado.unlock()
    }
    static func foto() -> [String: Any] {
        candado.lock(); defer { candado.unlock() }
        var d: [String: Any] = ["ok": true, "estado": estado, "avance": avance, "mensaje": mensaje, "nombre": nombre,
                                "cuadros": cuadros, "conPersona": conPersona, "segundos": segundos, "archivo": archivo]
        if estado == "listo", let b = bvh { d["bvh"] = b }
        return d
    }
    static var ocupado: Bool {
        candado.lock(); defer { candado.unlock() }
        return estado == "eligiendo" || estado == "procesando"
    }

    // rivet pidió empezar: tú eliges el video en una ventana de macOS
    static func empezar(rutaPrueba: String?) {
        poner { estado = "eligiendo"; avance = 0; mensaje = ""; bvh = nil; nombre = ""; cuadros = 0; conPersona = 0; segundos = 0; archivo = "" }
        if let r = rutaPrueba {
            DispatchQueue.global(qos: .userInitiated).async { procesar(URL(fileURLWithPath: r)) }
            return
        }
        DispatchQueue.main.async {
            NSApp.activate(ignoringOtherApps: true)
            let p = NSOpenPanel()
            p.title = T("rivet · elige un video")
            p.message = T("Elige un video donde se vea una persona de cuerpo completo (máximo {} segundos). Se procesa en tu compu, sin internet.", Int(VIDEO_MAX_SEGUNDOS))
            p.prompt = T("Convertir en animación")
            p.allowedContentTypes = [.movie]
            p.allowsMultipleSelection = false
            p.canChooseDirectories = false
            // que salga encima de Studio (si no, se queda escondida detrás)
            p.level = .floating
            if #available(macOS 14.0, *) { NSApp.activate() }
            p.orderFrontRegardless()
            if p.runModal() == .OK, let url = p.url {
                DispatchQueue.global(qos: .userInitiated).async { procesar(url) }
            } else {
                poner { estado = "cancelado" }
            }
        }
    }

    static func procesar(_ url: URL) {
        poner { estado = "procesando"; nombre = url.deletingPathExtension().lastPathComponent }
        guard #available(macOS 14.0, *) else {
            poner { estado = "error"; mensaje = T("Necesitas macOS 14 o más nuevo") }
            return
        }
        do {
            let r = try analizar(url) { a in poner { avance = a } }
            guard let hecho = bvhDesdePuntos(r.puntos, fps: r.fps) else {
                poner { estado = "error"; mensaje = T("No vi a ninguna persona en el video. Prueba con uno donde se vea el cuerpo completo.") }
                return
            }
            try? fm.createDirectory(at: VIDEOS, withIntermediateDirectories: true)
            let destino = VIDEOS.appendingPathComponent(limpio(url.deletingPathExtension().lastPathComponent, 80) + ".bvh")
            try? Data(hecho.texto.utf8).write(to: destino, options: .atomic)
            poner {
                estado = "listo"; avance = 1; bvh = hecho.texto
                cuadros = r.puntos.count; conPersona = hecho.conPersona; segundos = Double(r.puntos.count) / r.fps
                archivo = destino.path
            }
        } catch let e as ErrorVideo {
            poner { estado = "error"; mensaje = e.texto }
        } catch {
            poner { estado = "error"; mensaje = T("No pude leer el video:") + " \(error.localizedDescription)" }
        }
    }
}

struct ErrorVideo: Error { let texto: String }

// ---------------------------------------------------------------- Apple Vision: el cuerpo en 3D, cuadro por cuadro
@available(macOS 14.0, *)
let JUNTAS: [(String, VNHumanBodyPose3DObservation.JointName)] = [
    ("root", .root), ("spine", .spine), ("centerShoulder", .centerShoulder), ("centerHead", .centerHead), ("topHead", .topHead),
    ("leftShoulder", .leftShoulder), ("leftElbow", .leftElbow), ("leftWrist", .leftWrist),
    ("rightShoulder", .rightShoulder), ("rightElbow", .rightElbow), ("rightWrist", .rightWrist),
    ("leftHip", .leftHip), ("leftKnee", .leftKnee), ("leftAnkle", .leftAnkle),
    ("rightHip", .rightHip), ("rightKnee", .rightKnee), ("rightAnkle", .rightAnkle),
]

// cómo viene girado el video (los de celular en vertical vienen "acostados" con una marca de giro)
func orientacion(_ t: CGAffineTransform) -> CGImagePropertyOrientation {
    if t.a == 0 && t.b == 1 && t.c == -1 && t.d == 0 { return .right }
    if t.a == 0 && t.b == -1 && t.c == 1 && t.d == 0 { return .left }
    if t.a == -1 && t.d == -1 { return .down }
    return .up
}

@available(macOS 14.0, *)
func analizar(_ url: URL, avance: (Double) -> Void) throws -> (puntos: [[String: V3]?], fps: Double) {
    let asset = AVURLAsset(url: url)
    guard let pista = asset.tracks(withMediaType: .video).first else { throw ErrorVideo(texto: T("Ese archivo no trae video")) }
    let dur = CMTimeGetSeconds(asset.duration)
    if dur.isFinite && dur > VIDEO_MAX_SEGUNDOS + 0.5 {
        throw ErrorVideo(texto: T("El video dura {} segundos. Por ahora el máximo es {}: recórtalo y vuelve a intentar.", Int(dur), Int(VIDEO_MAX_SEGUNDOS)))
    }
    let nativo = Double(pista.nominalFrameRate)
    let fps = min(VIDEO_FPS, nativo > 1 ? nativo : VIDEO_FPS)
    let ori = orientacion(pista.preferredTransform)
    let lector = try AVAssetReader(asset: asset)
    let salida = AVAssetReaderTrackOutput(track: pista, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
    salida.alwaysCopiesSampleData = false
    lector.add(salida)
    guard lector.startReading() else { throw ErrorVideo(texto: T("No pude abrir el video")) }
    var puntos: [[String: V3]?] = []
    var siguiente = 0.0
    let pedido = VNDetectHumanBodyPose3DRequest()
    let secuencia = VNSequenceRequestHandler()
    while let muestra = salida.copyNextSampleBuffer() {
        let t = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(muestra))
        if t + 0.001 < siguiente { continue }
        siguiente += 1.0 / fps
        while siguiente <= t { siguiente += 1.0 / fps } // video con huecos: no repetir
        guard let img = CMSampleBufferGetImageBuffer(muestra) else { puntos.append(nil); continue }
        var cuadro: [String: V3]? = nil
        autoreleasepool {
            if (try? secuencia.perform([pedido], on: img, orientation: ori)) != nil, let o = pedido.results?.first {
                var c: [String: V3] = [:]
                for (n, j) in JUNTAS {
                    if let p = try? o.recognizedPoint(j) {
                        let m = p.position.columns.3
                        c[n] = V3(m.x, m.y, m.z)
                    }
                }
                if c.count == JUNTAS.count { cuadro = c }
            }
        }
        puntos.append(cuadro)
        if dur.isFinite && dur > 0 { avance(min(0.99, t / dur)) }
    }
    if lector.status == .failed { throw ErrorVideo(texto: T("Se cortó la lectura del video:") + " \(lector.error?.localizedDescription ?? "")") }
    return (puntos, fps)
}

// ---------------------------------------------------------------- de puntos a BVH
// Esqueleto que rivet ya sabe emparejar (nombres tipo Mixamo): Hips, Spine, Spine1 (pecho), Head,
// LeftArm/LeftForeArm/LeftHand, LeftUpLeg/LeftLeg/LeftFoot y los derechos. En reposo: de pie, brazos abajo,
// viendo hacia +Z, con su izquierda en +X (lo normal en BVH).
private func n(_ v: V3) -> V3 { let l = simd_length(v); return l > 1e-6 ? v / l : V3(0, 1, 0) }
private func marco(derecha: V3, arriba: V3) -> simd_quatf {
    let u = n(arriba)
    let r = n(derecha - u * simd_dot(derecha, u))
    let f = simd_cross(u, r)
    let M = simd_float3x3(columns: (r, u, f))
    let M0 = simd_float3x3(columns: (V3(-1, 0, 0), V3(0, 1, 0), V3(0, 0, 1)))
    return simd_quatf(M * M0.transpose)
}
private func giro(_ a: V3, _ b: V3) -> simd_quatf { simd_quatf(from: n(a), to: n(b)) }
// R = Rz · Rx · Ry  (canales "Zrotation Xrotation Yrotation"), en grados
private func euler(_ q: simd_quatf) -> (z: Float, x: Float, y: Float) {
    let m = simd_float3x3(q)
    let x = asin(max(-1, min(1, m[1][2])))
    let y = atan2(-m[0][2], m[2][2])
    let z = atan2(-m[1][0], m[1][1])
    let g: Float = 180 / .pi
    return (z * g, x * g, y * g)
}

func bvhDesdePuntos(_ crudos: [[String: V3]?], fps: Double) -> (texto: String, conPersona: Int)? {
    let conPersona = crudos.filter { $0 != nil }.count
    guard conPersona > 0 else { return nil }
    let N = crudos.count
    // 1. huecos (cuadros sin persona): se rellenan entre el de antes y el de después
    var P: [[String: V3]] = Array(repeating: [:], count: N)
    var ultimo = -1
    for i in 0..<N {
        if let c = crudos[i] {
            if ultimo < i - 1 {
                for k in (ultimo + 1)..<i {
                    if ultimo < 0 { P[k] = c } else {
                        let t = Float(k - ultimo) / Float(i - ultimo)
                        var m: [String: V3] = [:]
                        for (nom, v) in c { m[nom] = simd_mix(P[ultimo][nom]!, v, V3(repeating: t)) }
                        P[k] = m
                    }
                }
            }
            P[i] = c
            ultimo = i
        }
    }
    if ultimo < N - 1 { for k in (ultimo + 1)..<N { P[k] = P[ultimo] } }
    // todo respecto a la cadera
    for i in 0..<N { let r = P[i]["root"]!; for (k, v) in P[i] { P[i][k] = v - r } }
    // 2. "arriba" = hacia donde apunta la columna en promedio (por si el video viene de lado)
    var up = V3(0, 0, 0)
    for c in P { up += n(c["centerShoulder"]! - c["root"]!) }
    let qUp = giro(n(up), V3(0, 1, 0))
    for i in 0..<N { for (k, v) in P[i] { P[i][k] = qUp.act(v) } }
    // 3. que empiece viendo hacia +Z (hacia el frente de tu personaje)
    var fr = V3(0, 0, 0)
    for c in P.prefix(10) {
        let r = c["rightHip"]! - c["leftHip"]!
        fr += simd_cross(V3(0, 1, 0), n(V3(r.x, 0, r.z)))
    }
    let yaw = atan2(fr.x, fr.z)
    let qYaw = simd_quatf(angle: -yaw, axis: V3(0, 1, 0))
    for i in 0..<N { for (k, v) in P[i] { P[i][k] = qYaw.act(v) } }
    // 4. las rodillas se doblan hacia adelante: si salen al revés, el video vino en espejo
    var dobla: Float = 0
    for c in P {
        let f = simd_cross(V3(0, 1, 0), n(c["rightHip"]! - c["leftHip"]!))
        for l in ["left", "right"] {
            let h = c[l + "Hip"]!, k = c[l + "Knee"]!, a = c[l + "Ankle"]!
            dobla += simd_dot(k - (h + a) * 0.5, f)
        }
    }
    if dobla < -0.02 * Float(N) {
        for i in 0..<N { for (k, v) in P[i] { P[i][k] = V3(v.x, v.y, -v.z) } }
    }
    // 5. suavizar un poco (Vision tiembla de cuadro a cuadro)
    let pesos: [Float] = [1, 2, 3, 2, 1]
    var S = P
    for i in 0..<N {
        for k in P[i].keys {
            var s = V3(0, 0, 0), w: Float = 0
            for (j, p) in pesos.enumerated() {
                let x = i + j - 2
                if x >= 0 && x < N { s += P[x][k]! * p; w += p }
            }
            S[i][k] = s / w
        }
    }
    // 6. largo de cada hueso (promedio)
    func largo(_ a: String, _ b: String) -> Float { S.reduce(0) { $0 + simd_length($1[b]! - $1[a]!) } / Float(N) }
    let lSpine = largo("root", "spine"), lChest = largo("spine", "centerShoulder"), lNeck = largo("centerShoulder", "centerHead")
    let lTop = largo("centerHead", "topHead")
    let hombro = (largo("centerShoulder", "leftShoulder") + largo("centerShoulder", "rightShoulder")) / 2
    let cadera = (largo("root", "leftHip") + largo("root", "rightHip")) / 2
    let brazo = (largo("leftShoulder", "leftElbow") + largo("rightShoulder", "rightElbow")) / 2
    let antebrazo = (largo("leftElbow", "leftWrist") + largo("rightElbow", "rightWrist")) / 2
    let muslo = (largo("leftHip", "leftKnee") + largo("rightHip", "rightKnee")) / 2
    let pierna = (largo("leftKnee", "leftAnkle") + largo("rightKnee", "rightAnkle")) / 2
    func f(_ x: Float) -> String { String(format: "%.4f", x) }
    func o(_ x: Float, _ y: Float, _ z: Float) -> String { "OFFSET \(f(x)) \(f(y)) \(f(z))" }
    let R = "CHANNELS 3 Zrotation Xrotation Yrotation"
    var h = "HIERARCHY\nROOT Hips\n{\n\t\(o(0, 0, 0))\n\tCHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation\n"
    func piernaT(_ lado: String, _ s: Float) -> String {
        "\tJOINT \(lado)UpLeg\n\t{\n\t\t\(o(s * cadera, 0, 0))\n\t\t\(R)\n" +
        "\t\tJOINT \(lado)Leg\n\t\t{\n\t\t\t\(o(0, -muslo, 0))\n\t\t\t\(R)\n" +
        "\t\t\tJOINT \(lado)Foot\n\t\t\t{\n\t\t\t\t\(o(0, -pierna, 0))\n\t\t\t\t\(R)\n" +
        "\t\t\t\tEnd Site\n\t\t\t\t{\n\t\t\t\t\t\(o(0, -0.06, 0.14))\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n"
    }
    func brazoT(_ lado: String, _ s: Float) -> String {
        "\t\t\tJOINT \(lado)Arm\n\t\t\t{\n\t\t\t\t\(o(s * hombro, 0, 0))\n\t\t\t\t\(R)\n" +
        "\t\t\t\tJOINT \(lado)ForeArm\n\t\t\t\t{\n\t\t\t\t\t\(o(0, -brazo, 0))\n\t\t\t\t\t\(R)\n" +
        "\t\t\t\t\tJOINT \(lado)Hand\n\t\t\t\t\t{\n\t\t\t\t\t\t\(o(0, -antebrazo, 0))\n\t\t\t\t\t\t\(R)\n" +
        "\t\t\t\t\t\tEnd Site\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\(o(0, -0.08, 0))\n\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n"
    }
    h += piernaT("Left", 1) + piernaT("Right", -1)
    h += "\tJOINT Spine\n\t{\n\t\t\(o(0, lSpine, 0))\n\t\t\(R)\n"
    h += "\t\tJOINT Spine1\n\t\t{\n\t\t\t\(o(0, lChest, 0))\n\t\t\t\(R)\n"
    h += "\t\t\tJOINT Head\n\t\t\t{\n\t\t\t\t\(o(0, lNeck, 0))\n\t\t\t\t\(R)\n\t\t\t\tEnd Site\n\t\t\t\t{\n\t\t\t\t\t\(o(0, lTop, 0))\n\t\t\t\t}\n\t\t\t}\n"
    h += brazoT("Left", 1) + brazoT("Right", -1)
    h += "\t\t}\n\t}\n}\n"
    h += "MOTION\nFrames: \(N)\nFrame Time: \(String(format: "%.6f", 1.0 / fps))\n"
    // 7. cada cuadro: giro de mundo de cada hueso, luego local respecto a su papá
    let abajo = V3(0, -1, 0), arribaV = V3(0, 1, 0)
    let piso = muslo + pierna
    var filas: [String] = []
    filas.reserveCapacity(N)
    for c in S {
        let qH = marco(derecha: c["rightHip"]! - c["leftHip"]!, arriba: c["spine"]! - c["root"]!)
        let qS = giro(qH.act(arribaV), c["centerShoulder"]! - c["spine"]!) * qH
        let qC = marco(derecha: c["rightShoulder"]! - c["leftShoulder"]!, arriba: c["centerShoulder"]! - c["spine"]!)
        let qHead = giro(qC.act(arribaV), c["topHead"]! - c["centerHead"]!) * qC
        var valores: [Float] = []
        // los pies tocan el piso: la cadera baja cuando te agachas
        let y = -min(c["leftAnkle"]!.y, c["rightAnkle"]!.y) - piso
        valores += [0, y, 0]
        func meter(_ q: simd_quatf, _ papa: simd_quatf) { let e = euler(papa.inverse * q); valores += [e.z, e.x, e.y] }
        meter(qH, simd_quatf(ix: 0, iy: 0, iz: 0, r: 1))
        for l in ["left", "right"] {
            let qM = giro(qH.act(abajo), c[l + "Knee"]! - c[l + "Hip"]!) * qH
            let qP = giro(qM.act(abajo), c[l + "Ankle"]! - c[l + "Knee"]!) * qM
            meter(qM, qH); meter(qP, qM); meter(qP, qP)
        }
        meter(qS, qH); meter(qC, qS); meter(qHead, qC)
        for l in ["left", "right"] {
            let qB = giro(qC.act(abajo), c[l + "Elbow"]! - c[l + "Shoulder"]!) * qC
            let qA = giro(qB.act(abajo), c[l + "Wrist"]! - c[l + "Elbow"]!) * qB
            meter(qB, qC); meter(qA, qB); meter(qA, qA)
        }
        filas.append(valores.map { f($0) }.joined(separator: " "))
    }
    return (h + filas.joined(separator: "\n") + "\n", conPersona)
}
