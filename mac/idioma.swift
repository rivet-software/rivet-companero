// rivet compañero · idiomas
// Los textos se escriben en español y se buscan en idiomas/companero.json (va dentro de la app, en Resources).
// Al abrir por primera vez se usa el idioma de la compu (si no es uno de los 6, inglés). Lo que elijas en
// "Idioma" se guarda en Documentos/rivet/.idioma (lo comparte con la app de Windows).
import Foundation

enum Idioma {
    static let LISTA: [(String, String)] = [("es", "Español"), ("en", "English"), ("pt", "Português"),
                                            ("fr", "Français"), ("it", "Italiano"), ("ru", "Русский")]
    static var ARCHIVO: URL { CARPETA.appendingPathComponent(".idioma") }
    static var alCambiar: [() -> Void] = []

    static let tabla: [String: [String: String]] = {
        var urls: [URL] = []
        if let u = Bundle.main.url(forResource: "companero", withExtension: "json") { urls.append(u) }
        // pruebas sin la app armada: idiomas/companero.json junto al código
        let exe = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
        urls.append(exe.appendingPathComponent("../idiomas/companero.json"))
        urls.append(URL(fileURLWithPath: FileManager.default.currentDirectoryPath).appendingPathComponent("idiomas/companero.json"))
        for u in urls {
            if let d = try? Data(contentsOf: u), let j = try? JSONSerialization.jsonObject(with: d) as? [String: [String: String]] { return j }
        }
        return [:]
    }()

    static func deLaCompu() -> String {
        if let env = ProcessInfo.processInfo.environment["RIVET_IDIOMA"], LISTA.contains(where: { $0.0 == env }) { return env }
        for p in Locale.preferredLanguages {
            let c = String(p.prefix(2)).lowercased()
            if LISTA.contains(where: { $0.0 == c }) { return c }
        }
        return "en"
    }

    static var actual: String = {
        if let env = ProcessInfo.processInfo.environment["RIVET_IDIOMA"], LISTA.contains(where: { $0.0 == env }) { return env }
        if let s = try? String(contentsOf: ARCHIVO, encoding: .utf8) {
            let c = s.trimmingCharacters(in: .whitespacesAndNewlines)
            if LISTA.contains(where: { $0.0 == c }) { return c }
        }
        return deLaCompu()
    }()

    static func poner(_ c: String) {
        guard LISTA.contains(where: { $0.0 == c }) else { return }
        actual = c
        try? FileManager.default.createDirectory(at: CARPETA, withIntermediateDirectories: true)
        try? Data(c.utf8).write(to: ARCHIVO, options: .atomic)
        for f in alCambiar { f() }
    }

    static var locale: Locale {
        Locale(identifier: ["es": "es_MX", "en": "en_US", "pt": "pt_BR", "fr": "fr_FR", "it": "it_IT", "ru": "ru_RU"][actual] ?? "en_US")
    }
}

// el texto en el idioma elegido. "{}" se cambia, en orden, por cada valor que le pases
func T(_ s: String, _ v: Any...) -> String {
    var r = s
    if Idioma.actual != "es", let x = Idioma.tabla[s]?[Idioma.actual], !x.isEmpty { r = x }
    for a in v {
        guard let rg = r.range(of: "{}") else { break }
        r.replaceSubrange(rg, with: "\(a)")
    }
    return r
}
