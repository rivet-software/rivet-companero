// rivet compañero · ventana "Trabajos": Tomas, Rigs y Recetas (Rigs y Recetas viven en trabajos.swift)
// Apartado Tomas:
// Junta en una sola lista todas las versiones de cada toma: lo que guardaste en rivet, sus copias automáticas,
// sus rescates y tus .blend (el guardado, el anterior y las copias). Eliges la buena y le das "Usar esta":
//   · una de rivet: rivet la abre como toma nueva la próxima vez que vuelvas a Studio (tu toma no se toca)
//   · una de Blender: el .blend de ahora se guarda antes como copia, se pone la elegida y Blender la recarga solo
// Nada se borra solo. Un rescate que no te importa lo puedes "Ignorar" (deja de avisar, sigue guardado, se puede
// deshacer) o "Borrar" (se va a la Papelera de tu Mac, de ahí lo puedes sacar). La ventana solo vive mientras está abierta; al cerrarla el compañero vuelve a ser el iconito.
import AppKit
import SwiftUI

let BLENDERS = CARPETA.appendingPathComponent("blender")
var MODO_FOTO = false // pruebas: dibuja la ventana a un .png (sin barras de desplazamiento)

struct Version: Identifiable {
    enum Fuente { case rivet, blender }
    enum Grupo { case urgente, automatico, guardado }
    let id: String
    let fuente: Fuente
    let tipo: String // guardado · automatica · critica · blend · blend1 · copia · antes · singuardar
    let variante: String? // la toma vino de una copia aparte: "rescate 16.00" o "sin guardar"
    let titulo: String
    let detalle: String
    let fecha: Date
    let archivo: URL
    let ruta: String? // rivet: "lugar/toma/Tipo/archivo.json" (lo que rivet pide con /traer)
    let blend: URL?   // Blender: el .blend de la toma (a donde se recupera)
    let esActual: Bool
    var grupo: Grupo = .automatico
    var ignorado = false
    // lo que se puede descartar: un rescate o una copia "sin guardar" (nunca tu guardado ni el .blend de ahora)
    // de qué rescate es (para tratar juntas sus copias): el de un choque de rivet, el de una variante, o el "sin guardar" de Blender
    var claveRescate: String? {
        if fuente == .rivet && (tipo == "critica" || variante != nil) { return "r:" + (variante ?? "critica") }
        if tipo == "singuardar" { return "b:singuardar" }
        return nil
    }
    var descartable: Bool { !esActual && (tipo == "critica" || variante != nil || tipo == "singuardar") }
}

// los rescates que dijiste "Ignorar": ya no salen en Por recuperar (siguen en Copias automáticas)
enum Ignorados {
    static let ARCHIVO = CARPETA.appendingPathComponent(".ignorados.json")
    static func leer() -> Set<String> {
        guard let d = try? Data(contentsOf: ARCHIVO), let a = try? JSONSerialization.jsonObject(with: d) as? [String] else { return [] }
        return Set(a)
    }
    static func poner(_ ids: [String], _ si: Bool) {
        var s = leer()
        for i in ids { if si { s.insert(i) } else { s.remove(i) } }
        // los que ya no existen se olvidan
        s = s.filter { fm.fileExists(atPath: $0) }
        if let d = try? JSONSerialization.data(withJSONObject: Array(s).sorted()) { try? d.write(to: ARCHIVO, options: .atomic) }
    }
}

// una escena (toma) con todo lo suyo: sus rescates y su copia "sin guardar" van adentro, no como otra escena
struct TomaR: Identifiable {
    let id: String
    let lugar: String
    let lugarNombre: String
    let nombre: String
    var versiones: [Version]
    var enStudio = true // rivet nos dice qué tomas tiene el lugar; las que borraste van aparte, al final
    var ultima: Date { versiones.map(\.fecha).max() ?? .distantPast }
    var urgentes: [Version] { versiones.filter { $0.grupo == .urgente } }
    var automaticos: [Version] { versiones.filter { $0.grupo == .automatico } }
    var guardados: [Version] { versiones.filter { $0.grupo == .guardado } }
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
           !s.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, !s.contains("_AutoRecovery_") {
            return s.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return lugar.hasPrefix("n_") ? String(lugar.dropFirst(2)) : T("Lugar {}", lugar)
    }
    // "Toma (rescate 11.13) (rescate 11.35)" → ("Toma", "rescate 11.35") · "Toma (sin guardar)" → ("Toma", "sin guardar")
    static let reVariante = try! NSRegularExpression(pattern: " \\((rescate \\d{1,2}\\.\\d{2}|sin guardar)\\)$")
    static func base(_ toma: String) -> (String, String?) {
        var n = toma
        var ultima: String?
        while let r = reVariante.firstMatch(in: n, range: NSRange(n.startIndex..., in: n)),
              let todo = Range(r.range, in: n), let g = Range(r.range(at: 1), in: n) {
            if ultima == nil { ultima = String(n[g]) }
            n = String(n[..<todo.lowerBound])
        }
        // los nombres de carpeta se cortan a 80 letras: "Toma (rescate 11.13) (rescate 11.35) (resc" también es de "Toma"
        for marca in [" (rescate ", " (sin guardar)"] {
            if let r = n.range(of: marca) {
                if ultima == nil { ultima = marca == " (sin guardar)" ? "sin guardar" : "rescate" }
                n = String(n[..<r.lowerBound])
            }
        }
        if let r = reCorte.firstMatch(in: n, range: NSRange(n.startIndex..., in: n)), let todo = Range(r.range, in: n) {
            if ultima == nil { ultima = "rescate" }
            n = String(n[..<todo.lowerBound])
        }
        return (n, ultima)
    }
    static let reCorte = try! NSRegularExpression(pattern: " \\((r|re|res|resc|resca|rescat|rescate|s|si|sin|sin g[a-z]*)$")
    // una copia de Blender de esta toma: "<toma> [antes de recuperar |sin guardar ]2026-12-14 20.31.05.blend"
    static let reCopia = try! NSRegularExpression(pattern: "^(antes de recuperar |sin guardar )?\\d{4}-\\d{2}-\\d{2} \\d{2}\\.\\d{2}\\.\\d{2}\\.blend$")
    static func esCopia(_ archivo: String, de toma: String) -> String? {
        guard archivo.hasPrefix(toma + " ") else { return nil }
        let resto = String(archivo.dropFirst(toma.count + 1))
        guard let r = reCopia.firstMatch(in: resto, range: NSRange(resto.startIndex..., in: resto)) else { return nil }
        if let g = Range(r.range(at: 1), in: resto) { return String(resto[g]).trimmingCharacters(in: .whitespaces) }
        return ""
    }

    static func textos(_ tipo: String, _ variante: String?) -> (String, String) {
        if let v = variante {
            if v == "sin guardar" { return (T("Cambios sin guardar"), T("rivet los guardó aparte cuando se cerró sin que guardaras")) }
            if v == "rescate" { return (T("Rescate"), T("Lo que rivet rescató cuando Studio se cerró o se trabó")) }
            return (T("Rescate de las {}", v.dropFirst(8).replacingOccurrences(of: ".", with: ":")), T("Lo que rivet rescató cuando Studio se cerró o se trabó"))
        }
        switch tipo {
        case "guardado": return (T("Guardaste en rivet"), T("Como estaba cuando le diste Guardar"))
        case "automatica": return (T("Copia automática de rivet"), T("rivet la hace solo cada pocos minutos"))
        case "critica": return (T("Rescate de rivet"), T("Studio se cerró, se trabó o cerraste sin guardar"))
        case "blend": return (T("Guardado en Blender"), T("Tu .blend tal como está guardado"))
        case "blend1": return (T("Guardado anterior de Blender"), T("Blender guarda el de antes cada vez que guardas"))
        case "antes": return (T("Copia de antes de recuperar"), T("Lo que había antes de que eligieras otra versión"))
        case "singuardar": return (T("Cambios sin guardar de Blender"), T("Lo que Blender tenía sin guardar al recuperar"))
        default: return (T("Copia de Blender"), T("Blender la guardó al cambiar de archivo"))
        }
    }

    static func todo() -> [TomaR] {
        var m: [String: TomaR] = [:]
        func agregar(_ lugar: String, _ toma: String, fuente: Version.Fuente, tipo: String, fecha: Date, archivo: URL,
                     ruta: String? = nil, blend: URL? = nil, esActual: Bool = false) {
            let (b, variante) = base(toma)
            let k = lugar + "/" + b
            if m[k] == nil { m[k] = TomaR(id: k, lugar: lugar, lugarNombre: nombreLugar(lugar), nombre: b, versiones: []) }
            let tx = textos(tipo, variante)
            m[k]!.versiones.append(Version(id: archivo.path, fuente: fuente, tipo: tipo, variante: variante, titulo: tx.0, detalle: tx.1,
                                           fecha: fecha, archivo: archivo, ruta: ruta, blend: blend, esActual: esActual))
        }
        for lugar in dirs(RESPALDOS) {
            let bl = RESPALDOS.appendingPathComponent(lugar)
            for toma in dirs(bl) {
                let bt = bl.appendingPathComponent(toma)
                acomodar(bt)
                for t in TIPOS {
                    let c = bt.appendingPathComponent(t.carpeta)
                    for x in archivos(c, ".json") {
                        let u = c.appendingPathComponent(x)
                        agregar(lugar, toma, fuente: .rivet, tipo: t.clave, fecha: fFecha.date(from: String(x.prefix(19))) ?? mod(u),
                                archivo: u, ruta: "\(lugar)/\(toma)/\(t.carpeta)/\(x)")
                    }
                }
            }
        }
        let copias = BLENDERS.appendingPathComponent("copias")
        let listaCopias = archivos(copias, ".blend")
        for lugar in dirs(BLENDERS) where lugar != "copias" && lugar != "papelera" {
            let bl = BLENDERS.appendingPathComponent(lugar)
            for x in archivos(bl, ".blend") {
                let toma = String(x.dropLast(6))
                let b = bl.appendingPathComponent(x)
                agregar(lugar, toma, fuente: .blender, tipo: "blend", fecha: mod(b), archivo: b, blend: b, esActual: true)
                let b1 = bl.appendingPathComponent(x + "1")
                if fm.fileExists(atPath: b1.path) { agregar(lugar, toma, fuente: .blender, tipo: "blend1", fecha: mod(b1), archivo: b1, blend: b) }
                for c in listaCopias {
                    guard let tipo = esCopia(c, de: toma) else { continue }
                    let u = copias.appendingPathComponent(c)
                    agregar(lugar, toma, fuente: .blender, tipo: tipo == "antes de recuperar" ? "antes" : (tipo == "sin guardar" ? "singuardar" : "copia"),
                            fecha: mod(u), archivo: u, blend: b)
                }
            }
        }
        // a qué carpeta va cada versión. Urgente = trabajo que no alcanzaste a guardar y que es más nuevo que lo
        // último que guardaste (si guardaste después, ya no urge y se va con las automáticas)
        let ign = Ignorados.leer()
        var vivas: [String: Set<String>?] = [:]
        return m.values.map { t -> TomaR in
            var t = t
            if vivas[t.lugar] == nil { vivas[t.lugar] = .some(EnStudio.leer(t.lugar, "tomas").map { Set($0.map { base($0).0 }) }) }
            if let v = vivas[t.lugar] ?? nil { t.enStudio = v.contains(t.nombre) }
            for i in t.versiones.indices where ign.contains(t.versiones[i].id) { t.versiones[i].ignorado = true }
            let ultRivet = t.versiones.filter { $0.fuente == .rivet && $0.tipo == "guardado" && $0.variante == nil }.map(\.fecha).max() ?? .distantPast
            let ultBlender = t.versiones.filter { $0.esActual }.map(\.fecha).max() ?? .distantPast
            t.versiones.sort { $0.fecha > $1.fecha }
            var visto = Set<String>() // de cada rescate (o copia sin guardar) urge solo la más nueva; las demás, a automáticas
            for i in t.versiones.indices {
                let v = t.versiones[i]
                let rescate = v.fuente == .rivet && (v.tipo == "critica" || v.variante != nil)
                // uno ignorado no urge (y tampoco los más viejos que él)
                if rescate && v.fecha > ultRivet.addingTimeInterval(5) && visto.insert(v.variante ?? "critica").inserted && !v.ignorado { t.versiones[i].grupo = .urgente }
                else if v.tipo == "singuardar" && v.fecha > ultBlender && !v.ignorado { t.versiones[i].grupo = .urgente }
                else if (v.tipo == "guardado" && v.variante == nil) || v.tipo == "blend" || v.tipo == "blend1" { t.versiones[i].grupo = .guardado }
                else { t.versiones[i].grupo = .automatico }
            }
            t.versiones.sort { $0.fecha > $1.fecha }
            return t
        }.sorted { ($0.urgentes.isEmpty ? 1 : 0, -$0.ultima.timeIntervalSince1970) < ($1.urgentes.isEmpty ? 1 : 0, -$1.ultima.timeIntervalSince1970) }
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
    // el tema rivet (los mismos colores que la línea de tiempo de rivet en Studio)
    static func hex(_ h: UInt32) -> Color { Color(red: Double((h >> 16) & 255) / 255, green: Double((h >> 8) & 255) / 255, blue: Double(h & 255) / 255) }
    static let fondo = hex(0x22231F)
    static let panelR = hex(0x292A26)
    static let seccionR = hex(0x2E2F2A)
    static let tarjeta = hex(0x33342E)
    static let tarjetaHover = hex(0x3E3F38)
    static let raya = hex(0x3E3F38)
    static let texto = hex(0xE9DFC9)
    static let suave = hex(0xB9B39F)
    static let ambar = hex(0xE8A33D)
    static let oliva = hex(0x85866A)
    static let tintaAmbar = hex(0x22231F)
    static let naranjaBlender = Color(red: 0.92, green: 0.47, blue: 0.10)
    static let moradoRivet = hex(0xB9B39F)
}

struct EstiloBoton: ButtonStyle {
    var principal = false
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .padding(.horizontal, 12).padding(.vertical, 6)
            .foregroundColor(principal ? .tintaAmbar : .texto)
            .background(RoundedRectangle(cornerRadius: 7).fill(principal ? Color.ambar : Color.texto.opacity(0.07)))
            .overlay(RoundedRectangle(cornerRadius: 7).stroke(principal ? Color.clear : Color.texto.opacity(0.12), lineWidth: 0.5))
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
    // en el idioma elegido (se arman cada vez: si cambias de idioma, cambian)
    static var fHora: DateFormatter { let f = DateFormatter(); f.locale = Idioma.locale; f.setLocalizedDateFormatFromTemplate("jmm"); return f }
    static var fDia: DateFormatter {
        let f = DateFormatter(); f.locale = Idioma.locale
        if Idioma.actual == "es" { f.dateFormat = "EEEE d 'de' MMMM" } else { f.setLocalizedDateFormatFromTemplate("EEEEdMMMM") }
        return f
    }
    static var rel: RelativeDateTimeFormatter { let f = RelativeDateTimeFormatter(); f.locale = Idioma.locale; f.unitsStyle = .full; return f }
    static func hora(_ d: Date) -> String { fHora.string(from: d) }
    static func hace(_ d: Date) -> String {
        Date().timeIntervalSince(d) < 60 ? T("hace un momento") : rel.localizedString(for: d, relativeTo: Date())
    }
    static func dia(_ d: Date) -> String {
        let c = Calendar.current
        if c.isDateInToday(d) { return T("Hoy") }
        if c.isDateInYesterday(d) { return T("Ayer") }
        let s = fDia.string(from: d)
        return s.prefix(1).uppercased() + s.dropFirst()
    }
}

final class Modelo: ObservableObject {
    @Published var tomas: [TomaR] = []
    @Published var elegida: String?
    @Published var confirmar: Version?
    @Published var borrar: Version?
    @Published var listo: (titulo: String, texto: String, bien: Bool)?
    @Published var abiertas: Set<String> = ["guardado"] // carpetas abiertas (Copias automáticas empieza cerrada)

    @Published var parte: Parte = .tomas
    @Published var cosas: [Cosa] = []       // rigs o recetas, según el apartado
    @Published var cosaElegida: String?
    @Published var tirarCosa: Cosa?
    @Published var tirarTomas: [TomaR]?     // tomas que ya no están en Studio, a la Papelera
    @Published var verIdas = false          // "Ya no están en Studio" empieza cerrado

    var toma: TomaR? { tomas.first { $0.id == elegida } }

    func cargar() {
        tomas = Buscar.todo()
        if elegida == nil || !tomas.contains(where: { $0.id == elegida }) { elegida = (tomas.first { $0.enStudio } ?? tomas.first)?.id }
        cargarCosas()
    }

    func ignorar(_ vs: [Version], _ si: Bool) {
        Ignorados.poner(vs.map(\.id), si)
        listo = si ? (vs.count == 1 ? T("Listo: ese rescate ya no te avisa") : T("Listo: esos rescates ya no te avisan"),
                      T("No se borró nada: sigue en Copias automáticas, con la marca «Ignorado». Ahí mismo le puedes dar «Avisar otra vez»."), true)
                   : (T("Listo: vuelve a avisarte"), T("Si es más nuevo que lo último que guardaste, vuelve a salir en Por recuperar."), true)
        cargar()
    }

    func tirar(_ v: Version) {
        borrar = nil
        guard v.descartable else { return }
        do {
            try fm.trashItem(at: v.archivo, resultingItemURL: nil)
            // las copias más viejas del mismo rescate no deben "subir" a Por recuperar en su lugar:
            // se quedan guardadas pero ignoradas (en Copias automáticas)
            let k = v.claveRescate
            let hermanos = (toma?.versiones ?? []).filter { $0.id != v.id && k != nil && $0.claveRescate == k && $0.fecha <= v.fecha }
            Ignorados.poner(hermanos.map(\.id), true)
            listo = (T("Listo: se fue a la Papelera"), T("«{}» de las {} está en la Papelera de tu Mac. Si te equivocaste, sácalo de ahí con «Devolver» y vuelve a salir aquí.", v.titulo, Texto.hora(v.fecha)), true)
        } catch {
            listo = (T("No se pudo"), T("No pude mandarlo a la Papelera:") + " \(error.localizedDescription)", false)
        }
        cargar()
    }

    func usar(_ v: Version) {
        guard let t = toma else { return }
        confirmar = nil
        do {
            if v.fuente == .rivet {
                try Usar.enRivet(v, lugar: t.lugar)
                listo = (T("Listo: regresa a Roblox Studio"),
                         T("rivet abre «{}» de las {} como una toma nueva en cuanto vuelvas a Studio. Tu toma de ahora no se tocó. Si es la buena, guárdala en rivet.", v.titulo, Texto.hora(v.fecha)), true)
            } else {
                let copia = try Usar.enBlender(v, toma: (v.blend?.deletingPathExtension().lastPathComponent) ?? t.nombre)
                listo = (v.esActual ? T("Listo: Blender recarga lo guardado") : T("Listo: Blender vuelve a la de las {}", Texto.hora(v.fecha)),
                         (copia != nil ? T("Lo que había antes quedó como «Copia de antes de recuperar» (en Copias automáticas).") + " " : "")
                         + T("Si tienes la toma abierta en Blender, se recarga sola en unos segundos. Si rivet está en vivo la trae solo; si no, en rivet dale Traer de Blender."), true)
            }
        } catch {
            listo = (T("No se pudo"), T("No pude preparar esa versión:") + " \(error.localizedDescription)", false)
        }
        cargar()
    }
}

struct VistaRecuperar: View {
    @ObservedObject var m: Modelo

    var body: some View {
        HStack(spacing: 0) {
            lista.frame(width: 260)
            Rectangle().fill(Color.raya).frame(width: 0.5)
            Group { if m.parte == .tomas { detalle } else { DetalleCosa(m: m) } }.frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(Color.fondo)
        .foregroundColor(.texto)
        .overlay(confirmacion)
        .overlay(confirmarBorrar)
        .overlay(ConfirmarTirar(m: m))
    }

    // ------------------------------------------------ izquierda: tus escenas, por juego
    var lista: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 3) {
                Text(T("Trabajos")).font(.system(size: 17, weight: .bold))
                Pestanas(m: m).padding(.top, 5)
                Text(m.parte.ayuda).font(.system(size: 11)).foregroundColor(.suave).fixedSize(horizontal: false, vertical: true).padding(.top, 4)
            }
            .padding(.horizontal, 16).padding(.top, 18).padding(.bottom, 10)
            Desplazable {
                VStack(alignment: .leading, spacing: 2) {
                    if m.parte == .tomas {
                        ForEach(lugares(m.tomas.filter(\.enStudio)), id: \.0) { l in
                            tituloLugar(l.0)
                            ForEach(l.1) { t in filaToma(t) }
                        }
                        idas
                    } else {
                        ListaCosas(m: m)
                    }
                }
                .padding(.horizontal, 8).padding(.bottom, 12)
            }
        }
        .background(Color.panelR)
    }

    func tituloLugar(_ s: String) -> some View {
        Text(s.uppercased()).font(.system(size: 10, weight: .semibold)).foregroundColor(.suave).lineLimit(1)
            .padding(.horizontal, 10).padding(.top, 10).padding(.bottom, 2)
    }

    // las tomas que ya no están en tu lugar de Studio: aparte y cerradas, pero sus copias siguen aquí por si las quieres
    @ViewBuilder var idas: some View {
        let ts = m.tomas.filter { !$0.enStudio }
        if !ts.isEmpty {
            CabezaIdas(titulo: T("Ya no están en Studio"), n: ts.count, abierta: $m.verIdas)
            if m.verIdas {
                Text(T("Tomas que borraste o renombraste, o que no alcanzaste a guardar. Aquí siguen sus copias."))
                    .font(.system(size: 11)).foregroundColor(.suave).fixedSize(horizontal: false, vertical: true).padding(.horizontal, 10)
                Button(T("Mandar todas a la Papelera…")) { m.tirarTomas = ts }.buttonStyle(EstiloBoton()).padding(.horizontal, 10).padding(.vertical, 4)
                ForEach(lugares(ts), id: \.0) { l in
                    tituloLugar(l.0)
                    ForEach(l.1) { t in filaToma(t) }
                }
            }
        }
    }

    func lugares(_ ts: [TomaR]) -> [(String, [TomaR])] {
        var out: [(String, [TomaR])] = []
        for t in ts {
            if let i = out.firstIndex(where: { $0.0 == t.lugarNombre }) { out[i].1.append(t) } else { out.append((t.lugarNombre, [t])) }
        }
        return out
    }

    func filaToma(_ t: TomaR) -> some View {
        let sel = t.id == m.elegida
        let urg = t.enStudio ? t.urgentes.count : 0 // las que ya no están en Studio no avisan
        return HStack(spacing: 10) {
            Image(systemName: "film.stack").font(.system(size: 14)).foregroundColor(sel ? .ambar : .suave).frame(width: 18)
            VStack(alignment: .leading, spacing: 2) {
                Text(t.nombre).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                Text(urg > 0 ? (urg == 1 ? T("Hay 1 rescate por recuperar") : T("Hay {} rescates por recuperar", urg)) : Texto.hace(t.ultima))
                    .font(.system(size: 11, weight: urg > 0 ? .medium : .regular))
                    .foregroundColor(urg > 0 ? .naranjaBlender : .suave).lineLimit(1)
            }
            Spacer(minLength: 0)
            if urg > 0 { Circle().fill(Color.naranjaBlender).frame(width: 8, height: 8) }
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: 8).fill(sel ? Color.tarjetaHover : Color.clear))
        .contentShape(Rectangle())
        .onTapGesture { m.elegida = t.id; m.listo = nil }
    }

    // ------------------------------------------------ derecha: la escena
    @ViewBuilder var detalle: some View {
        if let t = m.toma {
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .top, spacing: 10) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(t.nombre).font(.system(size: 20, weight: .bold)).lineLimit(1)
                        Text(t.enStudio ? T("{} · {} versiones · lo de ahora se guarda antes de cambiarlo", t.lugarNombre, t.versiones.count)
                                        : T("{} · {} versiones · esta toma ya no está en Studio", t.lugarNombre, t.versiones.count))
                            .font(.system(size: 12)).foregroundColor(.suave).lineLimit(1)
                    }
                    Spacer(minLength: 0)
                    if !t.enStudio {
                        Button { m.listo = nil; m.tirarTomas = [t] } label: { Image(systemName: "trash").font(.system(size: 12)) }
                            .buttonStyle(EstiloBoton()).help(T("Mandar esta toma y todas sus copias a la Papelera"))
                    }
                }
                .padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 10)
                if let l = m.listo { aviso(l) }
                Desplazable {
                    VStack(alignment: .leading, spacing: 10) {
                        if !t.urgentes.isEmpty { urgentes(t.urgentes) }
                        carpeta("auto", T("Copias automáticas"), "clock.arrow.circlepath",
                                T("rivet y Blender las hacen solos mientras trabajas"), t.automaticos)
                        carpeta("guardado", T("Guardados"), "tray.full", T("Cuando le diste Guardar en rivet o en Blender"), t.guardados)
                    }
                    .padding(.horizontal, 22).padding(.top, 4).padding(.bottom, 18)
                }
            }
        } else {
            VStack(spacing: 10) {
                Image(systemName: "tray").font(.system(size: 34)).foregroundColor(.suave)
                Text(T("Todavía no hay nada que recuperar")).font(.system(size: 15, weight: .semibold))
                Text(T("Cuando guardes en rivet o en Blender, tus versiones aparecen aquí.")).font(.system(size: 12)).foregroundColor(.suave)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    // lo urgente: trabajo que no alcanzaste a guardar, más nuevo que lo último que guardaste
    func urgentes(_ vs: [Version]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill").foregroundColor(.naranjaBlender)
                VStack(alignment: .leading, spacing: 1) {
                    Text(T("Por recuperar")).font(.system(size: 14, weight: .bold))
                    Text(T("Trabajo que no alcanzaste a guardar. Es más nuevo que lo último que guardaste. ¿No te importa? Dale Ignorar."))
                        .font(.system(size: 11)).foregroundColor(.suave).fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 8)
                if vs.count > 1 {
                    Button(T("Ignorar todos")) { m.ignorar(vs, true) }.buttonStyle(EstiloBoton())
                        .help(T("Dejan de avisarte. No se borra nada: pasan a Copias automáticas"))
                }
            }
            ForEach(vs) { v in filaVersion(v, resaltar: true) }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 12).fill(Color.naranjaBlender.opacity(0.10)))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.naranjaBlender.opacity(0.35), lineWidth: 1))
    }

    // una mini carpeta que se abre y se cierra
    func carpeta(_ id: String, _ titulo: String, _ icono: String, _ sub: String, _ vs: [Version]) -> some View {
        let abierta = m.abiertas.contains(id)
        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 10) {
                Image(systemName: abierta ? "chevron.down" : "chevron.right").font(.system(size: 11, weight: .bold))
                    .foregroundColor(.suave).frame(width: 12)
                Image(systemName: icono).font(.system(size: 15)).foregroundColor(.suave)
                VStack(alignment: .leading, spacing: 1) {
                    Text(titulo).font(.system(size: 14, weight: .bold))
                    Text(sub).font(.system(size: 11)).foregroundColor(.suave)
                }
                Spacer()
                Text(vs.isEmpty ? T("ninguna") : T("{} · la última {}", vs.count, Texto.hace(vs[0].fecha)))
                    .font(.system(size: 11)).foregroundColor(.suave)
            }
            .padding(.horizontal, 12).padding(.vertical, 10)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color.seccionR))
            .contentShape(Rectangle())
            .onTapGesture { if abierta { m.abiertas.remove(id) } else { m.abiertas.insert(id) } }
            if abierta {
                ForEach(dias(vs), id: \.0) { d in
                    Text(d.0).font(.system(size: 11, weight: .semibold)).foregroundColor(.suave).padding(.top, 4).padding(.leading, 26)
                    ForEach(d.1) { v in filaVersion(v, resaltar: false).padding(.leading, 22) }
                }
            }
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

    func aviso(_ l: (titulo: String, texto: String, bien: Bool)) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: l.bien ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                .font(.system(size: 18)).foregroundColor(l.bien ? .hex(0x6FAE66) : .ambar)
            VStack(alignment: .leading, spacing: 3) {
                Text(l.titulo).font(.system(size: 13, weight: .semibold))
                Text(l.texto).font(.system(size: 11)).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            Button(T("Entendido")) { m.listo = nil }.buttonStyle(EstiloBoton())
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill((l.bien ? Color.hex(0x6FAE66) : Color.ambar).opacity(0.14)))
        .padding(.horizontal, 22).padding(.bottom, 6)
    }

    func icono(_ v: Version) -> some View {
        let c: Color = v.fuente == .rivet ? .moradoRivet : .naranjaBlender
        return ZStack {
            Circle().fill(c.opacity(0.16))
            Image(systemName: v.fuente == .rivet ? "figure.walk" : "cube.transparent").font(.system(size: 13, weight: .semibold)).foregroundColor(c)
        }
        .frame(width: 32, height: 32)
    }

    func filaVersion(_ v: Version, resaltar: Bool) -> some View {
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
                Text(v.detalle).font(.system(size: 11)).foregroundColor(.suave).lineLimit(1)
                if v.ignorado {
                    HStack(spacing: 6) {
                        Text(T("Ignorado")).font(.system(size: 10, weight: .semibold)).foregroundColor(.suave)
                            .padding(.horizontal, 6).padding(.vertical, 1).background(Capsule().fill(Color.texto.opacity(0.08)))
                        Text(T("Avisar otra vez")).font(.system(size: 10, weight: .semibold)).foregroundColor(.ambar)
                            .onTapGesture { m.ignorar([v], false) }
                    }
                }
            }
            Spacer(minLength: 8)
            VStack(alignment: .trailing, spacing: 2) {
                Text(Texto.hora(v.fecha)).font(.system(size: 13, weight: .medium)).monospacedDigit()
                Text(Calendar.current.isDateInToday(v.fecha) ? Texto.hace(v.fecha) : Texto.dia(v.fecha)).font(.system(size: 10)).foregroundColor(.suave)
            }
            if resaltar && v.descartable {
                Button(T("Ignorar")) { m.ignorar([v], true) }.buttonStyle(EstiloBoton())
                    .help(T("Deja de avisarte. No se borra: pasa a Copias automáticas"))
            }
            Button(v.esActual ? T("Recargar") : T("Usar esta")) { m.listo = nil; m.confirmar = v }.buttonStyle(EstiloBoton(principal: resaltar))
            if v.descartable {
                Button { m.listo = nil; m.borrar = v } label: { Image(systemName: "trash").font(.system(size: 12)) }
                    .buttonStyle(EstiloBoton()).help(T("Mandar a la Papelera"))
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 9)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.tarjeta))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.raya, lineWidth: 0.5))
    }

    // ------------------------------------------------ "¿seguro?"
    @ViewBuilder var confirmacion: some View {
        if let v = m.confirmar {
            ZStack {
                Color.black.opacity(0.45).onTapGesture { m.confirmar = nil }
                VStack(alignment: .leading, spacing: 12) {
                    HStack(spacing: 10) {
                        icono(v)
                        Text(tituloConfirmar(v)).font(.system(size: 15, weight: .bold))
                    }
                    Text(textoConfirmar(v)).font(.system(size: 12)).fixedSize(horizontal: false, vertical: true)
                    HStack {
                        Spacer()
                        Button(T("Cancelar")) { m.confirmar = nil }.buttonStyle(EstiloBoton())
                        Button(v.fuente == .rivet ? T("Abrir en rivet") : (v.esActual ? T("Recargar") : T("Volver a esta"))) { m.usar(v) }
                            .buttonStyle(EstiloBoton(principal: true))
                    }
                    .padding(.top, 4)
                }
                .padding(20)
                .frame(width: 430)
                .foregroundColor(.texto)
                .background(RoundedRectangle(cornerRadius: 14).fill(Color.panelR))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(Color.raya, lineWidth: 0.5))
                .shadow(color: .black.opacity(0.25), radius: 18, y: 6)
            }
        }
    }

    // ------------------------------------------------ "¿la mando a la Papelera?"
    @ViewBuilder var confirmarBorrar: some View {
        if let v = m.borrar {
            ZStack {
                Color.black.opacity(0.45).onTapGesture { m.borrar = nil }
                VStack(alignment: .leading, spacing: 12) {
                    HStack(spacing: 10) {
                        icono(v)
                        Text(T("¿Mandar a la Papelera «{}» de las {}?", v.titulo, Texto.hora(v.fecha))).font(.system(size: 15, weight: .bold))
                    }
                    Text(T("Se va a la Papelera de tu Mac y deja de salir aquí. Mientras no vacíes la Papelera, lo puedes devolver.") + "\n\n" + T("Si solo no quieres que te avise, mejor dale Ignorar: así no se mueve nada."))
                        .font(.system(size: 12)).fixedSize(horizontal: false, vertical: true)
                    HStack {
                        Spacer()
                        Button(T("Cancelar")) { m.borrar = nil }.buttonStyle(EstiloBoton())
                        if !v.ignorado { Button(T("Mejor ignorar")) { m.borrar = nil; m.ignorar([v], true) }.buttonStyle(EstiloBoton()) }
                        Button(T("A la Papelera")) { m.tirar(v) }.buttonStyle(EstiloBoton(principal: true))
                    }
                    .padding(.top, 4)
                }
                .padding(20)
                .frame(width: 430)
                .foregroundColor(.texto)
                .background(RoundedRectangle(cornerRadius: 14).fill(Color.panelR))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(Color.raya, lineWidth: 0.5))
                .shadow(color: .black.opacity(0.25), radius: 18, y: 6)
            }
        }
    }

    func tituloConfirmar(_ v: Version) -> String {
        if v.fuente == .rivet { return T("¿Abrir en rivet la de las {}?", Texto.hora(v.fecha)) }
        return v.esActual ? T("¿Recargar lo guardado en Blender?") : T("¿Volver en Blender a la de las {}?", Texto.hora(v.fecha))
    }
    func textoConfirmar(_ v: Version) -> String {
        if v.fuente == .rivet {
            return T("rivet la abre como una toma nueva, junto a «{}». Tu toma de ahora no se toca ni se borra.", m.toma?.nombre ?? T("tu toma")) + "\n\n" + T("Después de darle aquí, regresa a Roblox Studio: rivet la abre solo.")
        }
        if v.esActual {
            return T("Blender vuelve a lo que guardaste a las {}. Si tenía cambios sin guardar, primero los guarda como copia, por si acaso.", Texto.hora(v.fecha))
        }
        return T("Tu .blend de ahora se guarda primero como copia (en Copias automáticas, como «Copia de antes de recuperar»), así que siempre puedes regresar.") + "\n\n" + T("Si Blender tiene la toma abierta, se recarga solo en unos segundos. Si rivet está en vivo, lo trae solo; si no, en rivet dale Traer de Blender.")
    }
}

// ---------------------------------------------------------------- la ventana (solo existe mientras está abierta)
final class VentanaRecuperar: NSObject, NSWindowDelegate {
    static var actual: VentanaRecuperar?
    let ventana: NSWindow
    let modelo = Modelo()

    static func mostrar(_ parte: Parte? = nil) { // sin parte: se queda en el apartado donde estabas
        let v = actual ?? VentanaRecuperar()
        actual = v
        if let parte { v.modelo.ir(parte) }
        v.modelo.cargar()
        NSApp.activate(ignoringOtherApps: true)
        v.ventana.makeKeyAndOrderFront(nil)
    }

    override init() {
        modelo.cargar()
        ventana = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 860, height: 580),
                           styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        super.init()
        ventana.title = T("rivet · Trabajos")
        ventana.isReleasedWhenClosed = false
        ventana.appearance = NSAppearance(named: .darkAqua) // el tema rivet es oscuro
        ventana.backgroundColor = NSColor(red: 0x22 / 255.0, green: 0x23 / 255.0, blue: 0x1F / 255.0, alpha: 1)
        ventana.minSize = NSSize(width: 640, height: 400)
        // el tamaño lo manda la ventana (no el contenido): si no, SwiftUI la estira al alto de toda la lista
        // y no se puede achicar
        let hc = NSHostingController(rootView: VistaRecuperar(m: modelo).frame(minWidth: 640, minHeight: 400))
        hc.sizingOptions = []
        ventana.contentViewController = hc
        // tamaño cómodo al abrir: 820×540, y nunca más grande que la pantalla
        var tam = NSSize(width: 820, height: 540)
        if let p = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame {
            tam.width = min(tam.width, p.width - 80)
            tam.height = min(tam.height, p.height - 80)
        }
        ventana.setContentSize(tam)
        ventana.setFrameAutosaveName("rivetRecuperar2") // recuerda el tamaño y lugar que le dejes
        if !ventana.setFrameUsingName("rivetRecuperar2") { ventana.center() }
        ventana.delegate = self
        Idioma.alCambiar.append { [weak self] in
            guard let self = self else { return }
            self.ventana.title = T("rivet · Trabajos")
            self.modelo.listo = nil
            self.modelo.cargar()
        }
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
    if let p = ProcessInfo.processInfo.environment["RIVET_FOTO_PARTE"], let q = Parte(rawValue: p) { m.parte = q }
    if ProcessInfo.processInfo.environment["RIVET_FOTO_IDAS"] != nil { m.verIdas = true }
    m.cargar()
    if let c = ProcessInfo.processInfo.environment["RIVET_FOTO_COSA"] { probarCosa(m, c) }
    if let n = ProcessInfo.processInfo.environment["RIVET_FOTO_TOMA"], let t = m.tomas.first(where: { $0.nombre == n }) { m.elegida = t.id }
    if ProcessInfo.processInfo.environment["RIVET_FOTO_AUTO"] != nil { m.abiertas.insert("auto") }
    if let c = confirmar, c == "rivet" || c == "blender", let t = m.toma {
        m.confirmar = t.versiones.first { c == "rivet" ? $0.fuente == .rivet : ($0.fuente == .blender && !$0.esActual) }
        m.abiertas.insert("auto")
    }
    if let c = confirmar, c.hasPrefix("usar:") {
        // prueba: usa de verdad la versión cuyo archivo termina así (en la carpeta de pruebas) y dice qué pasó
        let fin = String(c.dropFirst(5))
        for t in m.tomas { if let v = t.versiones.first(where: { $0.archivo.path.hasSuffix(fin) }) { m.elegida = t.id; m.usar(v); break } }
        print("listo: \(m.listo?.titulo ?? "nada") | \(m.listo?.texto ?? "")")
    }
    if let c = confirmar, c.hasPrefix("ignorar:") || c.hasPrefix("tirar:") || c.hasPrefix("borrar:") {
        // prueba: ignora / tira / pregunta por la versión cuyo archivo termina así
        let fin = String(c.drop(while: { $0 != ":" }).dropFirst())
        for t in m.tomas {
            if let v = t.versiones.first(where: { $0.archivo.path.hasSuffix(fin) }) {
                m.elegida = t.id
                if c.hasPrefix("ignorar:") { m.ignorar([v], true) } else if c.hasPrefix("tirar:") { m.tirar(v) } else { m.borrar = v }
                break
            }
        }
        m.abiertas.insert("auto")
        print("listo: \(m.listo?.titulo ?? "nada") | urgentes=\(m.toma?.urgentes.count ?? -1) ignorados=\(m.toma?.versiones.filter(\.ignorado).count ?? -1)")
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
