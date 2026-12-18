// rivet compañero · ventana "Trabajos": los apartados Rigs y Recetas (Tomas vive en recuperar.swift)
//   · Rigs: los de tu biblioteca de rivet (.rbxm) y los .blend de los rigs que trabajas en Blender
//   · Recetas: tus recetas y las que te mandan (.receta), con su autor. Aquí se importan y se exportan
// Nada se borra de verdad: todo se va a la Papelera de la Mac.
import AppKit
import SwiftUI

enum Parte: String, CaseIterable {
    case tomas, rigs, recetas
    var titulo: String { self == .tomas ? T("Tomas") : (self == .rigs ? T("Rigs") : T("Recetas")) }
    var icono: String { self == .tomas ? "film.stack" : (self == .rigs ? "figure.stand" : "wand.and.stars") }
    var ayuda: String {
        switch self {
        case .tomas: return T("Elige una toma para ver sus versiones")
        case .rigs: return T("Tu biblioteca y tus rigs de Blender")
        case .recetas: return T("Tus recetas y las que te compartan")
        }
    }
}

// lo que rivet dice que hay ahora en tu lugar: respaldos/<lugar>/.studio.json {tomas:[…], rigs:[…]}
enum EnStudio {
    static func archivo(_ lugar: String) -> URL { RESPALDOS.appendingPathComponent(lugar).appendingPathComponent(".studio.json") }
    static func anotar(_ lugar: String, _ d: [String: Any]) throws {
        var j: [String: Any] = ["cuando": Date().timeIntervalSince1970]
        for k in ["tomas", "rigs"] {
            // los nombres se guardan como se llaman sus carpetas
            if let xs = d[k] as? [Any] { j[k] = xs.prefix(5000).compactMap { ($0 as? String).map { limpio($0) } } }
        }
        try fm.createDirectory(at: RESPALDOS.appendingPathComponent(lugar), withIntermediateDirectories: true)
        try JSONSerialization.data(withJSONObject: j).write(to: archivo(lugar), options: .atomic)
    }
    // nil = rivet todavía no lo dice (no se sabe): entonces nada se aparta
    static func leer(_ lugar: String, _ que: String) -> [String]? {
        guard let d = try? Data(contentsOf: archivo(lugar)), let j = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] else { return nil }
        return j[que] as? [String]
    }
}

// un rig o una receta
struct Cosa: Identifiable {
    let id: String
    let parte: Parte
    let seccion: String
    let nombre: String
    let sub: String
    let descripcion: String
    let datos: [(String, String)]
    let archivo: URL
    var acompanan: [URL] = [] // se van con él a la Papelera (el .json del rig, el .blend1)
    var esBlend = false
    var enStudio = true
}

enum BuscarCosas {
    static func leerJson(_ u: URL) -> [String: Any]? {
        guard let d = try? Data(contentsOf: u), d.count < 2 * 1024 * 1024 else { return nil }
        return (try? JSONSerialization.jsonObject(with: d)) as? [String: Any]
    }
    static func peso(_ u: URL) -> String {
        ByteCountFormatter.string(fromByteCount: ((try? fm.attributesOfItem(atPath: u.path))?[.size] as? Int64) ?? 0, countStyle: .file)
    }
    static func piezas(_ n: Int) -> String { n == 1 ? T("1 pieza") : T("{} piezas", n) }

    static func rigs() -> [Cosa] {
        var out: [Cosa] = []
        for x in Buscar.archivos(BIBLIOTECA, ".rbxm").sorted() {
            let u = BIBLIOTECA.appendingPathComponent(x), n = String(x.dropLast(5))
            let meta = BIBLIOTECA.appendingPathComponent(n + ".json")
            let info = leerJson(meta)?["info"] as? [String: Any]
            var datos = [(T("Guardado"), Texto.hace(Buscar.mod(u)))]
            if let p = info?["piezas"] as? Int { datos.append((T("Piezas"), "\(p)")) }
            datos.append((T("Tamaño"), peso(u)))
            out.append(Cosa(id: u.path, parte: .rigs, seccion: T("Tu biblioteca"), nombre: n, sub: (info?["piezas"] as? Int).map { piezas($0) } ?? Texto.hace(Buscar.mod(u)),
                            descripcion: T("Está en tu biblioteca: lo puedes poner en cualquier juego desde rivet (Rigs › Tus rigs)."), datos: datos, archivo: u, acompanan: [meta]))
        }
        for lugar in Buscar.dirs(BLENDERS) where lugar != "copias" && lugar != "papelera" {
            let c = BLENDERS.appendingPathComponent(lugar).appendingPathComponent("rigs")
            let vivos = EnStudio.leer(lugar, "rigs").map { Set($0) }
            for x in Buscar.archivos(c, ".blend").sorted() {
                let u = c.appendingPathComponent(x), n = String(x.dropLast(6))
                let nl = Buscar.nombreLugar(lugar)
                out.append(Cosa(id: u.path, parte: .rigs, seccion: T("En Blender") + " · " + nl, nombre: n, sub: Texto.hace(Buscar.mod(u)),
                                descripcion: T("El archivo de Blender de este rig. Se conecta solo con el taller de rivet cuando los dos están abiertos."),
                                datos: [(T("Guardado"), Texto.hace(Buscar.mod(u))), (T("Juego"), nl), (T("Tamaño"), peso(u))],
                                archivo: u, acompanan: [c.appendingPathComponent(x + "1")], esBlend: true, enStudio: vivos?.contains(n) ?? true))
            }
        }
        return out
    }

    static func recetas() -> [Cosa] {
        Buscar.archivos(RECETAS, ".receta").sorted().compactMap { x in
            let u = RECETAS.appendingPathComponent(x), n = String(x.dropLast(7))
            guard let r = leerJson(u) else { return nil }
            func texto(_ k: String) -> String { String((r[k] as? String ?? "").prefix(400)) }
            let autor = String(((r["autor"] as? [String: Any])?["nombre"] as? String ?? "").prefix(60))
            var datos: [(String, String)] = []
            if !autor.isEmpty { datos.append((T("Autor"), autor)) }
            let basada = ((r["basadaEn"] as? [Any]) ?? []).compactMap { b -> String? in
                guard let b = b as? [String: Any] else { return b as? String }
                let a = ((b["autor"] as? [String: Any])?["nombre"] as? String) ?? (b["nombre"] as? String)
                let t = b["titulo"] as? String
                return t != nil && a != nil ? "\(t!) (\(a!))" : (t ?? a)
            }
            if !basada.isEmpty { datos.append((T("Basada en"), basada.prefix(5).map { String($0.prefix(80)) }.joined(separator: " · "))) }
            if let p = r["piezas"] as? Int { datos.append((T("Piezas"), "\(p)")) }
            if let v = r["version"] as? Int { datos.append((T("Versión"), "\(v)")) }
            datos.append((T("Guardado"), Texto.hace(Buscar.mod(u))))
            let t = texto("titulo")
            return Cosa(id: u.path, parte: .recetas, seccion: T("Tu biblioteca"), nombre: t.isEmpty ? n : t, sub: autor.isEmpty ? Texto.hace(Buscar.mod(u)) : T("de {}", autor),
                        descripcion: texto("descripcion"), datos: datos, archivo: u)
        }
    }
}

extension Modelo {
    var cosa: Cosa? { cosas.first { $0.id == cosaElegida } }

    func ir(_ p: Parte) {
        guard p != parte else { return }
        parte = p
        listo = nil; confirmar = nil; borrar = nil; tirarCosa = nil; tirarTomas = nil
        cosaElegida = nil
        verIdas = false
        cargarCosas()
    }
    func cargarCosas() {
        cosas = parte == .rigs ? BuscarCosas.rigs() : (parte == .recetas ? BuscarCosas.recetas() : [])
        if cosa == nil { cosaElegida = (cosas.first { $0.enStudio } ?? cosas.first)?.id }
    }

    // a la Papelera de la Mac (de ahí se puede devolver)
    func tirar(_ c: Cosa) {
        tirarCosa = nil
        do {
            try fm.trashItem(at: c.archivo, resultingItemURL: nil)
            for u in c.acompanan where fm.fileExists(atPath: u.path) { try fm.trashItem(at: u, resultingItemURL: nil) }
            listo = (T("Listo: se fue a la Papelera"), T("«{}» está en la Papelera de tu Mac. Si te equivocaste, sácalo de ahí con «Devolver».", c.nombre), true)
        } catch {
            listo = (T("No se pudo"), T("No pude mandarlo a la Papelera:") + " \(error.localizedDescription)", false)
        }
        cargar()
    }
    // una toma que ya no está en Studio, con todas sus copias
    func tirar(_ ts: [TomaR]) {
        tirarTomas = nil
        var fallo: String?, n = 0
        for t in ts where !t.enStudio {
            let bl = RESPALDOS.appendingPathComponent(t.lugar)
            var us = Buscar.dirs(bl).filter { Buscar.base($0).0 == t.nombre }.map { bl.appendingPathComponent($0) }
            us += t.versiones.filter { $0.fuente == .blender }.map(\.archivo)
            do {
                for u in us where fm.fileExists(atPath: u.path) { try fm.trashItem(at: u, resultingItemURL: nil) }
                n += 1
            } catch { fallo = error.localizedDescription }
        }
        if let f = fallo { listo = (T("No se pudo"), T("No pude mandarlo a la Papelera:") + " \(f)", false) }
        else { listo = (T("Listo: se fue a la Papelera"), n == 1 ? T("«{}» está en la Papelera de tu Mac. Si te equivocaste, sácalo de ahí con «Devolver».", ts[0].nombre)
                                                                  : T("{} tomas están en la Papelera de tu Mac. Si te equivocaste, sácalas de ahí con «Devolver».", n), true) }
        cargar()
    }

    // importar: una receta que te mandaron se copia a tu carpeta (solo si de verdad es una receta)
    func importarRecetas(_ us: [URL]) {
        var buenas = 0, ultima: URL?
        for u in us {
            guard let r = BuscarCosas.leerJson(u), r["rivetReceta"] is NSNumber, r["cadenas"] is [Any], let datos = try? Data(contentsOf: u) else { continue }
            let base = limpio(u.deletingPathExtension().lastPathComponent)
            var dest = RECETAS.appendingPathComponent(base + ".receta"), k = 2
            while fm.fileExists(atPath: dest.path) { dest = RECETAS.appendingPathComponent("\(base) \(k).receta"); k += 1 }
            try? fm.createDirectory(at: RECETAS, withIntermediateDirectories: true)
            if (try? datos.write(to: dest, options: .atomic)) != nil { buenas += 1; ultima = dest }
        }
        cargar()
        if let x = ultima { cosaElegida = x.path }
        if buenas == us.count { listo = (T("Listo: receta importada"), T("Ya sale en rivet: en el taller, paso Controles, «Mi biblioteca»."), true) }
        else { listo = (T("No se pudo importar"), buenas > 0 ? T("Algunos archivos no son recetas de rivet. Las demás sí quedaron.") : T("Ese archivo no es una receta de rivet."), false) }
    }
    func elegirRecetas() {
        let p = NSOpenPanel()
        p.allowsMultipleSelection = true
        p.canChooseDirectories = false
        p.message = T("Elige las recetas que te mandaron (.receta)")
        p.prompt = T("Importar")
        if p.runModal() == .OK, !p.urls.isEmpty { importarRecetas(p.urls) }
    }
    func exportar(_ c: Cosa) {
        let p = NSSavePanel()
        p.nameFieldStringValue = limpio(c.nombre) + "." + c.archivo.pathExtension // como se llama ahora, aunque el archivo tenga el nombre de antes
        p.canCreateDirectories = true
        guard p.runModal() == .OK, let dest = p.url, dest.path != c.archivo.path else { return }
        do {
            try Data(contentsOf: c.archivo).write(to: dest, options: .atomic)
            listo = (T("Listo: exportado"), T("Guardé una copia donde elegiste. Ya la puedes mandar."), true)
        } catch { listo = (T("No se pudo"), error.localizedDescription, false) }
    }
}

// ---------------------------------------------------------------- lo que se ve
struct Pestanas: View {
    @ObservedObject var m: Modelo
    var body: some View {
        HStack(spacing: 3) {
            ForEach(Parte.allCases, id: \.self) { p in
                Text(p.titulo).font(.system(size: 12, weight: .semibold)).lineLimit(1).minimumScaleFactor(0.75)
                    .foregroundColor(p == m.parte ? .tintaAmbar : .texto)
                    .frame(maxWidth: .infinity).padding(.vertical, 5).padding(.horizontal, 2)
                    .background(RoundedRectangle(cornerRadius: 6).fill(p == m.parte ? Color.ambar : Color.clear))
                    .contentShape(Rectangle())
                    .onTapGesture { m.ir(p) }
            }
        }
        .padding(3)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.texto.opacity(0.07)))
    }
}

struct CabezaIdas: View {
    let titulo: String
    let n: Int
    @Binding var abierta: Bool
    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: abierta ? "chevron.down" : "chevron.right").font(.system(size: 9, weight: .bold)).frame(width: 10)
            Text("\(titulo) (\(n))").font(.system(size: 11, weight: .semibold)).lineLimit(1)
            Spacer(minLength: 0)
        }
        .foregroundColor(.suave).padding(.horizontal, 10).padding(.top, 14).padding(.bottom, 6)
        .contentShape(Rectangle())
        .onTapGesture { abierta.toggle() }
    }
}

struct ListaCosas: View {
    @ObservedObject var m: Modelo
    var body: some View {
        if m.parte == .recetas {
            Button { m.elegirRecetas() } label: { Text(T("Importar una receta…")).frame(maxWidth: .infinity) }
                .buttonStyle(EstiloBoton()).padding(.horizontal, 8).padding(.vertical, 4)
        }
        let hay = m.cosas.filter(\.enStudio), idas = m.cosas.filter { !$0.enStudio }
        ForEach(secciones(hay), id: \.self) { s in
            Text(s.uppercased()).font(.system(size: 10, weight: .semibold)).foregroundColor(.suave).lineLimit(1)
                .padding(.horizontal, 10).padding(.top, 10).padding(.bottom, 2)
            ForEach(hay.filter { $0.seccion == s }) { c in fila(c) }
        }
        if !idas.isEmpty {
            CabezaIdas(titulo: T("Ya no están en Studio"), n: idas.count, abierta: $m.verIdas)
            if m.verIdas { ForEach(idas) { c in fila(c) } }
        }
    }
    func secciones(_ cs: [Cosa]) -> [String] {
        var out: [String] = []
        for c in cs where !out.contains(c.seccion) { out.append(c.seccion) }
        return out
    }
    func fila(_ c: Cosa) -> some View {
        let sel = c.id == m.cosaElegida
        return HStack(spacing: 10) {
            Image(systemName: c.esBlend ? "cube.transparent" : c.parte.icono).font(.system(size: 14)).foregroundColor(sel ? .ambar : .suave).frame(width: 18)
            VStack(alignment: .leading, spacing: 2) {
                Text(c.nombre).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                Text(c.sub).font(.system(size: 11)).foregroundColor(.suave).lineLimit(1)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: 8).fill(sel ? Color.tarjetaHover : Color.clear))
        .contentShape(Rectangle())
        .onTapGesture { m.cosaElegida = c.id; m.listo = nil }
    }
}

struct DetalleCosa: View {
    @ObservedObject var m: Modelo
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let c = m.cosa {
                VStack(alignment: .leading, spacing: 4) {
                    Text(c.nombre).font(.system(size: 20, weight: .bold)).lineLimit(2)
                    Text(c.enStudio ? c.seccion : T("Este rig ya no está en Studio")).font(.system(size: 12)).foregroundColor(.suave).lineLimit(1)
                }
                .padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 10)
                avisoListo
                Desplazable {
                    VStack(alignment: .leading, spacing: 14) {
                        if !c.descripcion.isEmpty { Text(c.descripcion).font(.system(size: 13)).fixedSize(horizontal: false, vertical: true) }
                        VStack(alignment: .leading, spacing: 8) {
                            ForEach(Array(c.datos.enumerated()), id: \.offset) { _, d in
                                HStack(alignment: .top, spacing: 10) {
                                    Text(d.0).font(.system(size: 12)).foregroundColor(.suave).frame(width: 110, alignment: .leading)
                                    Text(d.1).font(.system(size: 12, weight: .medium)).fixedSize(horizontal: false, vertical: true)
                                    Spacer(minLength: 0)
                                }
                            }
                        }
                        .padding(14).background(RoundedRectangle(cornerRadius: 10).fill(Color.tarjeta))
                        HStack(spacing: 8) {
                            if c.esBlend { Button(T("Abrir en Blender")) { NSWorkspace.shared.open(c.archivo) }.buttonStyle(EstiloBoton(principal: true)) }
                            else { Button(T("Exportar…")) { m.exportar(c) }.buttonStyle(EstiloBoton(principal: true)) }
                            Button(T("Ver en Finder")) { NSWorkspace.shared.activateFileViewerSelecting([c.archivo]) }.buttonStyle(EstiloBoton())
                            Button { m.listo = nil; m.tirarCosa = c } label: { Image(systemName: "trash").font(.system(size: 12)) }
                                .buttonStyle(EstiloBoton()).help(T("Mandar a la Papelera"))
                        }
                        if c.parte == .recetas {
                            Text(T("Para compartirla, expórtala y manda el archivo. Para copiarla, editarla o cambiarle el nombre, ábrela en el taller de rivet (paso Controles, «Mi biblioteca»)."))
                                .font(.system(size: 11)).foregroundColor(.suave).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 22).padding(.top, 4).padding(.bottom, 18)
                }
            } else {
                avisoListo.padding(.top, 18)
                VStack(spacing: 10) {
                    Image(systemName: m.parte.icono).font(.system(size: 34)).foregroundColor(.suave)
                    Text(m.parte == .rigs ? T("Todavía no tienes rigs guardados") : T("Todavía no tienes recetas")).font(.system(size: 15, weight: .semibold))
                    Text(m.parte == .rigs ? T("Guarda un rig en tu biblioteca desde rivet, o trabájalo en Blender, y aparece aquí.")
                                          : T("Guarda una desde el taller de rivet o importa la que te mandaron."))
                        .font(.system(size: 12)).foregroundColor(.suave).multilineTextAlignment(.center)
                }
                .padding(.horizontal, 30).frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
    }
    @ViewBuilder var avisoListo: some View { if let l = m.listo { VistaRecuperar(m: m).aviso(l) } }
}

// "¿a la Papelera?" para rigs, recetas y tomas que ya no están
struct ConfirmarTirar: View {
    @ObservedObject var m: Modelo
    var body: some View {
        if let c = m.tirarCosa {
            caja(T("¿Mandar «{}» a la Papelera?", c.nombre),
                 c.esBlend ? T("Se va a la Papelera de tu Mac; mientras no la vacíes, lo puedes devolver. Si lo tienes abierto en Blender, ciérralo antes. El rig de Studio no se toca.")
                           : T("Se va a la Papelera de tu Mac; mientras no la vacíes, lo puedes devolver. Lo que ya pusiste en tus juegos no cambia.")) { m.tirar(c) }
        } else if let ts = m.tirarTomas {
            caja(ts.count == 1 ? T("¿Mandar «{}» a la Papelera?", ts[0].nombre) : T("¿Mandar {} tomas a la Papelera?", ts.count),
                 T("Se van con todas sus copias y rescates, y también sus .blend. Mientras no vacíes la Papelera de tu Mac, las puedes devolver.")) { m.tirar(ts) }
        }
    }
    func caja(_ titulo: String, _ texto: String, _ si: @escaping () -> Void) -> some View {
        ZStack {
            Color.black.opacity(0.45).onTapGesture { cerrar() }
            VStack(alignment: .leading, spacing: 12) {
                Text(titulo).font(.system(size: 15, weight: .bold)).fixedSize(horizontal: false, vertical: true)
                Text(texto).font(.system(size: 12)).fixedSize(horizontal: false, vertical: true)
                HStack {
                    Spacer()
                    Button(T("Cancelar")) { cerrar() }.buttonStyle(EstiloBoton())
                    Button(T("A la Papelera")) { si() }.buttonStyle(EstiloBoton(principal: true))
                }
                .padding(.top, 4)
            }
            .padding(20).frame(width: 430).foregroundColor(.texto)
            .background(RoundedRectangle(cornerRadius: 14).fill(Color.panelR))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(Color.raya, lineWidth: 0.5))
            .shadow(color: .black.opacity(0.25), radius: 18, y: 6)
        }
    }
    func cerrar() { m.tirarCosa = nil; m.tirarTomas = nil }
}

// pruebas: RIVET_FOTO_COSA=importar:<archivo> | preguntar:<nombre> | elegir:<nombre> | idas
func probarCosa(_ m: Modelo, _ c: String) {
    let p = c.split(separator: ":", maxSplits: 1).map(String.init), v = p.count > 1 ? p[1] : ""
    let x = m.cosas.first { $0.nombre == v }
    switch p[0] {
    case "importar": m.importarRecetas([URL(fileURLWithPath: v)])
    case "preguntar": m.tirarCosa = x
    case "elegir": m.cosaElegida = x?.id
    case "idas": m.tirarTomas = m.tomas.filter { !$0.enStudio }
    default: break
    }
    print("cosas=\(m.cosas.count) idas=\(m.tomas.filter { !$0.enStudio }.map(\.nombre)) listo=\(m.listo?.titulo ?? "nada")")
}
