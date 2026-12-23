// rivet compañero (Windows)
// Una app chiquita que vive como iconito junto al reloj. Deja que rivet (el plugin de Roblox Studio)
// guarde respaldos y archivos en Documentos\rivet. Un plugin de Roblox no puede escribir en tu disco; esto sí.
//
// Seguridad (lo mismo que promete rivet):
//   · Solo escucha en 127.0.0.1 (tu propia compu). Nadie de internet ni de tu red puede entrar.
//   · Solo hace caso a quien tenga tu código de emparejamiento.
//   · Rechaza a las páginas web (navegadores) aunque traigan el código.
//   · Solo lee y escribe dentro de Documentos\rivet. No corre comandos ni abre nada que le pidan.
//
// Escrito para el compilador que ya trae Windows (.NET Framework 4, C# 5): no hace falta instalar nada.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

// el nombre que enseña Windows (Administrador de tareas, propiedades del archivo)
[assembly: System.Reflection.AssemblyTitle("rivet companion")]
[assembly: System.Reflection.AssemblyProduct("rivet companion")]

static partial class Companero
{
    // la versión publicada (la de la página oficial): rivet la compara con la más nueva para avisarte si hay una nueva
    const string LANZAMIENTO = "1.4";
    const string VERSION = "7"; // 4: ventana Recuperar trabajo y /pedido · 5: /biblioteca · 6: /recetas · 7: ventana Trabajos y /studio
    const int PUERTO = 34873;
    const int MAX_CUERPO = 64 * 1024 * 1024;
    // cada tipo de respaldo vive en su propia subcarpeta de la toma, y guarda su propia cantidad
    static readonly string[] TIPO_CLAVE = { "guardado", "automatica", "critica" };
    static readonly string[] TIPO_CARPETA = { "Guardados", "Automáticos", "Críticos" };
    static readonly int[] TIPO_CUANTOS = { 30, 10, 10 }; // tuyos · cada pocos minutos (se reemplazan) · sobrecarga, congelón, cerrar sin guardar
    static int TipoIndice(string clave)
    {
        int i = clave == null ? -1 : Array.IndexOf(TIPO_CLAVE, clave);
        return i < 0 ? 0 : i;
    }
    // los respaldos de antes vivían sueltos en la carpeta de la toma, a veces con el tipo al final del nombre
    static int TipoViejo(string n)
    {
        for (int i = 0; i < TIPO_CLAVE.Length; i++) if (n.EndsWith(" " + TIPO_CLAVE[i] + ".json", StringComparison.Ordinal)) return i;
        return 0;
    }
    // mueve los respaldos sueltos de antes a su subcarpeta
    static void Acomodar(string carpeta)
    {
        foreach (var f in Directory.GetFiles(carpeta, "*.json"))
        {
            try
            {
                string x = Path.GetFileName(f);
                string sub = Path.Combine(carpeta, TIPO_CARPETA[TipoViejo(x)]);
                Directory.CreateDirectory(sub);
                string destino = Path.Combine(sub, (x.Length > 23 ? x.Substring(0, 23) : Path.GetFileNameWithoutExtension(x)) + ".json");
                if (!File.Exists(destino)) File.Move(f, destino);
            }
            catch { }
        }
    }

    static string CARPETA, RESPALDOS, EXPORTADOS, BIBLIOTECA, RECETAS, AJUSTES;
    static string CODIGO;
    static bool PRUEBA;

    static string ultimo = "todavía no";
    static int hoy = 0;
    static Action alCambiar;

    static JavaScriptSerializer Json()
    {
        var j = new JavaScriptSerializer();
        j.MaxJsonLength = int.MaxValue;
        j.RecursionLimit = 512;
        return j;
    }

    // ------------------------------------------------------------ utilidades
    static readonly Regex NoPermitido = new Regex(@"[^\w\- .()]");
    static readonly string[] Reservados = { "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9" };

    static string Limpio(object o, int maximo = 80)
    {
        string s = o as string ?? "";
        string n = NoPermitido.Replace(s, "_").Replace("..", "_").Trim(' ', '.');
        if (n.Length == 0) n = "sin_nombre";
        if (n.Length > maximo) n = n.Substring(0, maximo).Trim(' ', '.');
        string raiz = n.Split('.')[0].Trim().ToUpperInvariant();
        if (Reservados.Contains(raiz)) n = "_" + n;
        return n;
    }

    // una ruta de respaldo que manda rivet: exactamente "lugar/toma/<subcarpeta de tipo>/archivo.json", cada parte ya limpia
    static string RutaSegura(object o)
    {
        string ruta = o as string;
        if (ruta == null) return null;
        string[] partes = ruta.Split('/');
        if (partes.Length != 4) return null;
        foreach (var p in partes)
            if (p.Length == 0 || p.Contains("..") || p != Limpio(p, 200)) return null;
        if (Array.IndexOf(TIPO_CARPETA, partes[2]) < 0 || !partes[3].EndsWith(".json", StringComparison.Ordinal)) return null;
        return Path.Combine(Path.Combine(RESPALDOS, partes[0], partes[1]), partes[2], partes[3]);
    }

    static string CargarCodigo()
    {
        Directory.CreateDirectory(CARPETA);
        try
        {
            var d = Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(AJUSTES));
            var c = d["codigo"] as string;
            if (c != null && c.Length == 6) return c;
        }
        catch { }
        var b = new byte[4];
        using (var r = RandomNumberGenerator.Create()) r.GetBytes(b);
        string nuevo = (BitConverter.ToUInt32(b, 0) % 1000000).ToString("D6");
        File.WriteAllText(AJUSTES, Json().Serialize(new Dictionary<string, object> { { "codigo", nuevo } }));
        return nuevo;
    }

    static bool IgualesSeguro(string a, string b)
    {
        if (a == null || b == null || a.Length != b.Length) return false;
        int r = 0;
        for (int i = 0; i < a.Length; i++) r |= a[i] ^ b[i];
        return r == 0;
    }

    // escribir completo o nada
    static void EscribirSeguro(string ruta, byte[] datos)
    {
        string tmp = ruta + ".tmp" + Guid.NewGuid().ToString("N").Substring(0, 8);
        File.WriteAllBytes(tmp, datos);
        if (File.Exists(ruta)) File.Replace(tmp, ruta, null);
        else File.Move(tmp, ruta);
    }

    static void Anotar()
    {
        ultimo = DateTime.Now.ToString("HH:mm");
        hoy++;
        var a = alCambiar;
        if (a != null) a();
    }

    // ------------------------------------------------------------ HTTP mínimo (solo lo que rivet usa)
    class Peticion
    {
        public string Metodo = "", Ruta = "";
        public Dictionary<string, string> Cabeceras = new Dictionary<string, string>(); // en minúsculas
        public byte[] Cuerpo = new byte[0];
    }

    static void Responder(Stream s, int codigo, Dictionary<string, object> datos)
    {
        byte[] cuerpo = Encoding.UTF8.GetBytes(Json().Serialize(datos));
        string texto = codigo == 200 ? "OK" : codigo == 403 ? "Forbidden" : codigo == 404 ? "Not Found" : "Error";
        string h = "HTTP/1.1 " + codigo + " " + texto + "\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: " + cuerpo.Length + "\r\nConnection: close\r\n\r\n";
        byte[] cab = Encoding.ASCII.GetBytes(h);
        s.Write(cab, 0, cab.Length);
        s.Write(cuerpo, 0, cuerpo.Length);
        s.Flush();
    }

    static Dictionary<string, object> R(params object[] kv)
    {
        var d = new Dictionary<string, object>();
        for (int i = 0; i + 1 < kv.Length; i += 2) d[(string)kv[i]] = kv[i + 1];
        return d;
    }

    static string Permitido(Peticion p)
    {
        string host;
        p.Cabeceras.TryGetValue("host", out host);
        host = (host ?? "").ToLowerInvariant();
        if (host != "127.0.0.1:" + PUERTO && host != "localhost:" + PUERTO) return "host";
        if (p.Cabeceras.ContainsKey("origin") || p.Cabeceras.ContainsKey("sec-fetch-mode") || p.Cabeceras.ContainsKey("sec-fetch-site")) return "navegador";
        string cod;
        if (!p.Cabeceras.TryGetValue("x-rivet-codigo", out cod) || cod == null) return "codigo";
        // códigos malos: los primeros 5 pasan; después cada uno hace esperar el doble (1 s, 2 s… hasta 1 minuto)
        lock (candado)
        {
            if (DateTime.UtcNow < esperarHasta) return "espera";
            if (!IgualesSeguro(cod, CODIGO))
            {
                codigosMalos++;
                if (codigosMalos >= 5) esperarHasta = DateTime.UtcNow.AddSeconds(Math.Min(Math.Pow(2, codigosMalos - 5), 60));
                return "codigo";
            }
            codigosMalos = 0;
        }
        return null;
    }
    static readonly object candado = new object();
    static int codigosMalos = 0;
    static DateTime esperarHasta = DateTime.MinValue;

    static void Atender(Peticion p, Stream s)
    {
        if (p.Metodo == "OPTIONS") { Responder(s, 403, R("ok", false)); return; }
        string por = Permitido(p);
        if (por != null) { Responder(s, 403, R("ok", false, "error", por)); return; }
        if (p.Metodo == "GET")
        {
            if (p.Ruta == "/hola") Responder(s, 200, R("ok", true, "nombre", "rivet-companero", "version", VERSION, "lanzamiento", LANZAMIENTO, "carpeta", CARPETA, "app", "windows", "oficial", Firma.Oficial, "funciones", new object[] { "biblioteca", "recetas", "studio" }));
            else Responder(s, 404, R("ok", false, "error", "no existe"));
            return;
        }
        Dictionary<string, object> d = null;
        if (p.Metodo == "POST")
        {
            try { d = Json().Deserialize<Dictionary<string, object>>(Encoding.UTF8.GetString(p.Cuerpo)); } catch { }
        }
        if (d == null) { Responder(s, 400, R("ok", false, "error", "datos")); return; }
        Func<string, object> v = k => d.ContainsKey(k) ? d[k] : null;
        try
        {
            switch (p.Ruta)
            {
                case "/respaldo":
                    {
                        string lugar = Limpio(v("lugar") ?? "lugar"), toma = Limpio(v("toma") ?? "toma");
                        int ti = TipoIndice(v("tipo") as string);
                        string base_ = Path.Combine(RESPALDOS, lugar, toma);
                        string carpeta = Path.Combine(base_, TIPO_CARPETA[ti]);
                        Directory.CreateDirectory(carpeta);
                        Acomodar(base_);
                        DateTime ahora = DateTime.Now;
                        string nombre = ahora.ToString("yyyy-MM-dd HH.mm.ss.fff", CultureInfo.InvariantCulture) + ".json";
                        var todo = new Dictionary<string, object>();
                        todo["v"] = 1;
                        todo["tipo"] = TIPO_CLAVE[ti];
                        todo["cuando"] = (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds;
                        foreach (var k in new[] { "lugar", "toma", "motivo", "datos" }) if (d.ContainsKey(k)) todo[k] = d[k];
                        EscribirSeguro(Path.Combine(carpeta, nombre), Encoding.UTF8.GetBytes(Json().Serialize(todo)));
                        var viejos = Directory.GetFiles(carpeta, "*.json").Select(Path.GetFileName).OrderBy(x => x, StringComparer.Ordinal).ToList();
                        for (int i = 0; i < viejos.Count - TIPO_CUANTOS[ti]; i++)
                        {
                            try { File.Delete(Path.Combine(carpeta, viejos[i])); } catch { }
                        }
                        Anotar();
                        Responder(s, 200, R("ok", true, "archivo", lugar + "/" + toma + "/" + TIPO_CARPETA[ti] + "/" + nombre));
                        return;
                    }
                case "/studio":
                    // qué tomas y rigs tiene tu lugar ahora: los que ya no existen salen aparte en Trabajos (solo se anotan nombres)
                    AnotarStudio(Limpio(v("lugar") ?? "lugar"), d);
                    Responder(s, 200, R("ok", true));
                    return;
                case "/lista":
                    {
                        string lugar = Limpio(v("lugar") ?? "lugar");
                        string base_ = Path.Combine(RESPALDOS, lugar);
                        var lista = new List<Dictionary<string, object>>();
                        if (Directory.Exists(base_))
                        {
                            foreach (var cp in Directory.GetDirectories(base_).OrderBy(x => x, StringComparer.Ordinal))
                            {
                                string toma = Path.GetFileName(cp);
                                Acomodar(cp);
                                for (int ti = 0; ti < TIPO_CLAVE.Length; ti++)
                                {
                                    string cs = Path.Combine(cp, TIPO_CARPETA[ti]);
                                    if (!Directory.Exists(cs)) continue;
                                    foreach (var f in Directory.GetFiles(cs, "*.json"))
                                    {
                                        string x = Path.GetFileName(f);
                                        lista.Add(R("ruta", lugar + "/" + toma + "/" + TIPO_CARPETA[ti] + "/" + x, "toma", toma, "fecha", x.Length >= 19 ? x.Substring(0, 19) : x, "tipo", TIPO_CLAVE[ti], "kb", (int)(new FileInfo(f).Length / 1024)));
                                    }
                                }
                            }
                        }
                        var orden = lista.OrderByDescending(r => ((string)r["ruta"]).Substring(((string)r["ruta"]).LastIndexOf('/') + 1), StringComparer.Ordinal).Take(300).Cast<object>().ToList();
                        Responder(s, 200, R("ok", true, "respaldos", orden));
                        return;
                    }
                case "/traer":
                    {
                        string ruta = RutaSegura(v("ruta"));
                        if (ruta == null || !File.Exists(ruta)) { Responder(s, 404, R("ok", false, "error", "no existe")); return; }
                        object j;
                        try { j = Json().DeserializeObject(File.ReadAllText(ruta, Encoding.UTF8)); }
                        catch { Responder(s, 404, R("ok", false, "error", "no existe")); return; }
                        Responder(s, 200, R("ok", true, "respaldo", j));
                        return;
                    }
                case "/blender":
                    {
                        // lo último que guardaste en Blender para una toma (el addon lo deja en respaldos\<lugar>\<toma>\Blender)
                        string cb = Path.Combine(Path.Combine(RESPALDOS, Limpio(v("lugar") ?? "lugar")), Limpio(v("toma") ?? "toma"), "Blender");
                        string[] xs = Directory.Exists(cb) ? Directory.GetFiles(cb, "*.json").Select(f => Path.GetFileName(f)).OrderBy(x => x, StringComparer.Ordinal).ToArray() : new string[0];
                        if (xs.Length == 0) { Responder(s, 200, R("ok", true, "hay", false)); return; }
                        object j;
                        try { j = Json().DeserializeObject(File.ReadAllText(Path.Combine(cb, xs[xs.Length - 1]), Encoding.UTF8)); }
                        catch { Responder(s, 200, R("ok", true, "hay", false)); return; }
                        Responder(s, 200, R("ok", true, "hay", true, "archivo", xs[xs.Length - 1], "blender", j));
                        return;
                    }
                case "/blenderTomas":
                    {
                        // qué tomas de este lugar tienen algo guardado en Blender (rivet ve cuáles no tiene)
                        string bl = Path.Combine(RESPALDOS, Limpio(v("lugar") ?? "lugar"));
                        var lista = new List<object>();
                        if (Directory.Exists(bl))
                        {
                            foreach (string dt in Directory.GetDirectories(bl).OrderBy(x => x, StringComparer.Ordinal))
                            {
                                string cb2 = Path.Combine(dt, "Blender");
                                if (!Directory.Exists(cb2)) continue;
                                string ult = Directory.GetFiles(cb2, "*.json").Select(f => Path.GetFileName(f)).OrderBy(x => x, StringComparer.Ordinal).LastOrDefault();
                                if (ult != null) lista.Add(R("toma", Path.GetFileName(dt), "archivo", ult));
                                if (lista.Count >= 200) break;
                            }
                        }
                        Responder(s, 200, R("ok", true, "tomas", lista));
                        return;
                    }
                case "/pedido":
                    Responder(s, 200, Pedido(v("lugar")));
                    return;
                case "/biblioteca":
                    {
                        // tu biblioteca de modelos ya rigueados: biblioteca/<nombre>.rbxm (+ <nombre>.json con lo que es)
                        Directory.CreateDirectory(BIBLIOTECA);
                        string nombre = Limpio(v("nombre") ?? "modelo", 80);
                        string rbxm = Path.Combine(BIBLIOTECA, nombre + ".rbxm");
                        string meta = Path.Combine(BIBLIOTECA, nombre + ".json");
                        string accion = v("accion") as string ?? "lista";
                        if (accion == "guardar")
                        {
                            byte[] datos = null;
                            try { datos = Convert.FromBase64String(v("rbxm") as string ?? ""); } catch { }
                            if (datos == null || datos.Length == 0) { Responder(s, 400, R("ok", false, "error", "datos")); return; }
                            EscribirSeguro(rbxm, datos);
                            var m = R("v", 1, "nombre", nombre, "cuando", (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds, "info", v("info"));
                            EscribirSeguro(meta, Encoding.UTF8.GetBytes(Json().Serialize(m)));
                            Responder(s, 200, R("ok", true, "nombre", nombre, "ruta", rbxm));
                            return;
                        }
                        if (accion == "traer")
                        {
                            if (!File.Exists(rbxm)) { Responder(s, 404, R("ok", false, "error", "no existe")); return; }
                            Responder(s, 200, R("ok", true, "nombre", nombre, "rbxm", Convert.ToBase64String(File.ReadAllBytes(rbxm))));
                            return;
                        }
                        if (accion == "borrar")
                        {
                            // no se borra: se va a biblioteca/papelera con la fecha
                            string pap = Path.Combine(BIBLIOTECA, "papelera");
                            Directory.CreateDirectory(pap);
                            string sello = DateTime.Now.ToString("yyyy-MM-dd HH.mm.ss");
                            if (File.Exists(rbxm)) File.Move(rbxm, Path.Combine(pap, nombre + " " + sello + ".rbxm"));
                            if (File.Exists(meta)) File.Move(meta, Path.Combine(pap, nombre + " " + sello + ".json"));
                            Responder(s, 200, R("ok", true));
                            return;
                        }
                        var lista = new List<object>();
                        foreach (string f in Directory.GetFiles(BIBLIOTECA, "*.rbxm").OrderBy(x => x, StringComparer.Ordinal))
                        {
                            string n = Path.GetFileNameWithoutExtension(f);
                            var e = R("nombre", n, "kb", (int)(new FileInfo(f).Length / 1024), "cuando", (File.GetLastWriteTimeUtc(f) - new DateTime(1970, 1, 1)).TotalSeconds);
                            try
                            {
                                var j = Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(BIBLIOTECA, n + ".json"), Encoding.UTF8));
                                if (j.ContainsKey("info")) e["info"] = j["info"];
                            }
                            catch { }
                            lista.Add(e);
                            if (lista.Count >= 500) break;
                        }
                        Responder(s, 200, R("ok", true, "modelos", lista, "carpeta", BIBLIOTECA));
                        return;
                    }
                case "/recetas":
                    {
                        // recetas de rivet: recetas/<nombre>.receta (JSON con su autor). Para compartir: manda el archivo;
                        // para importar: ponlo en esa carpeta y sale en rivet
                        Directory.CreateDirectory(RECETAS);
                        string nombre = Limpio(v("nombre") ?? "receta", 80);
                        string archivo = Path.Combine(RECETAS, nombre + ".receta");
                        string accion = v("accion") as string ?? "lista";
                        if (accion == "guardar")
                        {
                            var r = v("receta") as Dictionary<string, object>;
                            if (r == null) { Responder(s, 400, R("ok", false, "error", "datos")); return; }
                            byte[] datos = Encoding.UTF8.GetBytes(Json().Serialize(r));
                            if (datos.Length > 2 * 1024 * 1024) { Responder(s, 400, R("ok", false, "error", "grande")); return; }
                            EscribirSeguro(archivo, datos);
                            Responder(s, 200, R("ok", true, "nombre", nombre, "ruta", archivo));
                            return;
                        }
                        if (accion == "traer")
                        {
                            Dictionary<string, object> r = null;
                            try { r = Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(archivo, Encoding.UTF8)); } catch { }
                            if (r == null) { Responder(s, 404, R("ok", false, "error", "no existe")); return; }
                            Responder(s, 200, R("ok", true, "nombre", nombre, "receta", r));
                            return;
                        }
                        if (accion == "borrar")
                        {
                            // no se borra: se va a recetas/papelera con la fecha
                            string pap = Path.Combine(RECETAS, "papelera");
                            Directory.CreateDirectory(pap);
                            if (File.Exists(archivo)) File.Move(archivo, Path.Combine(pap, nombre + " " + DateTime.Now.ToString("yyyy-MM-dd HH.mm.ss") + ".receta"));
                            Responder(s, 200, R("ok", true));
                            return;
                        }
                        if (accion == "mostrar")
                        {
                            // el archivo en el Explorador (para mandarlo) o, sin nombre, la carpeta (para poner las que te mandan)
                            bool existe = v("nombre") != null && File.Exists(archivo);
                            try
                            {
                                if (existe) Process.Start("explorer.exe", "/select,\"" + archivo + "\"");
                                else Process.Start("explorer.exe", "\"" + RECETAS + "\"");
                            }
                            catch { }
                            Responder(s, 200, R("ok", true, "ruta", existe ? archivo : RECETAS));
                            return;
                        }
                        var lista = new List<object>();
                        foreach (string f in Directory.GetFiles(RECETAS, "*.receta").OrderBy(x => x, StringComparer.Ordinal))
                        {
                            try
                            {
                                if (new FileInfo(f).Length > 2 * 1024 * 1024) continue;
                                var j = Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(f, Encoding.UTF8));
                                var e = R("nombre", Path.GetFileNameWithoutExtension(f), "cuando", (File.GetLastWriteTimeUtc(f) - new DateTime(1970, 1, 1)).TotalSeconds);
                                foreach (string k in new[] { "titulo", "descripcion", "autor", "basadaEn", "id", "version", "piezas" })
                                    if (j.ContainsKey(k)) e[k] = j[k];
                                lista.Add(e);
                            }
                            catch { }
                            if (lista.Count >= 500) break;
                        }
                        Responder(s, 200, R("ok", true, "recetas", lista, "carpeta", RECETAS));
                        return;
                    }
                case "/archivo":
                    {
                        string nombre = Limpio(v("nombre") ?? "archivo", 120);
                        string ext = Path.GetExtension(nombre).TrimStart('.').ToLowerInvariant();
                        if (!new[] { "py", "bvh", "txt", "json", "csv" }.Contains(ext)) { Responder(s, 400, R("ok", false, "error", "tipo")); return; }
                        Directory.CreateDirectory(EXPORTADOS);
                        string ruta = Path.Combine(EXPORTADOS, nombre);
                        EscribirSeguro(ruta, Encoding.UTF8.GetBytes(v("contenido") as string ?? ""));
                        Responder(s, 200, R("ok", true, "ruta", ruta));
                        return;
                    }
                default:
                    Responder(s, 404, R("ok", false, "error", "no existe"));
                    return;
            }
        }
        catch (Exception e)
        {
            string m = e.Message;
            Responder(s, 500, R("ok", false, "error", m.Length > 200 ? m.Substring(0, 200) : m));
        }
    }

    static int Buscar(byte[] b, int n, byte[] patron)
    {
        for (int i = 0; i + patron.Length <= n; i++)
        {
            bool ok = true;
            for (int j = 0; j < patron.Length; j++) if (b[i + j] != patron[j]) { ok = false; break; }
            if (ok) return i;
        }
        return -1;
    }

    static void Conexion(TcpClient c)
    {
        using (c)
        {
            try
            {
                var ep = c.Client.RemoteEndPoint as IPEndPoint;
                if (ep == null || !IPAddress.IsLoopback(ep.Address)) return; // solo esta misma compu
                c.ReceiveTimeout = 30000;
                c.SendTimeout = 30000;
                var s = c.GetStream();
                var buf = new MemoryStream();
                var tmp = new byte[65536];
                byte[] fin = Encoding.ASCII.GetBytes("\r\n\r\n");
                int corte = -1;
                while (corte < 0)
                {
                    int n = s.Read(tmp, 0, tmp.Length);
                    if (n <= 0) return;
                    buf.Write(tmp, 0, n);
                    if (buf.Length > 65536 && Buscar(buf.GetBuffer(), (int)buf.Length, fin) < 0) return;
                    corte = Buscar(buf.GetBuffer(), (int)buf.Length, fin);
                }
                byte[] todo = buf.ToArray();
                string cabeza = Encoding.UTF8.GetString(todo, 0, corte);
                string[] lineas = cabeza.Split(new[] { "\r\n" }, StringSplitOptions.None);
                string[] primera = lineas[0].Split(' ');
                if (primera.Length < 2) return;
                var p = new Peticion();
                p.Metodo = primera[0];
                p.Ruta = primera[1].Split('?')[0];
                for (int i = 1; i < lineas.Length; i++)
                {
                    int k = lineas[i].IndexOf(':');
                    if (k > 0) p.Cabeceras[lineas[i].Substring(0, k).Trim().ToLowerInvariant()] = lineas[i].Substring(k + 1).Trim();
                }
                string cl;
                long largo = 0;
                if (p.Cabeceras.TryGetValue("content-length", out cl) && !long.TryParse(cl, out largo)) largo = -1;
                if (largo < 0 || largo > MAX_CUERPO) { Responder(s, 400, R("ok", false, "error", "grande")); return; }
                int inicio = corte + 4;
                var cuerpo = new MemoryStream();
                cuerpo.Write(todo, inicio, todo.Length - inicio);
                while (cuerpo.Length < largo)
                {
                    int n = s.Read(tmp, 0, tmp.Length);
                    if (n <= 0) return;
                    cuerpo.Write(tmp, 0, n);
                }
                byte[] cb = cuerpo.ToArray();
                if (cb.Length > largo) Array.Resize(ref cb, (int)largo);
                p.Cuerpo = cb;
                Atender(p, s);
            }
            catch { }
        }
    }

    static TcpListener escucha;
    static string EmpezarServidor()
    {
        try
        {
            escucha = new TcpListener(IPAddress.Loopback, PUERTO);
            escucha.Server.ExclusiveAddressUse = true;
            escucha.Start();
            var t = new Thread(() =>
            {
                while (true)
                {
                    TcpClient c;
                    try { c = escucha.AcceptTcpClient(); } catch { return; }
                    ThreadPool.QueueUserWorkItem(_ => Conexion(c));
                }
            });
            t.IsBackground = true;
            t.Start();
            return null;
        }
        catch (Exception e) { return e.Message; }
    }

    // ------------------------------------------------------------ inicio con Windows
    const string CLAVE_INICIO = @"Software\Microsoft\Windows\CurrentVersion\Run";
    static bool AbreAlPrender()
    {
        using (var k = Registry.CurrentUser.OpenSubKey(CLAVE_INICIO))
            return k != null && k.GetValue("rivet-companero") != null;
    }
    static void CambiarInicio(bool si)
    {
        using (var k = Registry.CurrentUser.CreateSubKey(CLAVE_INICIO))
        {
            if (si) k.SetValue("rivet-companero", "\"" + Application.ExecutablePath + "\"");
            else k.DeleteValue("rivet-companero", false);
        }
    }

    // ------------------------------------------------------------ el iconito y su menú
    [STAThread]
    static void Main()
    {
        string prueba = Environment.GetEnvironmentVariable("RIVET_PRUEBA");
        PRUEBA = !string.IsNullOrEmpty(prueba);
        CARPETA = PRUEBA ? Path.GetFullPath(prueba) : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "rivet");
        RESPALDOS = Path.Combine(CARPETA, "respaldos");
        EXPORTADOS = Path.Combine(CARPETA, "exportados");
        BIBLIOTECA = Path.Combine(CARPETA, "biblioteca");
        RECETAS = Path.Combine(CARPETA, "recetas");
        AJUSTES = Path.Combine(CARPETA, ".companero.json");
        CODIGO = CargarCodigo();

        // pruebas: dibuja la ventana Trabajos a un .png y sale (sin servidor)
        string foto = Environment.GetEnvironmentVariable("RIVET_FOTO");
        if (PRUEBA && !string.IsNullOrEmpty(foto))
        {
            FotoDeVentana(Path.GetFullPath(foto));
            return;
        }

        if (PRUEBA)
        {
            if (!Firma.Funciona()) { File.WriteAllText(Path.Combine(CARPETA, "error.txt"), "la firma no funciona"); Environment.Exit(1); }
            string e = EmpezarServidor();
            if (e != null) { File.WriteAllText(Path.Combine(CARPETA, "error.txt"), e); Environment.Exit(1); }
            Thread.Sleep(Timeout.Infinite);
            return;
        }

        bool nuevo;
        using (var unico = new Mutex(true, @"Local\rivet-companero", out nuevo))
        {
            if (!nuevo)
            {
                MessageBox.Show(T("rivet compañero ya está abierto. Búscalo junto al reloj."), T("rivet compañero"));
                return;
            }
            Application.EnableVisualStyles();
            // antes de escuchar a nadie o de pedir permisos: ¿esta copia es la de rivet?
            if (!Firma.Oficial)
            {
                var r = MessageBox.Show(T("Le falta la firma de rivet o alguien cambió sus archivos. No le des permisos: ciérrala y bájala otra vez de la página oficial.") + "\n\n" + Firma.PAGINA + "\n\n" + T("¿Abrirla de todos modos?"),
                    T("Esta copia no es la oficial"), MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2);
                if (r != DialogResult.Yes) return;
            }
            string error = EmpezarServidor();
            if (error != null)
            {
                MessageBox.Show(T("No pude abrir el compañero.") + " " + T("Puede que ya tengas otro abierto (el puerto {} está ocupado).", PUERTO) + "\n\n" + error, T("rivet compañero"));
                return;
            }

            var icono = new NotifyIcon();
            icono.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath) ?? SystemIcons.Application;
            ToolStripMenuItem lineaUltimo = null;
            Action pintarUltimo = () =>
            {
                if (lineaUltimo != null) lineaUltimo.Text = hoy == 0 ? T("Último respaldo: todavía no") : T("Último respaldo: {}  ·  {} en esta sesión", ultimo, hoy);
            };
            // el menú del iconito (se vuelve a armar si cambias de idioma)
            Action armar = null;
            armar = () =>
            {
                icono.Text = T("rivet compañero");
                var viejo = icono.ContextMenuStrip;
                var menu = new ContextMenuStrip();
                menu.Items.Add(T("rivet compañero")).Enabled = false;
                // la firma: si la copia no es la oficial se dice siempre, no solo al abrir
                if (Firma.Oficial) menu.Items.Add(T("Firma de rivet comprobada")).Enabled = false;
                else menu.Items.Add(T("Esta copia no es la oficial"), SystemIcons.Warning.ToBitmap(), (a, b) => Process.Start(Firma.PAGINA));
                menu.Items.Add(T("Tu código: {}   (clic para copiar)", CODIGO), null, (a, b) => Clipboard.SetText(CODIGO));
                lineaUltimo = new ToolStripMenuItem();
                lineaUltimo.Enabled = false;
                menu.Items.Add(lineaUltimo);
                pintarUltimo();
                menu.Items.Add(new ToolStripSeparator());
                menu.Items.Add(T("Trabajos"), null, (a, b) => VentanaRecuperar.Mostrar());
                menu.Items.Add(T("Abrir la carpeta de respaldos"), null, (a, b) =>
                {
                    Directory.CreateDirectory(RESPALDOS);
                    Process.Start("explorer.exe", "\"" + RESPALDOS + "\"");
                });
                var inicio = new ToolStripMenuItem(T("Abrir al prender la compu"));
                inicio.Checked = AbreAlPrender();
                inicio.Click += (a, b) =>
                {
                    try { CambiarInicio(!AbreAlPrender()); } catch (Exception e) { MessageBox.Show(T("Windows no dejó cambiarlo:") + " " + e.Message, T("rivet compañero")); }
                    inicio.Checked = AbreAlPrender();
                };
                menu.Items.Add(inicio);
                menu.Items.Add(new ToolStripSeparator());
                // video a animación: por ahora solo en Mac (usa el detector de cuerpo de macOS). Se ve, pero apagado.
                var video = new ToolStripMenuItem(T("Video a animación (solo en Mac por ahora)"));
                video.Enabled = false;
                video.ToolTipText = T("Convierte un video tuyo en animación. Por ahora solo está disponible en Mac.");
                menu.Items.Add(video);
                menu.Items.Add(new ToolStripSeparator());
                // Idioma: el de Windows al principio; lo que elijas aquí se queda
                var idi = new ToolStripMenuItem(T("Idioma"));
                foreach (var x in IDIOMAS)
                {
                    string c = x[0];
                    var it = new ToolStripMenuItem(x[1]);
                    it.Checked = c == Idioma;
                    it.Click += (a, b) => PonerIdioma(c);
                    idi.DropDownItems.Add(it);
                }
                menu.Items.Add(idi);
                menu.Items.Add(new ToolStripSeparator());
                menu.Items.Add(T("Cerrar el compañero"), null, (a, b) => { icono.Visible = false; Application.Exit(); });
                icono.ContextMenuStrip = menu;
                if (viejo != null) viejo.Dispose();
            };
            armar();
            alCambiarIdioma = () =>
            {
                armar();
                var w = VentanaRecuperar.Actual;
                if (w != null && !w.IsDisposed) w.CambioDeIdioma();
            };
            icono.MouseClick += (a, b) =>
            {
                if (b.Button == MouseButtons.Left)
                {
                    var mostrar = typeof(NotifyIcon).GetMethod("ShowContextMenu", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
                    if (mostrar != null) mostrar.Invoke(icono, null);
                }
            };
            var ctx = SynchronizationContext.Current ?? new WindowsFormsSynchronizationContext();
            alCambiar = () => ctx.Post(_ => pintarUltimo(), null);
            icono.Visible = true;

            string marca = Path.Combine(CARPETA, ".bienvenida");
            if (!File.Exists(marca))
            {
                File.WriteAllText(marca, "");
                MessageBox.Show(T("Tu código de emparejamiento es:") + "\n\n" + CODIGO + "\n\n" + T("Escríbelo en rivet (Conexiones › rivet compañero). Solo se pide una vez.") + "\n\n" + T("El compañero vive en el iconito junto al reloj. Solo se conecta a tu propia compu (127.0.0.1), nunca a internet, y solo guarda en Documentos\\rivet."), T("rivet compañero está listo"));
            }
            Application.Run();
            icono.Visible = false;
        }
    }
}
