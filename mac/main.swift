// rivet compañero (Mac)
// Una app chiquita que vive como iconito en la barra de arriba. Deja que rivet (el plugin de Roblox Studio)
// guarde respaldos y archivos en Documentos/rivet. Un plugin de Roblox no puede escribir en tu disco; esto sí.
//
// Seguridad (lo mismo que promete rivet):
//   · Solo escucha en 127.0.0.1 (tu propia compu). Nadie de internet ni de tu red puede entrar.
//   · Solo hace caso a quien tenga tu código de emparejamiento.
//   · Rechaza a las páginas web (navegadores) aunque traigan el código.
//   · Solo lee y escribe dentro de Documentos/rivet. No corre comandos ni abre nada que le pidan.
import AppKit
import Foundation
import Network
import ServiceManagement

// la versión publicada (la de la página oficial): rivet la compara con la más nueva para avisarte si hay una nueva
let LANZAMIENTO = "1.4"
let VERSION = "7" // 7: ventana Trabajos (Tomas, Rigs, Recetas) y /studio
// las pruebas pueden usar otro puerto (RIVET_PRUEBA + RIVET_PRUEBA_PUERTO) para no chocar con el compañero abierto
let PUERTO: UInt16 = ProcessInfo.processInfo.environment["RIVET_PRUEBA"] != nil
    ? (UInt16(ProcessInfo.processInfo.environment["RIVET_PRUEBA_PUERTO"] ?? "") ?? 34873) : 34873
let MAX_CUERPO = 64 * 1024 * 1024
// cada tipo de respaldo vive en su propia subcarpeta de la toma, y guarda su propia cantidad
let TIPOS: [(clave: String, carpeta: String, cuantos: Int)] = [
    ("guardado", "Guardados", 30),     // los que guardaste tú
    ("automatica", "Automáticos", 10), // cada pocos minutos; se van reemplazando
    ("critica", "Críticos", 10),       // sobrecarga, congelón, cerrar sin guardar
]
func tipoInfo(_ clave: String) -> (clave: String, carpeta: String, cuantos: Int)? { TIPOS.first { $0.clave == clave } }
// los respaldos de antes vivían sueltos en la carpeta de la toma, a veces con el tipo al final del nombre
func tipoViejo(_ n: String) -> String {
    for t in TIPOS where n.hasSuffix(" \(t.clave).json") { return t.clave }
    return "guardado"
}

let fm = FileManager.default
// RIVET_PRUEBA=<carpeta>: solo el servidor, sin iconito, en otra carpeta (para las pruebas)
let PRUEBA = ProcessInfo.processInfo.environment["RIVET_PRUEBA"]
let CARPETA = PRUEBA.map { URL(fileURLWithPath: $0) } ?? fm.homeDirectoryForCurrentUser.appendingPathComponent("Documents").appendingPathComponent("rivet")
let RESPALDOS = CARPETA.appendingPathComponent("respaldos")
let EXPORTADOS = CARPETA.appendingPathComponent("exportados")
let BIBLIOTECA = CARPETA.appendingPathComponent("biblioteca")
let RECETAS = CARPETA.appendingPathComponent("recetas")
let AJUSTES = CARPETA.appendingPathComponent(".companero.json")

// ---------------------------------------------------------------- utilidades
func limpio(_ s: String, _ maximo: Int = 80) -> String {
    let re = try! NSRegularExpression(pattern: "[^\\w\\- .()]")
    var n = re.stringByReplacingMatches(in: s, range: NSRange(s.startIndex..., in: s), withTemplate: "_")
    n = n.replacingOccurrences(of: "..", with: "_").trimmingCharacters(in: CharacterSet(charactersIn: " ."))
    if n.isEmpty { n = "sin_nombre" }
    return String(n.prefix(maximo))
}
// una ruta de respaldo que manda rivet: exactamente "lugar/toma/<subcarpeta de tipo>/archivo.json", cada parte ya limpia
func rutaSegura(_ ruta: String) -> URL? {
    let partes = ruta.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
    guard partes.count == 4 else { return nil }
    for p in partes { if p.isEmpty || p.contains("..") || p != limpio(p, 200) { return nil } }
    guard TIPOS.contains(where: { $0.carpeta == partes[2] }), partes[3].hasSuffix(".json") else { return nil }
    return partes.reduce(RESPALDOS) { $0.appendingPathComponent($1) }
}
// mueve los respaldos sueltos de antes a su subcarpeta
func acomodar(_ carpeta: URL) {
    for x in (try? fm.contentsOfDirectory(atPath: carpeta.path)) ?? [] where x.hasSuffix(".json") {
        let p = carpeta.appendingPathComponent(x)
        var esDir: ObjCBool = false
        guard fm.fileExists(atPath: p.path, isDirectory: &esDir), !esDir.boolValue, let t = tipoInfo(tipoViejo(x)) else { continue }
        let sub = carpeta.appendingPathComponent(t.carpeta)
        try? fm.createDirectory(at: sub, withIntermediateDirectories: true)
        try? fm.moveItem(at: p, to: sub.appendingPathComponent(String(x.prefix(23)) + ".json"))
    }
}
// el nombre del lugar, para que la ventana Trabajos no muestre solo un número
func anotarNombre(_ lugar: String, _ nombre: Any?) {
    guard let ln = nombre as? String, !ln.isEmpty, !ln.contains("_AutoRecovery_") else { return }
    let c = RESPALDOS.appendingPathComponent(lugar)
    try? fm.createDirectory(at: c, withIntermediateDirectories: true)
    try? Data(String(ln.prefix(80)).utf8).write(to: c.appendingPathComponent(".nombre"), options: .atomic)
}
func cargarCodigo() -> String {
    try? fm.createDirectory(at: CARPETA, withIntermediateDirectories: true)
    if let d = try? Data(contentsOf: AJUSTES),
       let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any],
       let c = j["codigo"] as? String, c.count == 6 {
        return c
    }
    var n: UInt32 = 0
    _ = SecRandomCopyBytes(kSecRandomDefault, 4, &n)
    let c = String(format: "%06d", Int(n % 1_000_000))
    if let d = try? JSONSerialization.data(withJSONObject: ["codigo": c]) {
        try? d.write(to: AJUSTES, options: .atomic)
        try? fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: AJUSTES.path)
    }
    return c
}
func igualesSeguro(_ a: String, _ b: String) -> Bool {
    let x = Array(a.utf8), y = Array(b.utf8)
    if x.count != y.count { return false }
    var r: UInt8 = 0
    for i in 0..<x.count { r |= x[i] ^ y[i] }
    return r == 0
}

let CODIGO = cargarCodigo()

// lo que se ve en el menú
final class Estado {
    static var ultimo: String = "todavía no"
    static var hoy = 0
    static var alCambiar: (() -> Void)?
    static func anotar() {
        let f = DateFormatter(); f.dateFormat = "HH:mm"
        ultimo = f.string(from: Date())
        hoy += 1
        DispatchQueue.main.async { alCambiar?() }
    }
}

// ---------------------------------------------------------------- HTTP mínimo (solo lo que rivet usa)
struct Peticion {
    var metodo = ""
    var ruta = ""
    var cabeceras: [String: String] = [:] // en minúsculas
    var cuerpo = Data()
}

func responder(_ c: NWConnection, _ codigo: Int, _ datos: [String: Any]) {
    let cuerpo = (try? JSONSerialization.data(withJSONObject: datos)) ?? Data("{}".utf8)
    let texto = codigo == 200 ? "OK" : (codigo == 403 ? "Forbidden" : (codigo == 404 ? "Not Found" : "Error"))
    let h = "HTTP/1.1 \(codigo) \(texto)\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: \(cuerpo.count)\r\nConnection: close\r\n\r\n"
    var todo = Data(h.utf8)
    todo.append(cuerpo)
    c.send(content: todo, completion: .contentProcessed { _ in c.cancel() })
}

// códigos malos: los primeros 5 pasan (te equivocaste al escribirlo); después, cada uno hace esperar el doble
// (1 s, 2 s, 4 s… hasta 1 minuto) y mientras tanto no se acepta ninguno. Así nadie puede probar el millón de códigos.
let candado = NSLock()
var codigosMalos = 0
var esperarHasta = Date.distantPast

func permitido(_ p: Peticion) -> String? {
    let host = (p.cabeceras["host"] ?? "").lowercased()
    if host != "127.0.0.1:\(PUERTO)" && host != "localhost:\(PUERTO)" { return "host" }
    if p.cabeceras["origin"] != nil || p.cabeceras["sec-fetch-mode"] != nil || p.cabeceras["sec-fetch-site"] != nil { return "navegador" }
    guard let cod = p.cabeceras["x-rivet-codigo"] else { return "codigo" }
    candado.lock(); defer { candado.unlock() }
    if Date() < esperarHasta { return "espera" }
    if !igualesSeguro(cod, CODIGO) {
        codigosMalos += 1
        if codigosMalos >= 5 { esperarHasta = Date().addingTimeInterval(min(pow(2, Double(codigosMalos - 5)), 60)) }
        return "codigo"
    }
    codigosMalos = 0
    return nil
}

func atender(_ p: Peticion, _ c: NWConnection) {
    if p.metodo == "OPTIONS" { return responder(c, 403, ["ok": false]) }
    if let por = permitido(p) { return responder(c, 403, ["ok": false, "error": por]) }
    if p.metodo == "GET" {
        if p.ruta == "/hola" {
            return responder(c, 200, ["ok": true, "nombre": "rivet-companero", "version": VERSION, "lanzamiento": LANZAMIENTO, "carpeta": CARPETA.path, "app": "mac", "oficial": Firma.oficial,
                                       "funciones": (Video.disponible ? ["video"] : [String]()) + ["biblioteca", "recetas", "studio"]])
        }
        return responder(c, 404, ["ok": false, "error": "no existe"])
    }
    // Roblox manda una tabla vacía como [] (lista): cuenta como {} vacío
    let crudo = try? JSONSerialization.jsonObject(with: p.cuerpo)
    guard p.metodo == "POST", let d = (crudo as? [String: Any]) ?? ((crudo as? [Any])?.isEmpty == true ? [:] : nil) else {
        return responder(c, 400, ["ok": false, "error": "datos"])
    }
    do {
        switch p.ruta {
        case "/respaldo":
            let lugar = limpio(d["lugar"] as? String ?? "lugar"), toma = limpio(d["toma"] as? String ?? "toma")
            let tipo = tipoInfo(d["tipo"] as? String ?? "") ?? TIPOS[0]
            let base = RESPALDOS.appendingPathComponent(lugar).appendingPathComponent(toma)
            let carpeta = base.appendingPathComponent(tipo.carpeta)
            anotarNombre(lugar, d["lugarNombre"])
            try fm.createDirectory(at: carpeta, withIntermediateDirectories: true)
            acomodar(base)
            let ahora = Date()
            let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd HH.mm.ss.SSS"; f.locale = Locale(identifier: "en_US_POSIX")
            let nombre = f.string(from: ahora) + ".json"
            let final = carpeta.appendingPathComponent(nombre)
            var todo: [String: Any] = ["v": 1, "cuando": ahora.timeIntervalSince1970, "tipo": tipo.clave]
            for k in ["lugar", "toma", "motivo", "datos"] { if let x = d[k] { todo[k] = x } }
            let datos = try JSONSerialization.data(withJSONObject: todo)
            try datos.write(to: final, options: .atomic) // completo o nada
            let viejos = (try fm.contentsOfDirectory(atPath: carpeta.path)).filter { $0.hasSuffix(".json") }.sorted()
            if viejos.count > tipo.cuantos {
                for x in viejos.prefix(viejos.count - tipo.cuantos) { try? fm.removeItem(at: carpeta.appendingPathComponent(x)) }
            }
            Estado.anotar()
            return responder(c, 200, ["ok": true, "archivo": "\(lugar)/\(toma)/\(tipo.carpeta)/\(nombre)"])
        case "/studio":
            // qué tomas y rigs tiene tu lugar ahora: los que ya no existen salen aparte en Trabajos (solo se anotan nombres)
            let lugar = limpio(d["lugar"] as? String ?? "lugar")
            anotarNombre(lugar, d["lugarNombre"])
            try EnStudio.anotar(lugar, d)
            DispatchQueue.main.async { VentanaRecuperar.actual?.modelo.cargar() }
            return responder(c, 200, ["ok": true])
        case "/lista":
            let lugar = limpio(d["lugar"] as? String ?? "lugar")
            let base = RESPALDOS.appendingPathComponent(lugar)
            var out: [[String: Any]] = []
            if let tomas = try? fm.contentsOfDirectory(atPath: base.path) {
                for toma in tomas.sorted() {
                    let cp = base.appendingPathComponent(toma)
                    var esDir: ObjCBool = false
                    guard fm.fileExists(atPath: cp.path, isDirectory: &esDir), esDir.boolValue else { continue }
                    acomodar(cp)
                    for t in TIPOS {
                        let cs = cp.appendingPathComponent(t.carpeta)
                        for x in ((try? fm.contentsOfDirectory(atPath: cs.path)) ?? []).filter({ $0.hasSuffix(".json") }) {
                            let tam = ((try? fm.attributesOfItem(atPath: cs.appendingPathComponent(x).path))?[.size] as? Int) ?? 0
                            out.append(["ruta": "\(lugar)/\(toma)/\(t.carpeta)/\(x)", "toma": toma, "fecha": String(x.prefix(19)), "tipo": t.clave, "kb": tam / 1024])
                        }
                    }
                }
            }
            out.sort { (($0["ruta"] as! String) as NSString).lastPathComponent > (($1["ruta"] as! String) as NSString).lastPathComponent }
            return responder(c, 200, ["ok": true, "respaldos": Array(out.prefix(300))])
        case "/traer":
            guard let p2 = rutaSegura(d["ruta"] as? String ?? ""), fm.fileExists(atPath: p2.path),
                  let j = try? JSONSerialization.jsonObject(with: Data(contentsOf: p2)) else {
                return responder(c, 404, ["ok": false, "error": "no existe"])
            }
            return responder(c, 200, ["ok": true, "respaldo": j])
        case "/blender":
            // lo último que guardaste en Blender para una toma (el addon lo deja en respaldos/<lugar>/<toma>/Blender/)
            let cb = RESPALDOS.appendingPathComponent(limpio(d["lugar"] as? String ?? "lugar"))
                .appendingPathComponent(limpio(d["toma"] as? String ?? "toma")).appendingPathComponent("Blender")
            let xs = ((try? fm.contentsOfDirectory(atPath: cb.path)) ?? []).filter { $0.hasSuffix(".json") }.sorted()
            guard let x = xs.last, let j = try? JSONSerialization.jsonObject(with: Data(contentsOf: cb.appendingPathComponent(x))) else {
                return responder(c, 200, ["ok": true, "hay": false])
            }
            return responder(c, 200, ["ok": true, "hay": true, "archivo": x, "blender": j])
        case "/blenderTomas":
            // qué tomas de este lugar tienen algo guardado en Blender (rivet ve cuáles no tiene: tomas nuevas hechas en Blender)
            let base = RESPALDOS.appendingPathComponent(limpio(d["lugar"] as? String ?? "lugar"))
            var out: [[String: Any]] = []
            for toma in ((try? fm.contentsOfDirectory(atPath: base.path)) ?? []).sorted() {
                let cb = base.appendingPathComponent(toma).appendingPathComponent("Blender")
                if let x = ((try? fm.contentsOfDirectory(atPath: cb.path)) ?? []).filter({ $0.hasSuffix(".json") }).sorted().last {
                    out.append(["toma": toma, "archivo": x])
                }
            }
            return responder(c, 200, ["ok": true, "tomas": Array(out.prefix(200))])
        case "/pedido":
            // elegiste en Trabajos › Tomas una versión de rivet: rivet la pide al volver a Studio (una sola vez)
            let p = Usar.PEDIDO_RIVET
            guard let j = (try? JSONSerialization.jsonObject(with: Data(contentsOf: p))) as? [String: Any] else {
                return responder(c, 200, ["ok": true, "hay": false])
            }
            if Date().timeIntervalSince1970 - (j["cuando"] as? Double ?? 0) > 900 {
                try? fm.removeItem(at: p)
                return responder(c, 200, ["ok": true, "hay": false])
            }
            guard (j["lugar"] as? String) == limpio(d["lugar"] as? String ?? "lugar"), let ruta = j["ruta"] as? String, rutaSegura(ruta) != nil else {
                return responder(c, 200, ["ok": true, "hay": false])
            }
            try? fm.removeItem(at: p)
            return responder(c, 200, ["ok": true, "hay": true, "ruta": ruta])
        case "/video":
            // tú eliges el video en una ventana de macOS; rivet no puede decir qué archivo abrir
            guard Video.disponible else { return responder(c, 400, ["ok": false, "error": "macos14"]) }
            if !Video.ocupado { Video.empezar(rutaPrueba: PRUEBA != nil ? d["ruta"] as? String : nil) }
            return responder(c, 200, Video.foto())
        case "/videoEstado":
            return responder(c, 200, Video.foto())
        case "/biblioteca":
            // tu biblioteca de modelos ya rigueados: Documentos/rivet/biblioteca/<nombre>.rbxm (+ <nombre>.json con lo que es).
            // Un .rbxm que pongas tú en esa carpeta también sale en rivet.
            try fm.createDirectory(at: BIBLIOTECA, withIntermediateDirectories: true)
            let nombre = limpio(d["nombre"] as? String ?? "modelo", 80)
            let rbxm = BIBLIOTECA.appendingPathComponent(nombre + ".rbxm")
            let meta = BIBLIOTECA.appendingPathComponent(nombre + ".json")
            switch d["accion"] as? String ?? "lista" {
            case "guardar":
                guard let b64 = d["rbxm"] as? String, let datos = Data(base64Encoded: b64), !datos.isEmpty else {
                    return responder(c, 400, ["ok": false, "error": "datos"])
                }
                try datos.write(to: rbxm, options: .atomic)
                var m: [String: Any] = ["v": 1, "nombre": nombre, "cuando": Date().timeIntervalSince1970]
                if let i = d["info"] { m["info"] = i }
                try JSONSerialization.data(withJSONObject: m).write(to: meta, options: .atomic)
                return responder(c, 200, ["ok": true, "nombre": nombre, "ruta": rbxm.path])
            case "traer":
                guard let datos = try? Data(contentsOf: rbxm) else { return responder(c, 404, ["ok": false, "error": "no existe"]) }
                return responder(c, 200, ["ok": true, "nombre": nombre, "rbxm": datos.base64EncodedString()])
            case "borrar":
                // no se borra: se va a biblioteca/papelera con la fecha
                let pap = BIBLIOTECA.appendingPathComponent("papelera")
                try fm.createDirectory(at: pap, withIntermediateDirectories: true)
                let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd HH.mm.ss"; f.locale = Locale(identifier: "en_US_POSIX")
                let sello = f.string(from: Date())
                for (x, ext) in [(rbxm, "rbxm"), (meta, "json")] where fm.fileExists(atPath: x.path) {
                    try fm.moveItem(at: x, to: pap.appendingPathComponent("\(nombre) \(sello).\(ext)"))
                }
                return responder(c, 200, ["ok": true])
            default:
                var out: [[String: Any]] = []
                for x in ((try? fm.contentsOfDirectory(atPath: BIBLIOTECA.path)) ?? []).filter({ $0.lowercased().hasSuffix(".rbxm") }).sorted() {
                    let n = String(x.dropLast(5))
                    let at = try? fm.attributesOfItem(atPath: BIBLIOTECA.appendingPathComponent(x).path)
                    var e: [String: Any] = ["nombre": n, "kb": ((at?[.size] as? Int) ?? 0) / 1024,
                                            "cuando": (at?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0]
                    if let j = (try? JSONSerialization.jsonObject(with: Data(contentsOf: BIBLIOTECA.appendingPathComponent(n + ".json")))) as? [String: Any],
                       let i = j["info"] { e["info"] = i }
                    out.append(e)
                }
                return responder(c, 200, ["ok": true, "modelos": Array(out.prefix(500)), "carpeta": BIBLIOTECA.path])
            }
        case "/recetas":
            // recetas de rivet (Enrollar, Ondular...): Documentos/rivet/recetas/<nombre>.receta (JSON con su autor).
            // Para compartir: manda el archivo. Para importar: ponlo en esa carpeta y sale en rivet.
            try fm.createDirectory(at: RECETAS, withIntermediateDirectories: true)
            let nombre = limpio(d["nombre"] as? String ?? "receta", 80)
            let archivo = RECETAS.appendingPathComponent(nombre + ".receta")
            switch d["accion"] as? String ?? "lista" {
            case "guardar":
                guard let r = d["receta"] as? [String: Any], JSONSerialization.isValidJSONObject(r) else {
                    return responder(c, 400, ["ok": false, "error": "datos"])
                }
                let datos = try JSONSerialization.data(withJSONObject: r, options: [.prettyPrinted, .sortedKeys])
                guard datos.count < 2 * 1024 * 1024 else { return responder(c, 400, ["ok": false, "error": "grande"]) }
                try datos.write(to: archivo, options: .atomic)
                return responder(c, 200, ["ok": true, "nombre": nombre, "ruta": archivo.path])
            case "traer":
                guard let datos = try? Data(contentsOf: archivo),
                      let r = (try? JSONSerialization.jsonObject(with: datos)) as? [String: Any] else {
                    return responder(c, 404, ["ok": false, "error": "no existe"])
                }
                return responder(c, 200, ["ok": true, "nombre": nombre, "receta": r])
            case "borrar":
                // no se borra: se va a recetas/papelera con la fecha
                let pap = RECETAS.appendingPathComponent("papelera")
                try fm.createDirectory(at: pap, withIntermediateDirectories: true)
                let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd HH.mm.ss"; f.locale = Locale(identifier: "en_US_POSIX")
                if fm.fileExists(atPath: archivo.path) {
                    try fm.moveItem(at: archivo, to: pap.appendingPathComponent("\(nombre) \(f.string(from: Date())).receta"))
                }
                return responder(c, 200, ["ok": true])
            case "mostrar":
                // el archivo en Finder (para mandarlo a alguien) o, sin nombre, la carpeta (para poner las que te mandan)
                let existe = d["nombre"] != nil && fm.fileExists(atPath: archivo.path)
                DispatchQueue.main.async {
                    if existe { NSWorkspace.shared.activateFileViewerSelecting([archivo]) } else { NSWorkspace.shared.open(RECETAS) }
                }
                return responder(c, 200, ["ok": true, "ruta": existe ? archivo.path : RECETAS.path])
            default:
                var out: [[String: Any]] = []
                for x in ((try? fm.contentsOfDirectory(atPath: RECETAS.path)) ?? []).filter({ $0.lowercased().hasSuffix(".receta") }).sorted() {
                    let n = String(x.dropLast(7))
                    let u = RECETAS.appendingPathComponent(x)
                    guard let datos = try? Data(contentsOf: u), datos.count < 2 * 1024 * 1024,
                          let r = (try? JSONSerialization.jsonObject(with: datos)) as? [String: Any] else { continue }
                    let at = try? fm.attributesOfItem(atPath: u.path)
                    var e: [String: Any] = ["nombre": n, "cuando": (at?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0]
                    for k in ["titulo", "descripcion", "autor", "basadaEn", "id", "version", "piezas"] { if let v = r[k] { e[k] = v } }
                    out.append(e)
                }
                return responder(c, 200, ["ok": true, "recetas": Array(out.prefix(500)), "carpeta": RECETAS.path])
            }
        case "/archivo":
            let nombre = limpio(d["nombre"] as? String ?? "archivo", 120)
            let ext = (nombre as NSString).pathExtension.lowercased()
            guard ["py", "bvh", "txt", "json", "csv"].contains(ext) else { return responder(c, 400, ["ok": false, "error": "tipo"]) }
            try fm.createDirectory(at: EXPORTADOS, withIntermediateDirectories: true)
            let p3 = EXPORTADOS.appendingPathComponent(nombre)
            try Data((d["contenido"] as? String ?? "").utf8).write(to: p3, options: .atomic)
            return responder(c, 200, ["ok": true, "ruta": p3.path])
        default:
            return responder(c, 404, ["ok": false, "error": "no existe"])
        }
    } catch {
        return responder(c, 500, ["ok": false, "error": String(String(describing: error).prefix(200))])
    }
}

let cola = DispatchQueue(label: "rivet.companero")

// los cortes por tiempo de las conexiones que todavía no mandan su pedido completo (solo se tocan en `cola`)
var pendientes: [ObjectIdentifier: DispatchWorkItem] = [:]

func leer(_ c: NWConnection, _ acumulado: Data) {
    c.receive(minimumIncompleteLength: 1, maximumLength: 1 << 20) { datos, _, fin, error in
        var buf = acumulado
        if let datos = datos { buf.append(datos) }
        if error != nil || buf.count > MAX_CUERPO + 65536 { c.cancel(); return }
        guard let corte = buf.range(of: Data("\r\n\r\n".utf8)) else {
            if fin { c.cancel() } else { leer(c, buf) }
            return
        }
        let cabeza = String(decoding: buf[..<corte.lowerBound], as: UTF8.self)
        var lineas = cabeza.components(separatedBy: "\r\n")
        let primera = lineas.removeFirst().split(separator: " ")
        guard primera.count >= 2 else { c.cancel(); return }
        var p = Peticion()
        p.metodo = String(primera[0])
        p.ruta = String(primera[1].split(separator: "?").first ?? "")
        for l in lineas {
            if let i = l.firstIndex(of: ":") {
                p.cabeceras[l[..<i].lowercased()] = l[l.index(after: i)...].trimmingCharacters(in: .whitespaces)
            }
        }
        let largo = Int(p.cabeceras["content-length"] ?? "0") ?? 0
        if largo < 0 || largo > MAX_CUERPO { return responder(c, 400, ["ok": false, "error": "grande"]) }
        let inicio = corte.upperBound
        if buf.count - inicio < largo {
            if fin { c.cancel() } else { leer(c, buf) }
            return
        }
        p.cuerpo = buf.subdata(in: inicio..<(inicio + largo))
        // el pedido llegó completo: ya no se corta por tiempo
        pendientes.removeValue(forKey: ObjectIdentifier(c))?.cancel()
        atender(p, c)
    }
}

var escucha: NWListener?
func empezarServidor() -> String? {
    do {
        let params = NWParameters.tcp
        params.acceptLocalOnly = true
        params.requiredLocalEndpoint = NWEndpoint.hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: PUERTO)!)
        let l = try NWListener(using: params)
        l.newConnectionHandler = { c in
            // solo conexiones de esta misma compu
            if case let .hostPort(host, _) = c.endpoint, "\(host)" != "127.0.0.1" && "\(host)" != "::1" && !"\(host)".hasPrefix("127.") {
                c.cancel(); return
            }
            c.start(queue: cola)
            // una conexión que no termina de mandar su pedido se corta a los 30 s (no se queda esperando para siempre)
            let id = ObjectIdentifier(c)
            let corte = DispatchWorkItem { pendientes.removeValue(forKey: id); c.cancel() }
            pendientes[id] = corte
            cola.asyncAfter(deadline: .now() + 30, execute: corte)
            leer(c, Data())
        }
        // si el puerto ya está ocupado (otro compañero abierto), NWListener no falla aquí sino después: se avisa y se cierra
        l.stateUpdateHandler = { estado in
            if case let .failed(e) = estado {
                DispatchQueue.main.async {
                    (NSApp.delegate as? App)?.aviso(T("No pude abrir el compañero"), T("Puede que ya tengas otro abierto (el puerto {} está ocupado).", PUERTO) + "\n\n\(e)")
                    NSApp.terminate(nil)
                }
            }
        }
        l.start(queue: cola)
        escucha = l
        return nil
    } catch {
        return String(describing: error)
    }
}

// ---------------------------------------------------------------- el iconito y su menú
final class App: NSObject, NSApplicationDelegate {
    var item: NSStatusItem!
    var lineaUltimo: NSMenuItem!
    var lineaInicio: NSMenuItem!

    func applicationDidFinishLaunching(_ n: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let b = item.button {
            // el monito de rivet (plantilla: macOS lo pinta claro u oscuro según la barra)
            let img = NSImage(named: "barra") ?? NSImage(systemSymbolName: "film.stack", accessibilityDescription: "rivet")
            img?.isTemplate = true
            b.image = img
            b.toolTip = T("rivet compañero")
        }
        armarMenu()
        Idioma.alCambiar.append { [weak self] in self?.armarMenu() }
        Estado.alCambiar = { [weak self] in self?.pintar() }
        pintar()
        arrancar()
    }

    // el menú del iconito (se vuelve a armar si cambias de idioma)
    func armarMenu() {
        item.button?.toolTip = T("rivet compañero")
        let menu = NSMenu()
        menu.addItem(withTitle: T("rivet compañero"), action: nil, keyEquivalent: "")
        // la firma: si la copia no es la oficial se dice siempre, no solo al abrir
        let fir = NSMenuItem(title: Firma.oficial ? T("Firma de rivet comprobada") : T("Esta copia no es la oficial"), action: Firma.oficial ? nil : #selector(abrirPagina), keyEquivalent: "")
        fir.target = self
        fir.image = NSImage(systemSymbolName: Firma.oficial ? "checkmark.seal" : "exclamationmark.triangle", accessibilityDescription: nil)
        menu.addItem(fir)
        let cod = NSMenuItem(title: T("Tu código: {}   (clic para copiar)", CODIGO), action: #selector(copiarCodigo), keyEquivalent: "")
        cod.target = self
        menu.addItem(cod)
        lineaUltimo = NSMenuItem(title: "", action: nil, keyEquivalent: "")
        menu.addItem(lineaUltimo)
        menu.addItem(.separator())
        // abre directo la ventana: adentro se elige Tomas, Rigs o Recetas
        let trab = NSMenuItem(title: T("Trabajos"), action: #selector(abrirTrabajos), keyEquivalent: "r")
        trab.target = self
        menu.addItem(trab)
        let abrir = NSMenuItem(title: T("Abrir la carpeta de respaldos"), action: #selector(abrirCarpeta), keyEquivalent: "")
        abrir.target = self
        menu.addItem(abrir)
        lineaInicio = NSMenuItem(title: T("Abrir al prender la compu"), action: #selector(alternarInicio), keyEquivalent: "")
        lineaInicio.target = self
        menu.addItem(lineaInicio)
        menu.addItem(.separator())
        let vid = NSMenuItem(title: Video.disponible ? T("Video a animación: ábrelo desde rivet (Importar)") : T("Video a animación: necesita macOS 14"), action: nil, keyEquivalent: "")
        vid.isEnabled = false
        menu.addItem(vid)
        menu.addItem(.separator())
        // Idioma: el de la compu al principio; lo que elijas aquí se queda
        let idi = NSMenuItem(title: T("Idioma"), action: nil, keyEquivalent: "")
        let sub = NSMenu()
        for (c, n) in Idioma.LISTA {
            let x = NSMenuItem(title: n, action: #selector(elegirIdioma(_:)), keyEquivalent: "")
            x.target = self
            x.representedObject = c
            x.state = c == Idioma.actual ? .on : .off
            sub.addItem(x)
        }
        idi.submenu = sub
        menu.addItem(idi)
        menu.addItem(.separator())
        let salir = NSMenuItem(title: T("Cerrar el compañero"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        menu.addItem(salir)
        item.menu = menu
        pintar()
    }
    @objc func elegirIdioma(_ x: NSMenuItem) {
        if let c = x.representedObject as? String { Idioma.poner(c) }
    }

    func arrancar() {
        // ya hay otro compañero abierto (por ejemplo, abriste la app dos veces): ese se queda y este se cierra
        if PRUEBA == nil, let id = Bundle.main.bundleIdentifier,
           NSRunningApplication.runningApplications(withBundleIdentifier: id).contains(where: { $0.processIdentifier != getpid() }) {
            aviso(T("rivet compañero ya está abierto"), T("Búscalo en el iconito de arriba."))
            NSApp.terminate(nil)
            return
        }

        // antes de escuchar a nadie o de pedir permisos: ¿esta copia es la de rivet?
        if !Firma.oficial {
            NSApp.activate(ignoringOtherApps: true)
            let a = NSAlert()
            a.alertStyle = .critical
            a.messageText = T("Esta copia no es la oficial")
            a.informativeText = T("Le falta la firma de rivet o alguien cambió sus archivos. No le des permisos: ciérrala y bájala otra vez de la página oficial.") + "\n\n" + Firma.PAGINA
            a.addButton(withTitle: T("Ir a la página oficial"))
            a.addButton(withTitle: T("Abrir de todos modos"))
            if a.runModal() == .alertFirstButtonReturn {
                abrirPagina()
                NSApp.terminate(nil)
                return
            }
        }

        if let error = empezarServidor() {
            aviso(T("No pude abrir el compañero"), T("Puede que ya tengas otro abierto (el puerto {} está ocupado).", PUERTO) + "\n\n\(error)")
            NSApp.terminate(nil)
            return
        }
        // la primera vez: explicar y mostrar el código
        let marca = CARPETA.appendingPathComponent(".bienvenida")
        if !fm.fileExists(atPath: marca.path) {
            try? Data().write(to: marca)
            aviso(T("rivet compañero está listo"),
                  T("Tu código de emparejamiento es:") + "\n\n\(CODIGO)\n\n" + T("Escríbelo en rivet (Conexiones › rivet compañero). Solo se pide una vez.") + "\n\n"
                  + T("El compañero vive en el iconito de arriba. Solo se conecta a tu propia compu (127.0.0.1), nunca a internet, y solo guarda en Documentos/rivet."))
        }
    }

    func pintar() {
        lineaUltimo?.title = Estado.hoy == 0 ? T("Último respaldo: todavía no") : T("Último respaldo: {}  ·  {} en esta sesión", Estado.ultimo, Estado.hoy)
        if #available(macOS 13.0, *) {
            lineaInicio?.state = SMAppService.mainApp.status == .enabled ? .on : .off
        } else {
            lineaInicio?.isEnabled = false
        }
    }
    func aviso(_ t: String, _ m: String) {
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert()
        a.messageText = t
        a.informativeText = m
        a.runModal()
    }
    @objc func copiarCodigo() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(CODIGO, forType: .string)
    }
    @objc func abrirPagina() { if let u = URL(string: Firma.PAGINA) { NSWorkspace.shared.open(u) } }
    @objc func abrirTrabajos() { VentanaRecuperar.mostrar() }
    @objc func abrirCarpeta() {
        try? fm.createDirectory(at: RESPALDOS, withIntermediateDirectories: true)
        NSWorkspace.shared.open(RESPALDOS)
    }
    @objc func alternarInicio() {
        if #available(macOS 13.0, *) {
            do {
                if SMAppService.mainApp.status == .enabled { try SMAppService.mainApp.unregister() } else { try SMAppService.mainApp.register() }
            } catch {
                aviso(T("No se pudo cambiar"), T("macOS no dejó cambiar el inicio automático:") + " \(error.localizedDescription)\n\n" + T("Puedes hacerlo en Ajustes del Sistema › General › Ítems de inicio."))
            }
        }
        pintar()
    }
}

// prueba de la conversión: RIVET_BVH_PRUEBA=<json con cuadros de puntos> imprime el BVH
if let j = ProcessInfo.processInfo.environment["RIVET_BVH_PRUEBA"] {
    let d = try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: j))) as! [String: Any]
    let cs = (d["cuadros"] as! [Any]).map { x -> [String: V3]? in
        guard let m = x as? [String: [Double]] else { return nil }
        return m.mapValues { V3(Float($0[0]), Float($0[1]), Float($0[2])) }
    }
    if let r = bvhDesdePuntos(cs, fps: d["fps"] as? Double ?? 30) { print(r.texto, terminator: "") } else { print("sin persona") }
    exit(0)
}
if let foto = ProcessInfo.processInfo.environment["RIVET_FOTO"] {
    MainActor.assumeIsolated { fotoDeVentana(foto, confirmar: ProcessInfo.processInfo.environment["RIVET_FOTO_CONFIRMAR"]) }
}
// pruebas: abre la ventana de recuperar, dice su tamaño, intenta achicarla y agrandarla, y sale
if PRUEBA != nil, ProcessInfo.processInfo.environment["RIVET_PROBAR_TAMANO"] != nil {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    DispatchQueue.main.async {
        VentanaRecuperar.mostrar()
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
            guard let w = VentanaRecuperar.actual?.ventana else { exit(1) }
            print("al abrir", w.frame.size, "pantalla", NSScreen.main?.visibleFrame.size ?? .zero, "redimensionable", w.styleMask.contains(.resizable))
            w.setContentSize(NSSize(width: 700, height: 450)); print("achicada", w.frame.size)
            w.setContentSize(NSSize(width: 1000, height: 700)); print("agrandada", w.frame.size)
            w.setContentSize(NSSize(width: 300, height: 200)); print("muy chica", w.frame.size)
            exit(0)
        }
    }
    app.run()
}
if PRUEBA != nil {
    if let e = empezarServidor() { print("error: \(e)"); exit(1) }
    print("prueba lista \(CODIGO) · firma \(Firma.funciona ? "funciona" : "ROTA")")
    if !Firma.funciona { exit(1) }
    dispatchMain()
}
let app = NSApplication.shared
let delegado = App()
app.delegate = delegado
app.setActivationPolicy(.accessory)
app.run()
