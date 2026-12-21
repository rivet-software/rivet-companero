// rivet compañero · firma (Windows)
// Al abrir, el .exe revisa sus propios bytes contra la firma de rivet que trae pegada al final (la pone firma/firmar.py).
// Si alguien lo cambió, o no salió de la página oficial, lo dice antes de pedir cualquier permiso.
// Quien cambie el código también podría quitar esta revisión: para comprobar desde afuera están SHA256SUMS.txt y
// "gh attestation verify" (ver README).
using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

static class Firma
{
    const string X = "8312c9fe8e90b63dbe4b4734f29761804df2179373e47bd35cf80a897eae952a";
    const string Y = "9b1b9d7d3c92f777c0e073b39d3199319a8523f6bc77260a6f173da2e13b990a";
    const string PRUEBA_FIRMA = "fWarpdG40l0zMPokc1uHxkXd4mKl+jzEtUDG4TZspdL5V4WeH+6/tFqi9MCR0k6DhOfBiifG/XKm06Lm2pVzJQ==";
    public const string PAGINA = "https://github.com/rivet-software/rivet-companero/releases/latest";
    const string MARCA = "\nRIVET-FIRMA-1:"; // y luego 88 letras en base64

    static byte[] Hex(string s) { return Enumerable.Range(0, s.Length / 2).Select(i => Convert.ToByte(s.Substring(i * 2, 2), 16)).ToArray(); }

    static bool Vale(byte[] mensaje, string firma)
    {
        try
        {
            byte[] b = Convert.FromBase64String(firma);
            if (b.Length != 64) return false;
            byte[] blob = new byte[] { 0x45, 0x43, 0x53, 0x31, 32, 0, 0, 0 }.Concat(Hex(X)).Concat(Hex(Y)).ToArray(); // "ECS1": P-256 pública
            using (var k = CngKey.Import(blob, CngKeyBlobFormat.EccPublicBlob))
            using (var e = new ECDsaCng(k))
            using (var h = SHA256.Create())
                return e.VerifyHash(h.ComputeHash(mensaje), b);
        }
        catch { return false; }
    }

    // que la cuenta misma funcione (la usan las pruebas)
    public static bool Funciona()
    {
        return Vale(Encoding.ASCII.GetBytes("rivet:prueba\n"), PRUEBA_FIRMA) && !Vale(Encoding.ASCII.GetBytes("rivet:otra\n"), PRUEBA_FIRMA);
    }

    static bool? _oficial;
    public static bool Oficial { get { if (_oficial == null) _oficial = Revisar(); return _oficial.Value; } }

    static bool Revisar()
    {
        try
        {
            byte[] b;
            using (var f = new FileStream(System.Reflection.Assembly.GetExecutingAssembly().Location, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            using (var m = new MemoryStream()) { f.CopyTo(m); b = m.ToArray(); }
            int corte = b.Length - 88 - MARCA.Length;
            if (corte <= 0 || Encoding.ASCII.GetString(b, corte, MARCA.Length) != MARCA) return false;
            byte[] mensaje = Encoding.ASCII.GetBytes("rivet:windows\n").Concat(b.Take(corte)).ToArray();
            return Vale(mensaje, Encoding.ASCII.GetString(b, b.Length - 88, 88));
        }
        catch { return false; }
    }
}
