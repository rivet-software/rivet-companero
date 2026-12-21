// rivet compañero · firma (Mac)
// Al abrir, la app revisa sus propios archivos contra la firma de rivet (Contents/PkgInfo, la pone firma/firmar.py).
// Si alguien los cambió, o la copia no salió de la página oficial, lo dice antes de pedir cualquier permiso.
// Quien cambie el código también podría quitar esta revisión: para comprobar desde afuera están SHA256SUMS.txt y
// "gh attestation verify" (ver README).
import CryptoKit
import Foundation

enum Firma {
    static let X = "8312c9fe8e90b63dbe4b4734f29761804df2179373e47bd35cf80a897eae952a"
    static let Y = "9b1b9d7d3c92f777c0e073b39d3199319a8523f6bc77260a6f173da2e13b990a"
    static let PRUEBA_FIRMA = "fWarpdG40l0zMPokc1uHxkXd4mKl+jzEtUDG4TZspdL5V4WeH+6/tFqi9MCR0k6DhOfBiifG/XKm06Lm2pVzJQ=="
    static let PAGINA = "https://github.com/rivet-software/rivet-companero/releases/latest"

    static func hex(_ s: String) -> Data {
        var d = Data(); var i = s.startIndex
        while i < s.endIndex { let j = s.index(i, offsetBy: 2); d.append(UInt8(s[i..<j], radix: 16)!); i = j }
        return d
    }
    static func vale(_ mensaje: Data, _ firma: String) -> Bool {
        guard let b = Data(base64Encoded: firma.trimmingCharacters(in: .whitespacesAndNewlines)), b.count == 64,
              let k = try? P256.Signing.PublicKey(rawRepresentation: hex(X) + hex(Y)),
              let f = try? P256.Signing.ECDSASignature(rawRepresentation: b) else { return false }
        return k.isValidSignature(f, for: mensaje)
    }
    // que la cuenta misma funcione (la usan las pruebas)
    static var funciona: Bool { vale(Data("rivet:prueba\n".utf8), PRUEBA_FIRMA) && !vale(Data("rivet:otra\n".utf8), PRUEBA_FIRMA) }

    static let oficial: Bool = {
        let base = Bundle.main.bundleURL.resolvingSymlinksInPath().appendingPathComponent("Contents")
        guard let firma = try? String(contentsOf: base.appendingPathComponent("PkgInfo"), encoding: .utf8),
              let e = FileManager.default.enumerator(atPath: base.path) else { return false }
        var lineas: [(String, String)] = []
        for case let r as String in e {
            var dir: ObjCBool = false
            let u = base.appendingPathComponent(r)
            guard FileManager.default.fileExists(atPath: u.path, isDirectory: &dir), !dir.boolValue else { continue }
            if r == "PkgInfo" || u.lastPathComponent == ".DS_Store" || u.lastPathComponent.hasPrefix("._") { continue }
            guard let d = try? Data(contentsOf: u) else { return false }
            lineas.append((r, SHA256.hash(data: d).map { String(format: "%02x", $0) }.joined()))
        }
        lineas.sort { Array($0.0.utf8).lexicographicallyPrecedes(Array($1.0.utf8)) }
        return vale(Data(("rivet:mac\n" + lineas.map { "\($0.1)  \($0.0)\n" }.joined()).utf8), firma)
    }()
}
