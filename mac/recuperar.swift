// rivet compañero · ventana "Recuperar trabajo"
// Junta en una sola lista todas las versiones de cada toma: lo que guardaste en rivet, sus copias automáticas,
// sus rescates y tus .blend (el guardado, el anterior y las copias). Eliges la buena y le das "Usar esta":
//   · una de rivet: rivet la abre como toma nueva la próxima vez que vuelvas a Studio (tu toma no se toca)
//   · una de Blender: el .blend de ahora se guarda antes como copia, se pone la elegida y Blender la recarga solo
// Nada se borra. La ventana solo vive mientras está abierta; al cerrarla el compañero vuelve a ser el iconito.
import AppKit
import SwiftUI

let BLENDERS = CARPETA.appendingPathComponent("blender")
var MODO_FOTO = false // pruebas: dibuja la ventana a un .png (sin barras de desplazamiento)

struct Version: Identifiable {
    enum Fuente { case rivet, blender }
    let id: String
    let fuente: Fuente
    let titulo: String
    let detalle: String
    let fecha: Date
    let archivo: URL
    let ruta: String? // rivet: "lugar/toma/Tipo/archivo.json" (lo que rivet pide con /traer)
    let blend: URL?   // Blender: el .blend de la toma (a donde se recupera)
    let esActual: Bool
}

struct TomaR: Identifiable {
    let id: String
    let lugar: String
    let lugarNombre: String
    let nombre: String
    var versiones: [Version]
    var ultima: Date { versiones.map(\.fecha).max() ?? .distantPast }
}

enum Buscar {
    static let fFecha: DateFormatter = {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH.mm.ss"; return f
    }()
    static func dirs(_ u: URL) -> [String] {
        ((try? fm.contentsOfDirectory(atPath: u.path)) ?? []).filter { n in
            var d: ObjCBool = false
            return !n.hasPrefix(".") && fm.fileExists(atPath: u.appendingPathComponent(n).path, isDirectory: &d) && d.boolValue
        }
    }
    static func archivos(_ u: URL, _ ext: String) -> [String] {
        ((try? fm.contentsOfDirectory(atPath: u.path)) ?? []).filter { $0.hasSuffix(ext) && !$0.hasPrefix(".") }
    }
    static func mod(_ u: URL) -> Date { ((try? fm.attributesOfItem(atPath: u.path))?[.modificationDate] as? Date) ?? .distantPast }
    static func nombreLugar(_ lugar: String) -> String {
        if let s = try? String(contentsOf: RESPALDOS.appendingPathComponent(lugar).appendingPathComponent(".nombre"), encoding: .utf8),
           !s.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            return s.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return lugar.hasPrefix("n_") ? String(lugar.dropFirst(2)) : "Lugar \(lugar)"
    }
    // una copia de Blender de esta toma: "<toma> [antes de recuperar |sin guardar ]2026-12-14 20.31.05.blend"
    static let reCopia = try! NSRegularExpression(pattern: "^(antes de recuperar |sin guardar )?\\d{4}-\\d{2}-\\d{2} \\d{2}\\.\\d{2}\\.\\d{2}\\.blend$")
    static func esCopia(_ archivo: String, de toma: String) -> String? {
        guard archivo.hasPrefix(toma + " ") else { return nil }
        let resto = String(archivo.dropFirst(toma.count + 1))
        guard let r = reCopia.firstMatch(in: resto, range: NSRange(resto.startIndex..., in: resto)) else { return nil }
        if let g = Range(r.range(at: 1), in: resto) { return String(resto[g]).trimmingCharacters(in: .whitespaces) }
        return ""
    }

    static func todo() -> [TomaR] {
        var m: [String: TomaR] = [:]
        func agregar(_ lugar: String, _ toma: String, _ v: Version) {
            let k = lugar + "/" + toma
            if m[k] == nil { m[k] = TomaR(id: k, lugar: lugar, lugarNombre: nombreLugar(lugar), nombre: toma, versiones: []) }
            m[k]!.versiones.append(v)
        }
        let textos: [String: (String, String)] = [
            "guardado": ("Guardaste en rivet", "Como estaba cuando le diste Guardar"),
            "automatica": ("Copia automática de rivet", "rivet la hace solo cada pocos minutos"),
            "critica": ("Rescate de rivet", "Studio se cerró, se trabó o cerraste sin guardar"),
        ]
        for lugar in dirs(RESPALDOS) {
            let bl = RESPALDOS.appendingPathComponent(lugar)
            for toma in dirs(bl) {
                let bt = bl.appendingPathComponent(toma)
                acomodar(bt)
                for t in TIPOS {
                    let c = bt.appendingPathComponent(t.carpeta)
                    for x in archivos(c, ".json") {
                        let u = c.appendingPathComponent(x)
                        let tx = textos[t.clave] ?? ("Respaldo de rivet", "")
                        agregar(lugar, toma, Version(id: "r:" + u.path, fuente: .rivet, titulo: tx.0, detalle: tx.1,
                                                     fecha: fFecha.date(from: String(x.prefix(19))) ?? mod(u), archivo: u,
                                                     ruta: "\(lugar)/\(toma)/\(t.carpeta)/\(x)", blend: nil, esActual: false))
                    }
                }
            }
        }
        let copias = BLENDERS.appendingPathComponent("copias")
        let listaCopias = archivos(copias, ".blend")
        for lugar in dirs(BLENDERS) where lugar != "copias" {
            let bl = BLENDERS.appendingPathComponent(lugar)
            for x in archivos(bl, ".blend") {
                let toma = String(x.dropLast(6))
                let b = bl.appendingPathComponent(x)
                agregar(lugar, toma, Version(id: "b:" + b.path, fuente: .blender, titulo: "Guardado en Blender",
                                             detalle: "Tu .blend tal como está guardado", fecha: mod(b), archivo: b,
                                             ruta: nil, blend: b, esActual: true))
                let b1 = bl.appendingPathComponent(x + "1")
                if fm.fileExists(atPath: b1.path) {
                    agregar(lugar, toma, Version(id: "b:" + b1.path, fuente: .blender, titulo: "Guardado anterior de Blender",
                                                 detalle: "Blender guarda el de antes cada vez que guardas", fecha: mod(b1), archivo: b1,
                                                 ruta: nil, blend: b, esActual: false))
                }
                for c in listaCopias {
                    guard let tipo = esCopia(c, de: toma) else { continue }
                    let u = copias.appendingPathComponent(c)
                    let (ti, de): (String, String) = tipo == "antes de recuperar"
                        ? ("Copia de antes de recuperar", "Lo que había antes de que eligieras otra versión")
                        : (tipo == "sin guardar" ? ("Copia sin guardar de Blender", "Lo que Blender tenía sin guardar al recuperar")
                                                 : ("Copia de Blender", "Blender la guardó al cambiar de archivo"))
                    agregar(lugar, toma, Version(id: "b:" + u.path, fuente: .blender, titulo: ti, detalle: de, fecha: mod(u),
                                                 archivo: u, ruta: nil, blend: b, esActual: false))
                }
            }
        }
        return m.values.map { t -> TomaR in
            var t = t
            t.versiones.sort { $0.fecha > $1.fecha }
            return t
        }.sorted { $0.ultima > $1.ultima }
    }
}

enum Usar {
    static let PEDIDO_RIVET = CARPETA.appendingPathComponent(".pedido.json")
    static let PEDIDO_BLENDER = BLENDERS.appendingPathComponent(".recuperar.json")

    // rivet la pide (con /pedido) en cuanto vuelves a Studio y la abre como toma nueva
    static func enRivet(_ v: Version, lugar: String) throws {
        guard let ruta = v.ruta, rutaSegura(ruta) != nil else { throw NSError(domain: "rivet", code: 1) }
        let d: [String: Any] = ["ruta": ruta, "lugar": lugar, "cuando": Date().timeIntervalSince1970]
        try JSONSerialization.data(withJSONObject: d).write(to: PEDIDO_RIVET, options: .atomic)
    }

    // el .blend de ahora se copia antes; se pone la versión elegida y el addon de Blender la recarga (si está abierta)
    static func enBlender(_ v: Version, toma: String) throws -> URL? {
        guard let dest = v.blend else { throw NSError(domain: "rivet", code: 2) }
        var copia: URL?
        if !v.esActual {
            let copias = BLENDERS.appendingPathComponent("copias")
            try fm.createDirectory(at: copias, withIntermediateDirectories: true)
            if fm.fileExists(atPath: dest.path) {
                let c = copias.appendingPathComponent("\(toma) antes de recuperar \(Buscar.fFecha.string(from: Date())).blend")
                try fm.copyItem(at: dest, to: c)
                copia = c
            }
            let tmp = dest.deletingLastPathComponent().appendingPathComponent(".recuperando.blend")
            try? fm.removeItem(at: tmp)
            try fm.copyItem(at: v.archivo, to: tmp)
            if fm.fileExists(atPath: dest.path) { _ = try fm.replaceItemAt(dest, withItemAt: tmp) } else { try fm.moveItem(at: tmp, to: dest) }
        }
        let d: [String: Any] = ["blend": dest.path, "cuando": Date().timeIntervalSince1970]
        try JSONSerialization.data(withJSONObject: d).write(to: PEDIDO_BLENDER, options: .atomic)
        return copia
    }
}

// ---------------------------------------------------------------- lo que se ve
extension Color {
    static let ambar = Color(red: 0.91, green: 0.64, blue: 0.24)
    static let tintaAmbar = Color(red: 0.24, green: 0.15, blue: 0.03)
    static let naranjaBlender = Color(red: 0.92, green: 0.47, blue: 0.10)
    static let moradoRivet = Color(red: 0.45, green: 0.38, blue: 0.85)
    static let fondo = Color(nsColor: .windowBackgroundColor)
    static let tarjeta = Color(nsColor: .controlBackgroundColor)
    static let raya = Color(nsColor: .separatorColor)
}

struct EstiloBoton: ButtonStyle {
    var principal = false
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .padding(.horizontal, 12).padding(.vertical, 6)
            .foregroundColor(principal ? .tintaAmbar : .primary)
            .background(RoundedRectangle(cornerRadius: 7).fill(principal ? Color.ambar : Color.primary.opacity(0.07)))
            .overlay(RoundedRectangle(cornerRadius: 7).stroke(principal ? Color.clear : Color.primary.opacity(0.12), lineWidth: 0.5))
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(Rectangle())
    }
}

struct Desplazable<C: View>: View {
    @ViewBuilder var contenido: () -> C
    var body: some View {
        if MODO_FOTO { Color.clear.overlay(alignment: .top) { contenido() }.clipped() } else { ScrollView { contenido() } }
    }
}

enum Texto {
    static let es = Locale(identifier: "es_MX")
    static let fHora: DateFormatter = { let f = DateFormatter(); f.locale = es; f.dateFormat = "h:mm a"; return f }()
    static let fDia: DateFormatter = { let f = DateFormatter(); f.locale = es; f.dateFormat = "EEEE d 'de' MMMM"; return f }()
    static let rel: RelativeDateTimeFormatter = { let f = RelativeDateTimeFormatter(); f.locale = es; f.unitsStyle = .full; return f }()
    static func hora(_ d: Date) -> String { fHora.string(from: d) }
    static func hace(_ d: Date) -> String {
        Date().timeIntervalSince(d) < 60 ? "hace un momento" : rel.localizedString(for: d, relativeTo: Date())
    }
    static func dia(_ d: Date) -> String {
        let c = Calendar.current
        if c.isDateInToday(d) { return "Hoy" }
        if c.isDateInYesterday(d) { return "Ayer" }
        let s = fDia.string(from: d)
        return s.prefix(1).uppercased() + s.dropFirst()
    }
}

final class Modelo: ObservableObject {
    @Published var tomas: [TomaR] = []
    @Published var elegida: String?
    @Published var confirmar: Version?
    @Published var listo: (titulo: String, texto: String, bien: Bool)?
    @Published var abiertos: Set<String> = [] // grupos de copias automáticas que abriste

    var toma: TomaR? { tomas.first { $0.id == elegida } }

    func cargar() {
        tomas = Buscar.todo()
        if elegida == nil || !tomas.contains(where: { $0.id == elegida }) { elegida = tomas.first?.id }
    }

    func usar(_ v: Version) {
        guard let t = toma else { return }
        confirmar = nil
        do {
            if v.fuente == .rivet {
                try Usar.enRivet(v, lugar: t.lugar)
                listo = ("Listo: regresa a Roblox Studio",
                         "rivet abre la versión de las \(Texto.hora(v.fecha)) como una toma nueva en cuanto vuelvas a Studio. Tu toma de ahora no se tocó. Si es la buena, guárdala en rivet.", true)
            } else {
                let copia = try Usar.enBlender(v, toma: t.nombre)
                listo = (v.esActual ? "Listo: Blender recarga lo guardado" : "Listo: Blender vuelve a la de las \(Texto.hora(v.fecha))",
                         (copia != nil ? "Lo que había antes quedó como «Copia de antes de recuperar» (sale en esta lista). " : "")
                         + "Si tienes la toma abierta en Blender, se recarga sola en unos segundos. Si rivet está en vivo la trae solo; si no, en rivet dale Traer de Blender.", true)
            }
        } catch {
            listo = ("No se pudo", "No pude preparar esa versión: \(error.localizedDescription)", false)
        }
        cargar()
    }
}

struct VistaRecuperar: View {
    @ObservedObject var m: Modelo

    var body: some View {
        HStack(spacing: 0) {
            lista.frame(width: 250)
            Rectangle().fill(Color.raya).frame(width: 0.5)
            detalle.frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(Color.fondo)
        .overlay(confirmacion)
    }

    // ------------------------------------------------ izquierda: las tomas
    var lista: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 3) {
                Text("Recuperar trabajo").font(.system(size: 17, weight: .bold))
                Text("Todas las versiones de tus tomas, de rivet y de Blender").font(.system(size: 11)).foregroundColor(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 16).padding(.top, 18).padding(.bottom, 12)
            Desplazable {
                VStack(spacing: 2) {
                    ForEach(m.tomas) { t in filaToma(t) }
                }
                .padding(.horizontal, 8).padding(.bottom, 12)
            }
        }
        .background(Color.primary.opacity(0.03))
    }

    func filaToma(_ t: TomaR) -> some View {
        let sel = t.id == m.elegida
        return HStack(spacing: 10) {
            Image(systemName: "film.stack").font(.system(size: 14)).foregroundColor(sel ? .tintaAmbar : .secondary).frame(width: 18)
            VStack(alignment: .leading, spacing: 2) {
                Text(t.nombre).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                Text("\(t.lugarNombre) · \(Texto.hace(t.ultima))").font(.system(size: 11)).foregroundColor(sel ? .tintaAmbar.opacity(0.8) : .secondary).lineLimit(1)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: 8).fill(sel ? Color.ambar.opacity(0.35) : Color.clear))
        .contentShape(Rectangle())
        .onTapGesture { m.elegida = t.id; m.listo = nil }
    }

    // ------------------------------------------------ derecha: sus versiones
    @ViewBuilder var detalle: some View {
        if let t = m.toma {
            VStack(alignment: .leading, spacing: 0) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(t.nombre).font(.system(size: 20, weight: .bold)).lineLimit(1)
                    Text("\(t.lugarNombre) · \(t.versiones.count) versiones guardadas").font(.system(size: 12)).foregroundColor(.secondary)
                }
                .padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
                if let l = m.listo { aviso(l) } else { ayuda }
                Desplazable {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(dias(t.versiones), id: \.0) { d in
                            Text(d.0).font(.system(size: 11, weight: .semibold)).foregroundColor(.secondary)
                                .padding(.top, 10).padding(.leading, 4)
                            ForEach(grupos(d.1), id: \.id) { g in
                                if g.versiones.count < 3 || m.abiertos.contains(g.id) {
                                    ForEach(g.versiones) { v in filaVersion(v) }
                                } else {
                                    filaVersion(g.versiones[0])
                                    filaMas(g)
                                }
                            }
                        }
                    }
                    .padding(.horizontal, 22).padding(.bottom, 18)
                }
            }
        } else {
            VStack(spacing: 10) {
                Image(systemName: "tray").font(.system(size: 34)).foregroundColor(.secondary)
                Text("Todavía no hay nada que recuperar").font(.system(size: 15, weight: .semibold))
                Text("Cuando guardes en rivet o en Blender, tus versiones aparecen aquí.").font(.system(size: 12)).foregroundColor(.secondary)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    func dias(_ vs: [Version]) -> [(String, [Version])] {
        var out: [(String, [Version])] = []
        for v in vs {
            let d = Texto.dia(v.fecha)
            if out.last?.0 == d { out[out.count - 1].1.append(v) } else { out.append((d, [v])) }
        }
        return out
    }

    // las copias automáticas seguidas se juntan (son muchas y casi iguales): se ve la más nueva y "N más"
    struct Grupo { let id: String; let versiones: [Version] }
    func grupos(_ vs: [Version]) -> [Grupo] {
        var out: [Grupo] = []
        var run: [Version] = []
        func cerrar() { if !run.isEmpty { out.append(Grupo(id: run[0].id, versiones: run)); run = [] } }
        for v in vs {
            if v.titulo.hasPrefix("Copia automática") { run.append(v) } else { cerrar(); out.append(Grupo(id: v.id, versiones: [v])) }
        }
        cerrar()
        return out
    }
    func filaMas(_ g: Grupo) -> some View {
        let n = g.versiones.count - 1
        return HStack(spacing: 6) {
            Image(systemName: "chevron.down").font(.system(size: 10, weight: .semibold))
            Text("\(n) copias automáticas más, de las \(Texto.hora(g.versiones.last!.fecha)) a las \(Texto.hora(g.versiones[1].fecha))")
                .font(.system(size: 11, weight: .medium))
            Spacer()
        }
        .foregroundColor(.secondary)
        .padding(.horizontal, 14).padding(.vertical, 6)
        .contentShape(Rectangle())
        .onTapGesture { m.abiertos.insert(g.id) }
    }

    var ayuda: some View {
        HStack(alignment: .top, spacing: 14) {
            paso("1", "Busca la hora en que tu animación estaba bien")
            paso("2", "Dale Usar esta. Nada se borra: lo de ahora se guarda antes")
            paso("3", "Regresa a rivet o a Blender: ahí aparece sola")
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.ambar.opacity(0.12)))
        .padding(.horizontal, 22).padding(.bottom, 4)
    }

    func paso(_ n: String, _ s: String) -> some View {
        HStack(alignment: .top, spacing: 7) {
            Text(n).font(.system(size: 11, weight: .bold)).foregroundColor(.tintaAmbar)
                .frame(width: 18, height: 18).background(Circle().fill(Color.ambar))
            Text(s).font(.system(size: 11)).fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    func aviso(_ l: (titulo: String, texto: String, bien: Bool)) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: l.bien ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                .font(.system(size: 18)).foregroundColor(l.bien ? .green : .orange)
            VStack(alignment: .leading, spacing: 3) {
                Text(l.titulo).font(.system(size: 13, weight: .semibold))
                Text(l.texto).font(.system(size: 11)).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            Button("Entendido") { m.listo = nil }.buttonStyle(EstiloBoton())
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill((l.bien ? Color.green : Color.orange).opacity(0.12)))
        .padding(.horizontal, 22).padding(.bottom, 4)
    }

    func icono(_ v: Version) -> some View {
        let c: Color = v.fuente == .rivet ? .moradoRivet : .naranjaBlender
        return ZStack {
            Circle().fill(c.opacity(0.16))
            Image(systemName: v.fuente == .rivet ? "figure.walk" : "cube.transparent").font(.system(size: 13, weight: .semibold)).foregroundColor(c)
        }
        .frame(width: 32, height: 32)
    }

    func filaVersion(_ v: Version) -> some View {
        HStack(spacing: 12) {
            icono(v)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text(v.titulo).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                    Text(v.fuente == .rivet ? "rivet" : "Blender").font(.system(size: 10, weight: .semibold))
                        .foregroundColor(v.fuente == .rivet ? .moradoRivet : .naranjaBlender)
                        .padding(.horizontal, 6).padding(.vertical, 1)
                        .background(Capsule().fill((v.fuente == .rivet ? Color.moradoRivet : Color.naranjaBlender).opacity(0.12)))
                }
                Text(v.detalle).font(.system(size: 11)).foregroundColor(.secondary).lineLimit(1)
            }
            Spacer(minLength: 8)
            VStack(alignment: .trailing, spacing: 2) {
                Text(Texto.hora(v.fecha)).font(.system(size: 13, weight: .medium)).monospacedDigit()
                Text(Texto.hace(v.fecha)).font(.system(size: 10)).foregroundColor(.secondary)
            }
            Button(v.esActual ? "Recargar" : "Usar esta") { m.listo = nil; m.confirmar = v }.buttonStyle(EstiloBoton())
        }
        .padding(.horizontal, 12).padding(.vertical, 9)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.tarjeta))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.raya, lineWidth: 0.5))
    }

    // ------------------------------------------------ "¿seguro?"
    @ViewBuilder var confirmacion: some View {
        if let v = m.confirmar {
            ZStack {
                Color.black.opacity(0.28).onTapGesture { m.confirmar = nil }
                VStack(alignment: .leading, spacing: 12) {
                    HStack(spacing: 10) {
                        icono(v)
                        Text(tituloConfirmar(v)).font(.system(size: 15, weight: .bold))
                    }
                    Text(textoConfirmar(v)).font(.system(size: 12)).fixedSize(horizontal: false, vertical: true)
                    HStack {
                        Spacer()
                        Button("Cancelar") { m.confirmar = nil }.buttonStyle(EstiloBoton())
                        Button(v.fuente == .rivet ? "Abrir en rivet" : (v.esActual ? "Recargar" : "Volver a esta")) { m.usar(v) }
                            .buttonStyle(EstiloBoton(principal: true))
                    }
                    .padding(.top, 4)
                }
                .padding(20)
                .frame(width: 430)
                .background(RoundedRectangle(cornerRadius: 14).fill(Color.fondo))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(Color.raya, lineWidth: 0.5))
                .shadow(color: .black.opacity(0.25), radius: 18, y: 6)
            }
        }
    }

    func tituloConfirmar(_ v: Version) -> String {
        if v.fuente == .rivet { return "¿Abrir en rivet la de las \(Texto.hora(v.fecha))?" }
        return v.esActual ? "¿Recargar lo guardado en Blender?" : "¿Volver en Blender a la de las \(Texto.hora(v.fecha))?"
    }
    func textoConfirmar(_ v: Version) -> String {
        if v.fuente == .rivet {
            return "rivet la abre como una toma nueva («\(m.toma?.nombre ?? "toma") (\(v.titulo.contains("Rescate") ? "emergencia" : (v.titulo.contains("automática") ? "automática" : "guardado")) …)»). Tu toma de ahora no se toca ni se borra.\n\nDespués de darle aquí, regresa a Roblox Studio: rivet la abre solo."
        }
        if v.esActual {
            return "Blender vuelve a lo que guardaste a las \(Texto.hora(v.fecha)). Si tenía cambios sin guardar, primero los guarda como copia, por si acaso."
        }
        return "Tu .blend de ahora se guarda primero como copia (sale en esta lista como «Copia de antes de recuperar»), así que siempre puedes regresar.\n\nSi Blender tiene la toma abierta, se recarga solo en unos segundos. Si rivet está en vivo, lo trae solo; si no, en rivet dale Traer de Blender."
    }
}

// ---------------------------------------------------------------- la ventana (solo existe mientras está abierta)
final class VentanaRecuperar: NSObject, NSWindowDelegate {
    static var actual: VentanaRecuperar?
    let ventana: NSWindow
    let modelo = Modelo()

    static func mostrar() {
        let v = actual ?? VentanaRecuperar()
        actual = v
        v.modelo.cargar()
        NSApp.activate(ignoringOtherApps: true)
        v.ventana.makeKeyAndOrderFront(nil)
    }

    override init() {
        modelo.cargar()
        ventana = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 860, height: 580),
                           styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        super.init()
        ventana.title = "rivet · Recuperar trabajo"
        ventana.isReleasedWhenClosed = false
        ventana.minSize = NSSize(width: 720, height: 440)
        ventana.contentViewController = NSHostingController(rootView: VistaRecuperar(m: modelo))
        ventana.setContentSize(NSSize(width: 860, height: 580))
        ventana.center()
        ventana.delegate = self
    }

    func windowDidBecomeKey(_ n: Notification) { modelo.cargar() }
    func windowWillClose(_ n: Notification) {
        // al cerrar se suelta todo: el compañero vuelve a ser solo el iconito
        DispatchQueue.main.async { VentanaRecuperar.actual = nil }
    }
}

// pruebas: RIVET_FOTO=<png> dibuja la ventana con los datos de RIVET_PRUEBA y sale
@MainActor func fotoDeVentana(_ ruta: String, confirmar: String?) {
    MODO_FOTO = true
    let m = Modelo()
    m.cargar()
    if let c = confirmar, c == "rivet" || c == "blender", let t = m.toma {
        m.confirmar = t.versiones.first { c == "rivet" ? $0.fuente == .rivet : ($0.fuente == .blender && !$0.esActual) }
    }
    if let c = confirmar, c.hasPrefix("usar:") {
        // prueba: usa de verdad la versión cuyo archivo termina así (en la carpeta de pruebas) y dice qué pasó
        let fin = String(c.dropFirst(5))
        for t in m.tomas { if let v = t.versiones.first(where: { $0.archivo.path.hasSuffix(fin) }) { m.elegida = t.id; m.usar(v); break } }
        print("listo: \(m.listo?.titulo ?? "nada") | \(m.listo?.texto ?? "")")
    }
    if confirmar == "listo" { m.listo = ("Listo: Blender vuelve a la de las 8:13 p.m.", "Lo que había antes quedó como «Copia de antes de recuperar» (sale en esta lista). Si tienes la toma abierta en Blender, se recarga sola en unos segundos.", true) }
    let r = ImageRenderer(content: VistaRecuperar(m: m).frame(width: 860, height: 580))
    r.scale = 2
    guard let img = r.nsImage, let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let png = rep.representation(using: .png, properties: [:]) else { print("sin foto"); exit(1) }
    try? png.write(to: URL(fileURLWithPath: ruta))
    print("foto \(ruta) tomas=\(m.tomas.count) versiones=\(m.toma?.versiones.count ?? 0)")
    exit(0)
}
