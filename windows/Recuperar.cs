// rivet compañero (Windows) · ventana "Trabajos": Tomas, Rigs y Recetas (lo de Rigs y Recetas está en Trabajos.cs)
// Apartado Tomas:
// Lo mismo que la de Mac: junta en una sola lista todas las versiones de cada toma (lo que guardaste en rivet,
// sus copias automáticas, sus rescates y tus .blend). Eliges la buena y le das "Usar esta":
//   · una de rivet: rivet la abre como toma nueva la próxima vez que vuelvas a Studio (tu toma no se toca)
//   · una de Blender: el .blend de ahora se guarda antes como copia, se pone la elegida y Blender la recarga solo
// Nada se borra solo. Un rescate que no te importa lo puedes "Ignorar" (deja de avisar, sigue guardado) o mandar
// a la Papelera de reciclaje (de ahí lo puedes sacar). La ventana solo vive mientras está abierta.
//
// C# 5 (.NET Framework 4): sin $"", sin ?. y sin => en miembros, para el compilador que ya trae Windows.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static partial class Companero
{
    static string BLENDERS { get { return Path.Combine(CARPETA, "blender"); } }

    // ------------------------------------------------------------ los datos
    class Version
    {
        public string Id;
        public bool EsRivet;
        public string Tipo;      // guardado · automatica · critica · blend · blend1 · copia · antes · singuardar
        public string Variante;  // la toma vino de una copia aparte: "rescate 16.00" o "sin guardar"
        public string Titulo, Detalle;
        public DateTime Fecha;
        public string Archivo;
        public string Ruta;      // rivet: "lugar/toma/Tipo/archivo.json" (lo que rivet pide con /traer)
        public string Blend;     // Blender: el .blend de la toma (a donde se recupera)
        public bool EsActual;
        public int Grupo = 1;    // 0 urgente · 1 automático · 2 guardado
        public bool Ignorado;
        // de qué rescate es (para tratar juntas sus copias)
        public string ClaveRescate
        {
            get
            {
                if (EsRivet && (Tipo == "critica" || Variante != null)) return "r:" + (Variante ?? "critica");
                if (Tipo == "singuardar") return "b:singuardar";
                return null;
            }
        }
        // lo que se puede descartar: un rescate o una copia "sin guardar" (nunca tu guardado ni el .blend de ahora)
        public bool Descartable { get { return !EsActual && (Tipo == "critica" || Variante != null || Tipo == "singuardar"); } }
    }

    class TomaR
    {
        public string Id, Lugar, LugarNombre, Nombre;
        public bool EnStudio = true; // rivet nos dice qué tomas tiene el lugar; las que borraste van aparte, al final
        public List<Version> Versiones = new List<Version>();
        public DateTime Ultima { get { return Versiones.Count == 0 ? DateTime.MinValue : Versiones.Max(v => v.Fecha); } }
        public List<Version> De(int grupo) { return Versiones.Where(v => v.Grupo == grupo).ToList(); }
    }

    // los rescates que dijiste "Ignorar": ya no salen en Por recuperar (siguen en Copias automáticas)
    static string ARCHIVO_IGNORADOS { get { return Path.Combine(CARPETA, ".ignorados.json"); } }
    static HashSet<string> LeerIgnorados()
    {
        try
        {
            var a = Json().Deserialize<List<string>>(File.ReadAllText(ARCHIVO_IGNORADOS, Encoding.UTF8));
            if (a != null) return new HashSet<string>(a);
        }
        catch { }
        return new HashSet<string>();
    }
    static void PonerIgnorados(IEnumerable<string> ids, bool si)
    {
        var s = LeerIgnorados();
        foreach (var i in ids) { if (si) s.Add(i); else s.Remove(i); }
        var quedan = s.Where(File.Exists).OrderBy(x => x, StringComparer.Ordinal).ToList(); // los que ya no existen se olvidan
        try { EscribirSeguro(ARCHIVO_IGNORADOS, Encoding.UTF8.GetBytes(Json().Serialize(quedan))); } catch { }
    }

    static class Hallar
    {
        public static string[] Dirs(string u)
        {
            if (!Directory.Exists(u)) return new string[0];
            return Directory.GetDirectories(u).Select(Path.GetFileName).Where(n => !n.StartsWith(".")).ToArray();
        }
        public static string[] Archivos(string u, string ext)
        {
            if (!Directory.Exists(u)) return new string[0];
            // a mano: en Windows "*.blend" a veces también agarra ".blend1"
            return Directory.GetFiles(u).Select(Path.GetFileName).Where(n => n.EndsWith(ext, StringComparison.OrdinalIgnoreCase) && !n.StartsWith(".")).ToArray();
        }
        public static DateTime Mod(string u) { try { return File.GetLastWriteTime(u); } catch { return DateTime.MinValue; } }
        public static DateTime FechaDe(string archivo, string ruta)
        {
            DateTime d;
            if (archivo.Length >= 19 && DateTime.TryParseExact(archivo.Substring(0, 19), "yyyy-MM-dd HH.mm.ss", CultureInfo.InvariantCulture, DateTimeStyles.AssumeLocal, out d)) return d;
            return Mod(ruta);
        }
        public static string NombreLugar(string lugar)
        {
            try
            {
                string s = File.ReadAllText(Path.Combine(Path.Combine(RESPALDOS, lugar), ".nombre"), Encoding.UTF8).Trim();
                if (s.Length > 0 && !s.Contains("_AutoRecovery_")) return s;
            }
            catch { }
            return lugar.StartsWith("n_") ? lugar.Substring(2) : T("Lugar {}", lugar);
        }

        // "Toma (rescate 11.13) (rescate 11.35)" → ("Toma", "rescate 11.35") · "Toma (sin guardar)" → ("Toma", "sin guardar")
        static readonly Regex reVariante = new Regex(@" \((rescate \d{1,2}\.\d{2}|sin guardar)\)$");
        static readonly Regex reCorte = new Regex(@" \((r|re|res|resc|resca|rescat|rescate|s|si|sin|sin g[a-z]*)$");
        public static string[] Base(string toma)
        {
            string n = toma, ultima = null;
            Match r;
            while ((r = reVariante.Match(n)).Success)
            {
                if (ultima == null) ultima = r.Groups[1].Value;
                n = n.Substring(0, r.Index);
            }
            // los nombres de carpeta se cortan a 80 letras: "Toma (rescate 11.13) (resc" también es de "Toma"
            foreach (var marca in new[] { " (rescate ", " (sin guardar)" })
            {
                int i = n.IndexOf(marca, StringComparison.Ordinal);
                if (i >= 0)
                {
                    if (ultima == null) ultima = marca == " (sin guardar)" ? "sin guardar" : "rescate";
                    n = n.Substring(0, i);
                }
            }
            r = reCorte.Match(n);
            if (r.Success)
            {
                if (ultima == null) ultima = "rescate";
                n = n.Substring(0, r.Index);
            }
            return new[] { n, ultima };
        }

        // una copia de Blender de esta toma: "<toma> [antes de recuperar |sin guardar ]2026-12-14 20.31.05.blend"
        static readonly Regex reCopia = new Regex(@"^(antes de recuperar |sin guardar )?\d{4}-\d{2}-\d{2} \d{2}\.\d{2}\.\d{2}\.blend$");
        public static string EsCopia(string archivo, string toma)
        {
            if (!archivo.StartsWith(toma + " ", StringComparison.Ordinal)) return null;
            string resto = archivo.Substring(toma.Length + 1);
            var r = reCopia.Match(resto);
            if (!r.Success) return null;
            return r.Groups[1].Success ? r.Groups[1].Value.Trim() : "";
        }

        public static string[] Textos(string tipo, string variante)
        {
            if (variante != null)
            {
                if (variante == "sin guardar") return new[] { T("Cambios sin guardar"), T("rivet los guardó aparte cuando se cerró sin que guardaras") };
                if (variante == "rescate") return new[] { T("Rescate"), T("Lo que rivet rescató cuando Studio se cerró o se trabó") };
                return new[] { T("Rescate de las {}", variante.Substring(8).Replace(".", ":")), T("Lo que rivet rescató cuando Studio se cerró o se trabó") };
            }
            switch (tipo)
            {
                case "guardado": return new[] { T("Guardaste en rivet"), T("Como estaba cuando le diste Guardar") };
                case "automatica": return new[] { T("Copia automática de rivet"), T("rivet la hace solo cada pocos minutos") };
                case "critica": return new[] { T("Rescate de rivet"), T("Studio se cerró, se trabó o cerraste sin guardar") };
                case "blend": return new[] { T("Guardado en Blender"), T("Tu .blend tal como está guardado") };
                case "blend1": return new[] { T("Guardado anterior de Blender"), T("Blender guarda el de antes cada vez que guardas") };
                case "antes": return new[] { T("Copia de antes de recuperar"), T("Lo que había antes de que eligieras otra versión") };
                case "singuardar": return new[] { T("Cambios sin guardar de Blender"), T("Lo que Blender tenía sin guardar al recuperar") };
                default: return new[] { T("Copia de Blender"), T("Blender la guardó al cambiar de archivo") };
            }
        }

        public static List<TomaR> Todo()
        {
            var m = new Dictionary<string, TomaR>();
            Action<string, string, bool, string, DateTime, string, string, string, bool> agregar = (lugar, toma, esRivet, tipo, fecha, archivo, ruta, blend, esActual) =>
            {
                var bv = Base(toma);
                string k = lugar + "/" + bv[0];
                TomaR t;
                if (!m.TryGetValue(k, out t))
                {
                    t = new TomaR { Id = k, Lugar = lugar, LugarNombre = NombreLugar(lugar), Nombre = bv[0] };
                    m[k] = t;
                }
                var tx = Textos(tipo, bv[1]);
                t.Versiones.Add(new Version
                {
                    Id = archivo, EsRivet = esRivet, Tipo = tipo, Variante = bv[1], Titulo = tx[0], Detalle = tx[1],
                    Fecha = fecha, Archivo = archivo, Ruta = ruta, Blend = blend, EsActual = esActual
                });
            };
            foreach (var lugar in Hallar.Dirs(RESPALDOS))
            {
                string bl = Path.Combine(RESPALDOS, lugar);
                foreach (var toma in Hallar.Dirs(bl))
                {
                    string bt = Path.Combine(bl, toma);
                    try { Acomodar(bt); } catch { }
                    for (int ti = 0; ti < TIPO_CLAVE.Length; ti++)
                    {
                        string c = Path.Combine(bt, TIPO_CARPETA[ti]);
                        foreach (var x in Hallar.Archivos(c, ".json"))
                        {
                            string u = Path.Combine(c, x);
                            agregar(lugar, toma, true, TIPO_CLAVE[ti], FechaDe(x, u), u, lugar + "/" + toma + "/" + TIPO_CARPETA[ti] + "/" + x, null, false);
                        }
                    }
                }
            }
            string copias = Path.Combine(BLENDERS, "copias");
            var listaCopias = Hallar.Archivos(copias, ".blend");
            foreach (var lugar in Hallar.Dirs(BLENDERS))
            {
                if (lugar == "copias" || lugar == "papelera") continue;
                string bl = Path.Combine(BLENDERS, lugar);
                foreach (var x in Hallar.Archivos(bl, ".blend"))
                {
                    string toma = x.Substring(0, x.Length - 6);
                    string b = Path.Combine(bl, x);
                    agregar(lugar, toma, false, "blend", Mod(b), b, null, b, true);
                    string b1 = b + "1";
                    if (File.Exists(b1)) agregar(lugar, toma, false, "blend1", Mod(b1), b1, null, b, false);
                    foreach (var c in listaCopias)
                    {
                        string tipo = EsCopia(c, toma);
                        if (tipo == null) continue;
                        string u = Path.Combine(copias, c);
                        agregar(lugar, toma, false, tipo == "antes de recuperar" ? "antes" : (tipo == "sin guardar" ? "singuardar" : "copia"), Mod(u), u, null, b, false);
                    }
                }
            }
            // a qué carpeta va cada versión. Urgente = trabajo que no alcanzaste a guardar y que es más nuevo que lo
            // último que guardaste (si guardaste después, ya no urge y se va con las automáticas)
            var ign = LeerIgnorados();
            var lista = m.Values.ToList();
            var vivas = new Dictionary<string, HashSet<string>>();
            foreach (var t in lista)
            {
                if (!vivas.ContainsKey(t.Lugar))
                {
                    var ns = LeerStudio(t.Lugar, "tomas");
                    vivas[t.Lugar] = ns == null ? null : new HashSet<string>(ns.Select(x => Base(x)[0]));
                }
                if (vivas[t.Lugar] != null) t.EnStudio = vivas[t.Lugar].Contains(t.Nombre);
                foreach (var v in t.Versiones) if (ign.Contains(v.Id)) v.Ignorado = true;
                var gr = t.Versiones.Where(v => v.EsRivet && v.Tipo == "guardado" && v.Variante == null).Select(v => v.Fecha).ToList();
                DateTime ultRivet = gr.Count > 0 ? gr.Max() : DateTime.MinValue;
                var ac = t.Versiones.Where(v => v.EsActual).Select(v => v.Fecha).ToList();
                DateTime ultBlender = ac.Count > 0 ? ac.Max() : DateTime.MinValue;
                t.Versiones = t.Versiones.OrderByDescending(v => v.Fecha).ToList();
                var visto = new HashSet<string>(); // de cada rescate (o copia sin guardar) urge solo la más nueva
                foreach (var v in t.Versiones)
                {
                    bool rescate = v.EsRivet && (v.Tipo == "critica" || v.Variante != null);
                    // uno ignorado no urge (y tampoco los más viejos que él)
                    if (rescate && v.Fecha > (ultRivet == DateTime.MinValue ? ultRivet : ultRivet.AddSeconds(5)) && visto.Add(v.Variante ?? "critica") && !v.Ignorado) v.Grupo = 0;
                    else if (v.Tipo == "singuardar" && v.Fecha > ultBlender && !v.Ignorado) v.Grupo = 0;
                    else if ((v.Tipo == "guardado" && v.Variante == null) || v.Tipo == "blend" || v.Tipo == "blend1") v.Grupo = 2;
                    else v.Grupo = 1;
                }
            }
            return lista.OrderBy(t => t.De(0).Count == 0 ? 1 : 0).ThenByDescending(t => t.Ultima).ToList();
        }
    }

    // ------------------------------------------------------------ "Usar esta"
    static string PEDIDO_RIVET { get { return Path.Combine(CARPETA, ".pedido.json"); } }
    static string PEDIDO_BLENDER { get { return Path.Combine(BLENDERS, ".recuperar.json"); } }
    static double Unix() { return (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds; }

    // rivet la pide (con /pedido) en cuanto vuelves a Studio y la abre como toma nueva
    static void UsarEnRivet(Version v, string lugar)
    {
        if (v.Ruta == null || RutaSegura(v.Ruta) == null) throw new Exception(T("esa versión no es de rivet"));
        var d = new Dictionary<string, object> { { "ruta", v.Ruta }, { "lugar", lugar }, { "cuando", Unix() } };
        EscribirSeguro(PEDIDO_RIVET, Encoding.UTF8.GetBytes(Json().Serialize(d)));
    }

    // el .blend de ahora se copia antes; se pone la versión elegida y el addon de Blender la recarga (si está abierta)
    static string UsarEnBlender(Version v, string toma)
    {
        string dest = v.Blend;
        if (dest == null) throw new Exception(T("esa versión no es de Blender"));
        string copia = null;
        if (!v.EsActual)
        {
            string copias = Path.Combine(BLENDERS, "copias");
            Directory.CreateDirectory(copias);
            if (File.Exists(dest))
            {
                copia = Path.Combine(copias, toma + " antes de recuperar " + DateTime.Now.ToString("yyyy-MM-dd HH.mm.ss", CultureInfo.InvariantCulture) + ".blend");
                File.Copy(dest, copia);
            }
            string tmp = Path.Combine(Path.GetDirectoryName(dest), ".recuperando.blend");
            try { File.Delete(tmp); } catch { }
            File.Copy(v.Archivo, tmp);
            if (File.Exists(dest)) File.Replace(tmp, dest, null); else File.Move(tmp, dest);
        }
        var d = new Dictionary<string, object> { { "blend", dest }, { "cuando", Unix() } };
        Directory.CreateDirectory(BLENDERS);
        EscribirSeguro(PEDIDO_BLENDER, Encoding.UTF8.GetBytes(Json().Serialize(d)));
        return copia;
    }

    // /pedido: elegiste en Trabajos › Tomas una versión de rivet; rivet la pide al volver a Studio (una sola vez)
    static Dictionary<string, object> Pedido(object lugarPedido)
    {
        string p = PEDIDO_RIVET;
        Dictionary<string, object> j = null;
        try { j = Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(p, Encoding.UTF8)); } catch { }
        if (j == null) return R("ok", true, "hay", false);
        double cuando = 0;
        try { cuando = Convert.ToDouble(j["cuando"], CultureInfo.InvariantCulture); } catch { }
        if (Unix() - cuando > 900)
        {
            try { File.Delete(p); } catch { }
            return R("ok", true, "hay", false);
        }
        object lo, ro;
        j.TryGetValue("lugar", out lo);
        j.TryGetValue("ruta", out ro);
        string ruta = ro as string;
        if ((lo as string) != Limpio(lugarPedido ?? "lugar") || ruta == null || RutaSegura(ruta) == null) return R("ok", true, "hay", false);
        try { File.Delete(p); } catch { }
        return R("ok", true, "hay", true, "ruta", ruta);
    }

    // ------------------------------------------------------------ textos de fechas
    static CultureInfo ES { get { return CulturaIdioma(); } }
    static string Hora(DateTime d) { return d.ToString(Idioma == "es" || Idioma == "en" ? "h:mm tt" : "HH:mm", ES); }
    static string Hace(DateTime d)
    {
        var s = DateTime.Now - d;
        if (s.TotalSeconds < 60) return T("hace un momento");
        if (s.TotalMinutes < 60) { int n = (int)s.TotalMinutes; return n == 1 ? T("hace 1 minuto") : T("hace {} minutos", n); }
        if (s.TotalHours < 24) { int n = (int)s.TotalHours; return n == 1 ? T("hace 1 hora") : T("hace {} horas", n); }
        if (s.TotalDays < 31) { int n = (int)s.TotalDays; return n == 1 ? T("hace 1 día") : T("hace {} días", n); }
        int me = (int)(s.TotalDays / 30);
        return me == 1 ? T("hace 1 mes") : T("hace {} meses", me);
    }
    static string Dia(DateTime d)
    {
        if (d.Date == DateTime.Today) return T("Hoy");
        if (d.Date == DateTime.Today.AddDays(-1)) return T("Ayer");
        string f;
        switch (Idioma)
        {
            case "es": f = "dddd d 'de' MMMM"; break;
            case "pt": f = "dddd, d 'de' MMMM"; break;
            case "en": f = "dddd, MMMM d"; break;
            case "ru": f = "dddd, d MMMM"; break;
            default: f = "dddd d MMMM"; break;
        }
        string s = d.ToString(f, ES);
        return s.Length > 0 ? char.ToUpper(s[0], ES) + s.Substring(1) : s;
    }

    // ------------------------------------------------------------ el tema rivet (los colores de la línea de tiempo)
    static Color Hex(int h) { return Color.FromArgb((h >> 16) & 255, (h >> 8) & 255, h & 255); }
    static Color Mezcla(Color a, Color b, double t)
    {
        return Color.FromArgb((int)(a.R + (b.R - a.R) * t), (int)(a.G + (b.G - a.G) * t), (int)(a.B + (b.B - a.B) * t));
    }
    static readonly Color FONDO = Hex(0x22231F), PANEL = Hex(0x292A26), SECCION = Hex(0x2E2F2A), TARJETA = Hex(0x33342E),
        TARJETA_SEL = Hex(0x3E3F38), RAYA = Hex(0x3E3F38), TEXTO = Hex(0xE9DFC9), SUAVE = Hex(0xB9B39F), AMBAR = Hex(0xE8A33D),
        TINTA = Hex(0x22231F), NARANJA = Color.FromArgb(235, 120, 26), VERDE = Hex(0x6FAE66);

    static readonly Dictionary<string, Font> fuentes = new Dictionary<string, Font>();
    static Font Fuente(float px, bool negrita)
    {
        string k = px + (negrita ? "b" : "");
        Font f;
        if (!fuentes.TryGetValue(k, out f))
        {
            f = new Font("Segoe UI", px, negrita ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);
            fuentes[k] = f;
        }
        return f;
    }

    static GraphicsPath Redondo(Rectangle r, int radio)
    {
        var p = new GraphicsPath();
        int d = radio * 2;
        if (r.Width <= d || r.Height <= d) { p.AddRectangle(r); return p; }
        p.AddArc(r.X, r.Y, d, d, 180, 90);
        p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }
    static void Caja(Graphics g, Rectangle r, int radio, Color fondo, Color? borde)
    {
        if (r.Width <= 0 || r.Height <= 0) return;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var p = Redondo(r, radio))
        {
            using (var b = new SolidBrush(fondo)) g.FillPath(b, p);
            if (borde.HasValue) using (var pen = new Pen(borde.Value)) g.DrawPath(pen, p);
        }
    }
    const TextFormatFlags UNA = TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis | TextFormatFlags.Left | TextFormatFlags.Top;
    static void Escribir(Graphics g, string s, Font f, Rectangle r, Color c) { TextRenderer.DrawText(g, s, f, r, c, UNA); }
    static int Ancho(string s, Font f) { return TextRenderer.MeasureText(s, f, Size.Empty, TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding).Width; }
    static int AltoTexto(string s, Font f, int ancho)
    {
        return TextRenderer.MeasureText(s, f, new Size(Math.Max(ancho, 20), 0), TextFormatFlags.NoPrefix | TextFormatFlags.WordBreak).Height;
    }

    static Button Boton(string texto, bool principal)
    {
        var b = new Button();
        b.Text = texto;
        b.FlatStyle = FlatStyle.Flat;
        b.UseVisualStyleBackColor = false;
        b.Font = Fuente(12, true);
        b.ForeColor = principal ? TINTA : TEXTO;
        b.BackColor = principal ? AMBAR : Mezcla(TARJETA, TEXTO, 0.08);
        b.FlatAppearance.BorderColor = principal ? AMBAR : Mezcla(TARJETA, TEXTO, 0.16);
        b.FlatAppearance.MouseOverBackColor = principal ? Mezcla(AMBAR, Color.White, 0.12) : Mezcla(TARJETA, TEXTO, 0.15);
        b.FlatAppearance.MouseDownBackColor = principal ? Mezcla(AMBAR, Color.Black, 0.15) : Mezcla(TARJETA, TEXTO, 0.04);
        b.Cursor = Cursors.Hand;
        b.Size = new Size(Ancho(texto, b.Font) + 26, 28);
        b.TabStop = false;
        return b;
    }

    // barra de título oscura en Windows 10/11 (si no se puede, se queda la normal)
    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int valor, int tam);
    static void TituloOscuro(Form f)
    {
        try
        {
            int si = 1;
            if (DwmSetWindowAttribute(f.Handle, 20, ref si, 4) != 0) DwmSetWindowAttribute(f.Handle, 19, ref si, 4);
        }
        catch { }
    }

    // el circulito de cada versión: r = rivet, B = Blender
    static void Icono(Graphics g, Version v, int x, int y)
    {
        Color c = v.EsRivet ? SUAVE : NARANJA;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var b = new SolidBrush(Mezcla(TARJETA, c, 0.18))) g.FillEllipse(b, x, y, 32, 32);
        TextRenderer.DrawText(g, v.EsRivet ? "r" : "B", Fuente(14, true), new Rectangle(x, y, 32, 32), c,
            TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
    }

    // ------------------------------------------------------------ piezas de la ventana
    class Pieza : Control
    {
        public Pieza()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            ForeColor = TEXTO;
        }
    }

    // una escena en la lista de la izquierda
    class FilaToma : Pieza
    {
        readonly TomaR t;
        readonly bool sel;
        public FilaToma(TomaR t, bool sel, Action alElegir)
        {
            this.t = t;
            this.sel = sel;
            Height = 48;
            Margin = new Padding(0, 1, 0, 1);
            Cursor = Cursors.Hand;
            BackColor = PANEL;
            Click += (a, b) => alElegir();
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            if (sel) Caja(g, new Rectangle(0, 0, Width - 1, Height - 1), 8, TARJETA_SEL, null);
            // una tira de película chiquita
            Color ic = sel ? AMBAR : SUAVE;
            using (var pen = new Pen(ic, 1.5f)) { g.DrawRectangle(pen, 12, 16, 14, 14); g.DrawLine(pen, 12, 20, 26, 20); g.DrawLine(pen, 12, 26, 26, 26); }
            int urg = t.EnStudio ? t.De(0).Count : 0; // las que ya no están en Studio no avisan
            int fin = Width - (urg > 0 ? 24 : 10);
            Escribir(g, t.Nombre, Fuente(13, true), new Rectangle(38, 7, fin - 38, 18), TEXTO);
            string sub = urg > 0 ? (urg == 1 ? T("Hay 1 rescate por recuperar") : T("Hay {} rescates por recuperar", urg)) : Hace(t.Ultima);
            Escribir(g, sub, Fuente(11, urg > 0), new Rectangle(38, 26, fin - 38, 16), urg > 0 ? NARANJA : SUAVE);
            if (urg > 0) using (var b = new SolidBrush(NARANJA)) g.FillEllipse(b, Width - 18, Height / 2 - 4, 8, 8);
        }
    }

    // una versión: icono, qué es, a qué hora, y sus botones
    class FilaVersion : Pieza
    {
        readonly Version v;
        readonly bool resaltar;
        readonly List<Button> botones = new List<Button>();
        Rectangle rAvisar;
        readonly Action<Version> alAvisarOtraVez;
        public FilaVersion(Version v, bool resaltar, VentanaRecuperar w)
        {
            this.v = v;
            this.resaltar = resaltar;
            alAvisarOtraVez = x => w.Ignorar(new List<Version> { x }, false);
            Height = v.Ignorado ? 68 : 54;
            Margin = new Padding(0, 0, 0, 6);
            BackColor = FONDO;
            if (resaltar && v.Descartable)
            {
                var b = Boton(T("Ignorar"), false);
                w.tip.SetToolTip(b, T("Deja de avisarte. No se borra: pasa a Copias automáticas"));
                b.Click += (a, e) => w.Ignorar(new List<Version> { v }, true);
                botones.Add(b);
            }
            var u = Boton(v.EsActual ? T("Recargar") : T("Usar esta"), resaltar);
            u.Click += (a, e) => w.PreguntarUsar(v);
            botones.Add(u);
            if (v.Descartable)
            {
                var b = Boton(T("Papelera"), false);
                w.tip.SetToolTip(b, T("Mandar a la Papelera de reciclaje"));
                b.Click += (a, e) => w.PreguntarTirar(v);
                botones.Add(b);
            }
            foreach (var b in botones)
            {
                if (b.BackColor != AMBAR) b.BackColor = Mezcla(resaltar ? Mezcla(TARJETA, NARANJA, 0.10) : TARJETA, TEXTO, 0.08);
                Controls.Add(b);
            }
        }
        int x0Botones = 0;
        bool dosPisos;
        int AltoBase { get { return v.Ignorado ? 68 : 54; } }
        int AnchoHora
        {
            get
            {
                string dia = v.Fecha.Date == DateTime.Today ? Hace(v.Fecha) : Dia(v.Fecha);
                return Math.Max(Ancho(Hora(v.Fecha), Fuente(13, true)), Ancho(dia, Fuente(10, false))) + 4;
            }
        }
        protected override void OnLayout(LayoutEventArgs e)
        {
            base.OnLayout(e);
            int anchoBotones = 12;
            foreach (var b in botones) anchoBotones += b.Width + 6;
            // si los botones no dejan lugar para leer qué es (ventana angosta), van abajo, en su propio renglón
            dosPisos = Width - anchoBotones - AnchoHora - 56 - 10 < 190;
            int alto = AltoBase + (dosPisos ? 38 : 0);
            if (Height != alto) { Height = alto; return; }
            int x = Width - 12;
            for (int i = botones.Count - 1; i >= 0; i--)
            {
                var b = botones[i];
                x -= b.Width;
                b.Location = new Point(x, dosPisos ? Height - b.Height - 10 : (AltoBase - b.Height) / 2);
                x -= 6;
            }
            x0Botones = dosPisos ? Width - 6 : x;
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Caja(g, r, 10, resaltar ? Mezcla(TARJETA, NARANJA, 0.10) : TARJETA, resaltar ? Mezcla(TARJETA, NARANJA, 0.40) : RAYA);
            Icono(g, v, 12, (AltoBase - 32) / 2 - (v.Ignorado ? 7 : 0));
            // la hora, a la derecha
            int finTexto = x0Botones - 4;
            var fh = Fuente(13, true);
            string dia = v.Fecha.Date == DateTime.Today ? Hace(v.Fecha) : Dia(v.Fecha);
            int anchoHora = AnchoHora;
            int yh = v.Ignorado ? 15 : 9;
            TextRenderer.DrawText(g, Hora(v.Fecha), fh, new Rectangle(finTexto - anchoHora, yh, anchoHora, 18), TEXTO, TextFormatFlags.Right | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
            TextRenderer.DrawText(g, dia, Fuente(10, false), new Rectangle(finTexto - anchoHora, yh + 19, anchoHora, 16), SUAVE, TextFormatFlags.Right | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
            // qué es
            int x = 56, fin = finTexto - anchoHora - 10;
            var ft = Fuente(13, true);
            string marca = v.EsRivet ? "rivet" : "Blender";
            var fm = Fuente(10, true);
            int am = Ancho(marca, fm) + 12;
            int at = Math.Min(Ancho(v.Titulo, ft) + 2, Math.Max(fin - x - am - 6, 20));
            Escribir(g, v.Titulo, ft, new Rectangle(x, 8, at, 18), TEXTO);
            Color cm = v.EsRivet ? SUAVE : NARANJA;
            if (x + at + 6 + am <= fin)
            {
                Caja(g, new Rectangle(x + at + 6, 10, am, 15), 7, Mezcla(TARJETA, cm, 0.14), null);
                TextRenderer.DrawText(g, marca, fm, new Rectangle(x + at + 6, 10, am, 15), cm, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
            }
            Escribir(g, v.Detalle, Fuente(11, false), new Rectangle(x, 28, Math.Max(fin - x, 20), 16), SUAVE);
            if (v.Ignorado)
            {
                string ign = T("Ignorado"), otra = T("Avisar otra vez");
                int ai = Ancho(ign, fm) + 12;
                Caja(g, new Rectangle(x, 47, ai, 15), 7, Mezcla(TARJETA, TEXTO, 0.10), null);
                TextRenderer.DrawText(g, ign, fm, new Rectangle(x, 47, ai, 15), SUAVE, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
                rAvisar = new Rectangle(x + ai + 8, 46, Ancho(otra, fm) + 4, 17);
                TextRenderer.DrawText(g, otra, fm, rAvisar, AMBAR, TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
            }
        }
        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            Cursor = v.Ignorado && rAvisar.Contains(e.Location) ? Cursors.Hand : Cursors.Default;
        }
        protected override void OnMouseClick(MouseEventArgs e)
        {
            base.OnMouseClick(e);
            if (v.Ignorado && rAvisar.Contains(e.Location)) alAvisarOtraVez(v);
        }
    }

    // la cabeza de una mini carpeta que se abre y se cierra
    class CabezaCarpeta : Pieza
    {
        readonly string titulo, sub, cuenta;
        readonly bool abierta;
        public CabezaCarpeta(string titulo, string sub, List<Version> vs, bool abierta, Action alCambiar)
        {
            this.titulo = titulo;
            this.sub = sub;
            this.abierta = abierta;
            cuenta = vs.Count == 0 ? T("ninguna") : T("{} · la última {}", vs.Count, Hace(vs[0].Fecha));
            Height = 52;
            Margin = new Padding(0, 4, 0, 6);
            Cursor = Cursors.Hand;
            BackColor = FONDO;
            Click += (a, b) => alCambiar();
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Caja(g, new Rectangle(0, 0, Width - 1, Height - 1), 10, SECCION, null);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var b = new SolidBrush(SUAVE))
            {
                // flechita: abajo si está abierta, a la derecha si no
                PointF[] f = abierta
                    ? new[] { new PointF(13, 22), new PointF(23, 22), new PointF(18, 29) }
                    : new[] { new PointF(15, 20), new PointF(22, 26), new PointF(15, 32) };
                g.FillPolygon(b, f);
            }
            var fc = Fuente(11, false);
            int ac = Ancho(cuenta, fc) + 4;
            TextRenderer.DrawText(g, cuenta, fc, new Rectangle(Width - 14 - ac, 18, ac, 16), SUAVE, TextFormatFlags.Right | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
            int fin = Width - 24 - ac;
            Escribir(g, titulo, Fuente(14, true), new Rectangle(34, 8, fin - 34, 20), TEXTO);
            Escribir(g, sub, fc, new Rectangle(34, 28, fin - 34, 16), SUAVE);
        }
    }

    // lo urgente: trabajo que no alcanzaste a guardar, más nuevo que lo último que guardaste
    class CabezaUrgentes : Pieza
    {
        static string TX { get { return T("Trabajo que no alcanzaste a guardar. Es más nuevo que lo último que guardaste. ¿No te importa? Dale Ignorar."); } }
        readonly Button todos;
        public CabezaUrgentes(List<Version> vs, VentanaRecuperar w)
        {
            Margin = new Padding(0, 0, 0, 6);
            BackColor = FONDO;
            Height = 60;
            if (vs.Count > 1)
            {
                todos = Boton(T("Ignorar todos"), false);
                w.tip.SetToolTip(todos, T("Dejan de avisarte. No se borra nada: pasan a Copias automáticas"));
                todos.Click += (a, e) => w.Ignorar(vs, true);
                Controls.Add(todos);
            }
        }
        int AnchoTexto { get { return Width - 44 - (todos != null ? todos.Width + 22 : 14); } }
        protected override void OnLayout(LayoutEventArgs e)
        {
            base.OnLayout(e);
            if (todos != null)
            {
                todos.BackColor = Mezcla(Mezcla(FONDO, NARANJA, 0.10), TEXTO, 0.08);
                todos.Location = new Point(Width - 12 - todos.Width, 14);
            }
            int h = Math.Max(56, 30 + AltoTexto(TX, Fuente(11, false), AnchoTexto) + 12);
            if (Height != h) Height = h;
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Caja(g, new Rectangle(0, 0, Width - 1, Height - 1), 12, Mezcla(FONDO, NARANJA, 0.10), Mezcla(FONDO, NARANJA, 0.35));
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var b = new SolidBrush(NARANJA)) g.FillPolygon(b, new[] { new PointF(22, 11), new PointF(31, 27), new PointF(13, 27) });
            TextRenderer.DrawText(g, "!", Fuente(11, true), new Rectangle(13, 13, 18, 14), FONDO, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix);
            Escribir(g, T("Por recuperar"), Fuente(14, true), new Rectangle(40, 9, AnchoTexto, 20), TEXTO);
            TextRenderer.DrawText(g, TX, Fuente(11, false), new Rectangle(40, 30, AnchoTexto, Height - 32), SUAVE, TextFormatFlags.NoPrefix | TextFormatFlags.WordBreak);
        }
    }

    // el aviso de "Listo" o "No se pudo"
    class Aviso : Pieza
    {
        public string Titulo = "", Texto = "";
        public bool Bien = true;
        readonly Button ok;
        public Aviso(Action alCerrar)
        {
            BackColor = FONDO;
            ok = Boton(T("Entendido"), false);
            ok.Click += (a, e) => alCerrar();
            Controls.Add(ok);
            Height = 64;
        }
        Color Tinte { get { return Mezcla(FONDO, Bien ? VERDE : AMBAR, 0.14); } }
        int AnchoTexto { get { return AnchoPara(Width); } }
        int AnchoPara(int w) { return w - 44 - 22 - ok.Width - 22; }
        int AltoPara(int w) { return Math.Max(56, 31 + AltoTexto(Texto, Fuente(11, false), AnchoPara(w)) + 6 + 7); }
        public override Size GetPreferredSize(Size propuesto)
        {
            int w = propuesto.Width > 0 && propuesto.Width < 10000 ? propuesto.Width : Width;
            return new Size(w, AltoPara(w));
        }
        public void Ajustar()
        {
            int h = AltoPara(Width);
            if (Height != h) Height = h;
            if (Parent != null) Parent.PerformLayout();
            Invalidate();
        }
        protected override void OnLayout(LayoutEventArgs e)
        {
            base.OnLayout(e);
            ok.BackColor = Mezcla(Tinte, TEXTO, 0.08);
            ok.Location = new Point(Width - 22 - 12 - ok.Width, 12);
        }
        protected override void OnResize(EventArgs e) { base.OnResize(e); Ajustar(); }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            var r = new Rectangle(22, 0, Width - 44 - 1, Height - 7);
            Caja(g, r, 10, Tinte, null);
            Color c = Bien ? VERDE : AMBAR;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var b = new SolidBrush(c)) g.FillEllipse(b, 34, 12, 18, 18);
            TextRenderer.DrawText(g, Bien ? "✓" : "!", Fuente(12, true), new Rectangle(34, 12, 18, 18), FONDO, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix);
            Escribir(g, Titulo, Fuente(13, true), new Rectangle(62, 11, AnchoTexto, 18), TEXTO);
            TextRenderer.DrawText(g, Texto, Fuente(11, false), new Rectangle(62, 31, AnchoTexto, Height - 31), TEXTO, TextFormatFlags.NoPrefix | TextFormatFlags.WordBreak);
        }
    }

    // ------------------------------------------------------------ "¿seguro?"
    class Pregunta : Form
    {
        public int Elegido = -1;
        public Pregunta(Version v, string titulo, string texto, string[] botones, int principal)
        {
            Text = T("rivet compañero");
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.CenterParent;
            BackColor = PANEL;
            ForeColor = TEXTO;
            Font = Fuente(12, false);
            AutoScaleMode = AutoScaleMode.None;
            int ancho = 460;
            int dx = v == null ? 0 : 44; // sin versión no hay circulito
            var lt = new Label { Text = titulo, Font = Fuente(15, true), ForeColor = TEXTO, AutoSize = false, UseMnemonic = false };
            int ht = AltoTexto(titulo, lt.Font, ancho - 40 - dx);
            lt.SetBounds(20 + dx, 20 + Math.Max(0, (32 - ht) / 2), ancho - 40 - dx, ht);
            var ic = new Pieza { BackColor = PANEL };
            ic.SetBounds(20, 20, 32, 32);
            ic.Visible = v != null;
            ic.Paint += (a, e) => Icono(e.Graphics, v, 0, 0);
            int y = 20 + Math.Max(32, ht) + 12;
            var lx = new Label { Text = texto, Font = Fuente(12, false), ForeColor = TEXTO, AutoSize = false, UseMnemonic = false };
            int hx = AltoTexto(texto, lx.Font, ancho - 40);
            lx.SetBounds(20, y, ancho - 40, hx);
            y += hx + 18;
            Controls.Add(lt);
            Controls.Add(ic);
            Controls.Add(lx);
            int x = ancho - 20;
            for (int i = botones.Length - 1; i >= 0; i--)
            {
                var b = Boton(botones[i], i == principal);
                if (i != principal) b.BackColor = Mezcla(PANEL, TEXTO, 0.08);
                x -= b.Width;
                b.Location = new Point(x, y);
                x -= 8;
                int k = i;
                b.Click += (a, e) => { Elegido = k; Close(); };
                Controls.Add(b);
            }
            ClientSize = new Size(ancho, y + 28 + 20);
            KeyPreview = true;
            KeyDown += (a, e) => { if (e.KeyCode == Keys.Escape) Close(); };
        }
        protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); TituloOscuro(this); }
    }

    // ------------------------------------------------------------ la ventana (solo existe mientras está abierta)
    partial class VentanaRecuperar : Form
    {
        public static VentanaRecuperar Actual;
        public readonly ToolTip tip = new ToolTip();
        List<TomaR> tomas = new List<TomaR>();
        string elegida;
        readonly HashSet<string> abiertas = new HashSet<string> { "guardado" }; // Copias automáticas empieza cerrada
        string firma = "";
        readonly FlowLayoutPanel izq, lista;
        readonly Label lTitulo, lSub;
        Label l1, l2, v1, v2;
        // cambiaste de idioma en el menú del iconito
        public void CambioDeIdioma()
        {
            Text = T("rivet · Trabajos");
            l1.Text = T("Trabajos");
            PintarPestanas();
            aviso.Visible = false;
            Cargar(true);
        }
        readonly Aviso aviso;
        readonly Panel vacio;
        static string ARCHIVO_LUGAR { get { return Path.Combine(CARPETA, ".ventana-recuperar.txt"); } }

        public static void Mostrar(string parte = null)
        {
            if (Actual == null || Actual.IsDisposed) { Actual = new VentanaRecuperar(); Actual.Show(); if (parte != null) Actual.Ir(parte); }
            else
            {
                if (parte != null) Actual.Ir(parte); // sin parte: se queda en el apartado donde estabas
                if (Actual.WindowState == FormWindowState.Minimized) Actual.WindowState = FormWindowState.Normal;
                Actual.Cargar();
                Actual.Activate();
            }
        }

        public VentanaRecuperar()
        {
            Text = T("rivet · Trabajos");
            AutoScaleMode = AutoScaleMode.None;
            BackColor = FONDO;
            ForeColor = TEXTO;
            Font = Fuente(12, false);
            MinimumSize = new Size(660, 440);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            StartPosition = FormStartPosition.Manual;
            // tamaño cómodo al abrir: 820×540, y nunca más grande que la pantalla. Se acuerda de dónde la dejaste
            var area = Screen.PrimaryScreen.WorkingArea;
            Size = new Size(Math.Min(840, area.Width - 80), Math.Min(580, area.Height - 80));
            Location = new Point(area.X + (area.Width - Width) / 2, area.Y + (area.Height - Height) / 2);
            try
            {
                var p = File.ReadAllText(ARCHIVO_LUGAR).Split(' ').Select(x => int.Parse(x)).ToArray();
                var r = new Rectangle(p[0], p[1], Math.Max(p[2], 660), Math.Max(p[3], 440));
                if (Screen.AllScreens.Any(s => s.WorkingArea.IntersectsWith(r))) Bounds = r;
            }
            catch { }

            var todo = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1, BackColor = FONDO, Margin = Padding.Empty, Padding = Padding.Empty };
            todo.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 260));
            todo.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 1));
            todo.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            todo.RowStyles.Add(new RowStyle(SizeType.Percent, 100));

            // izquierda: tus escenas, por juego
            var ti = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 2, BackColor = PANEL, Margin = Padding.Empty, Padding = Padding.Empty };
            ti.RowStyles.Add(new RowStyle(SizeType.Absolute, 106));
            ti.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            var cab = new Panel { Dock = DockStyle.Fill, BackColor = PANEL, Margin = Padding.Empty };
            l1 = new Label { Text = T("Trabajos"), Font = Fuente(17, true), ForeColor = TEXTO, AutoSize = true, Location = new Point(16, 16), UseMnemonic = false };
            l2 = new Label { Text = "", Font = Fuente(11, false), ForeColor = SUAVE, AutoSize = false, AutoEllipsis = true, Location = new Point(16, 82), Size = new Size(236, 18), UseMnemonic = false };
            cab.Controls.Add(l1);
            cab.Controls.Add(l2);
            ArmarPestanas(cab);
            izq = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoScroll = true, BackColor = PANEL, Padding = new Padding(8, 0, 8, 12), Margin = Padding.Empty };
            izq.ClientSizeChanged += (a, e) => Anchos(izq);
            ti.Controls.Add(cab, 0, 0);
            ti.Controls.Add(izq, 0, 1);

            var raya = new Panel { Dock = DockStyle.Fill, BackColor = RAYA, Margin = Padding.Empty };

            // derecha: la escena
            var td = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 3, BackColor = FONDO, Margin = Padding.Empty, Padding = Padding.Empty };
            td.RowStyles.Add(new RowStyle(SizeType.Absolute, 70));
            td.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            td.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            var cd = new Panel { Dock = DockStyle.Fill, BackColor = FONDO, Margin = Padding.Empty };
            lTitulo = new Label { Font = Fuente(20, true), ForeColor = TEXTO, AutoSize = false, AutoEllipsis = true, Location = new Point(22, 16), Height = 28, UseMnemonic = false, Anchor = AnchorStyles.Left | AnchorStyles.Top | AnchorStyles.Right };
            lSub = new Label { Font = Fuente(12, false), ForeColor = SUAVE, AutoSize = false, AutoEllipsis = true, Location = new Point(22, 46), Height = 18, UseMnemonic = false, Anchor = AnchorStyles.Left | AnchorStyles.Top | AnchorStyles.Right };
            cd.Controls.Add(lTitulo);
            cd.Controls.Add(lSub);
            cd.Resize += (a, e) => { lTitulo.Width = Math.Max(cd.Width - 44, 50); lSub.Width = Math.Max(cd.Width - 44, 50); };
            aviso = new Aviso(() => { aviso.Visible = false; }) { Dock = DockStyle.Top, Visible = false, Margin = new Padding(0, 0, 0, 0) };
            lista = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoScroll = true, BackColor = FONDO, Padding = new Padding(22, 4, 22, 18), Margin = Padding.Empty };
            lista.ClientSizeChanged += (a, e) => Anchos(lista);
            vacio = new Panel { BackColor = FONDO, Visible = false };
            v1 = new Label { Text = T("Todavía no hay nada que recuperar"), Font = Fuente(15, true), ForeColor = TEXTO, AutoSize = false, TextAlign = ContentAlignment.BottomCenter, Dock = DockStyle.Top, Height = 0 };
            v2 = new Label { Text = T("Cuando guardes en rivet o en Blender, tus versiones aparecen aquí."), Font = Fuente(12, false), ForeColor = SUAVE, AutoSize = false, TextAlign = ContentAlignment.TopCenter, Dock = DockStyle.Fill };
            vacio.Controls.Add(v2);
            vacio.Controls.Add(v1);
            vacio.Resize += (a, e) => { v1.Height = vacio.Height / 2; };
            td.Controls.Add(cd, 0, 0);
            td.Controls.Add(aviso, 0, 1);
            td.Controls.Add(lista, 0, 2);

            todo.Controls.Add(ti, 0, 0);
            todo.Controls.Add(raya, 1, 0);
            todo.Controls.Add(td, 2, 0);
            Controls.Add(todo);
            Controls.Add(vacio);
            // "no hay nada" tapa solo la derecha: los apartados siguen a la mano
            Action ponerVacio = () => vacio.Bounds = new Rectangle(261, 70, Math.Max(ClientSize.Width - 261, 10), Math.Max(ClientSize.Height - 70, 10));
            Resize += (a, e) => ponerVacio();
            ponerVacio();
            Cargar();
        }

        protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); TituloOscuro(this); }
        protected override void OnActivated(EventArgs e) { base.OnActivated(e); Cargar(false); }
        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            // al cerrar se suelta todo: el compañero vuelve a ser solo el iconito
            try
            {
                var r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
                File.WriteAllText(ARCHIVO_LUGAR, r.X + " " + r.Y + " " + r.Width + " " + r.Height);
            }
            catch { }
            Actual = null;
            base.OnFormClosed(e);
        }

        TomaR Toma { get { return tomas.FirstOrDefault(t => t.Id == elegida); } }

        static string Firma(List<TomaR> ts)
        {
            var sb = new StringBuilder();
            foreach (var t in ts) { sb.Append(t.Id).Append(t.EnStudio ? '+' : '-').Append('|'); foreach (var v in t.Versiones) sb.Append(v.Id).Append(v.Grupo).Append(v.Ignorado ? '!' : '.'); sb.Append('\n'); }
            return sb.ToString();
        }

        // forzar = volver a dibujar aunque nada haya cambiado en el disco
        public void Cargar(bool forzar = true)
        {
            var nuevas = Hallar.Todo();
            var nuevasCosas = parte == "rigs" ? HallarRigs() : (parte == "recetas" ? HallarRecetas() : new List<Cosa>());
            string f = Firma(nuevas) + parte + string.Join("\n", nuevasCosas.Select(c => c.Id + (c.EnStudio ? "+" : "-") + c.Fecha.Ticks).ToArray());
            if (!forzar && f == firma) return;
            firma = f;
            tomas = nuevas;
            if (elegida == null || !tomas.Any(t => t.Id == elegida)) { var p = tomas.FirstOrDefault(t => t.EnStudio) ?? tomas.FirstOrDefault(); elegida = p != null ? p.Id : null; }
            cosas = nuevasCosas;
            if (cosaElegida == null || !cosas.Any(c => c.Id == cosaElegida)) { var c = cosas.FirstOrDefault(x => x.EnStudio) ?? cosas.FirstOrDefault(); cosaElegida = c != null ? c.Id : null; }
            Pintar();
        }

        static void Vaciar(Control p) { while (p.Controls.Count > 0) p.Controls[0].Dispose(); }

        static void Anchos(FlowLayoutPanel p)
        {
            int w = p.ClientSize.Width - p.Padding.Horizontal;
            p.SuspendLayout();
            foreach (Control c in p.Controls) if (!(c is Label) && !(c is Button)) c.Width = Math.Max(w - c.Margin.Horizontal, 50);
            p.ResumeLayout();
        }

        void Pintar()
        {
            PintarPestanas();
            if (parte != "tomas") { PintarCosas(); return; }
            var t = Toma;
            vacio.Visible = t == null;
            if (t == null) { lTitulo.Text = ""; lSub.Text = ""; vacio.BringToFront(); }

            // izquierda
            int yIzq = izq.VerticalScroll.Value;
            izq.SuspendLayout();
            Vaciar(izq);
            FilasDeTomas(tomas.Where(x => x.EnStudio).ToList());
            // las que ya no están en tu lugar de Studio: aparte y cerradas, pero sus copias siguen aquí
            var idas = tomas.Where(x => !x.EnStudio).ToList();
            if (idas.Count > 0)
            {
                CabezaIdas(idas.Count);
                if (verIdas)
                {
                    izq.Controls.Add(Parrafo(T("Tomas que borraste o renombraste, o que no alcanzaste a guardar. Aquí siguen sus copias."), 11, SUAVE, 222, new Padding(10, 0, 0, 4)));
                    var b = Boton(T("Mandar todas a la Papelera…"), false);
                    b.Margin = new Padding(10, 2, 0, 4);
                    b.Click += (a, e) => PreguntarTirarTomas(idas);
                    izq.Controls.Add(b);
                    FilasDeTomas(idas);
                }
            }
            Anchos(izq);
            izq.ResumeLayout();
            if (yIzq > 0) izq.AutoScrollPosition = new Point(0, yIzq);
            if (t == null) return;

            // derecha
            lTitulo.Text = t.Nombre;
            lSub.Text = t.EnStudio ? T("{} · {} versiones · lo de ahora se guarda antes de cambiarlo", t.LugarNombre, t.Versiones.Count)
                : T("{} · {} versiones · esta toma ya no está en Studio", t.LugarNombre, t.Versiones.Count);
            int yDer = lista.VerticalScroll.Value;
            lista.SuspendLayout();
            Vaciar(lista);
            if (!t.EnStudio)
            {
                var b = Boton(T("Mandar esta toma y todas sus copias a la Papelera"), false);
                b.Margin = new Padding(0, 0, 0, 10);
                b.Click += (a, e) => PreguntarTirarTomas(new List<TomaR> { t });
                lista.Controls.Add(b);
            }
            var urg = t.De(0);
            if (urg.Count > 0)
            {
                lista.Controls.Add(new CabezaUrgentes(urg, this));
                foreach (var v in urg) lista.Controls.Add(new FilaVersion(v, true, this));
            }
            Carpeta("auto", T("Copias automáticas"), T("rivet y Blender las hacen solos mientras trabajas"), t.De(1));
            Carpeta("guardado", T("Guardados"), T("Cuando le diste Guardar en rivet o en Blender"), t.De(2));
            Anchos(lista);
            lista.ResumeLayout();
            if (yDer > 0) lista.AutoScrollPosition = new Point(0, yDer);
        }

        void Carpeta(string id, string titulo, string sub, List<Version> vs)
        {
            bool abierta = abiertas.Contains(id);
            lista.Controls.Add(new CabezaCarpeta(titulo, sub, vs, abierta, () =>
            {
                if (!abiertas.Remove(id)) abiertas.Add(id);
                Pintar();
            }));
            if (!abierta) return;
            string dia = null;
            foreach (var v in vs)
            {
                string d = Dia(v.Fecha);
                if (d != dia)
                {
                    dia = d;
                    lista.Controls.Add(new Label { Text = d, Font = Fuente(11, true), ForeColor = SUAVE, AutoSize = true, Margin = new Padding(26, 4, 0, 4), UseMnemonic = false });
                }
                var f = new FilaVersion(v, false, this);
                f.Margin = new Padding(22, 0, 0, 6);
                lista.Controls.Add(f);
            }
        }

        void Listo(string titulo, string texto, bool bien)
        {
            aviso.Titulo = titulo;
            aviso.Texto = texto;
            aviso.Bien = bien;
            aviso.Visible = true;
            aviso.Ajustar();
            aviso.PerformLayout();
        }
        public string UltimoListo { get { return aviso.Visible ? aviso.Titulo + " | " + aviso.Texto : "nada"; } }

        public void Ignorar(List<Version> vs, bool si)
        {
            PonerIgnorados(vs.Select(v => v.Id), si);
            if (si) Listo(vs.Count == 1 ? T("Listo: ese rescate ya no te avisa") : T("Listo: esos rescates ya no te avisan"),
                T("No se borró nada: sigue en Copias automáticas, con la marca «Ignorado». Ahí mismo le puedes dar «Avisar otra vez»."), true);
            else Listo(T("Listo: vuelve a avisarte"), T("Si es más nuevo que lo último que guardaste, vuelve a salir en Por recuperar."), true);
            Cargar();
        }

        public void PreguntarTirar(Version v)
        {
            aviso.Visible = false;
            var bs = v.Ignorado ? new[] { T("Cancelar"), T("A la Papelera") } : new[] { T("Cancelar"), T("Mejor ignorar"), T("A la Papelera") };
            using (var p = new Pregunta(v, T("¿Mandar a la Papelera «{}» de las {}?", v.Titulo, Hora(v.Fecha)),
                T("Se va a la Papelera de reciclaje y deja de salir aquí. Mientras no vacíes la Papelera, lo puedes restaurar.") + "\n\n" + T("Si solo no quieres que te avise, mejor dale Ignorar: así no se mueve nada."), bs, bs.Length - 1))
            {
                p.ShowDialog(this);
                if (p.Elegido == bs.Length - 1) Tirar(v);
                else if (bs.Length == 3 && p.Elegido == 1) Ignorar(new List<Version> { v }, true);
            }
        }

        public void Tirar(Version v)
        {
            if (!v.Descartable) return;
            try
            {
                Microsoft.VisualBasic.FileIO.FileSystem.DeleteFile(v.Archivo, Microsoft.VisualBasic.FileIO.UIOption.OnlyErrorDialogs, Microsoft.VisualBasic.FileIO.RecycleOption.SendToRecycleBin);
                // las copias más viejas del mismo rescate no deben "subir" a Por recuperar en su lugar:
                // se quedan guardadas pero ignoradas (en Copias automáticas)
                string k = v.ClaveRescate;
                var t = Toma;
                if (k != null && t != null) PonerIgnorados(t.Versiones.Where(x => x.Id != v.Id && x.ClaveRescate == k && x.Fecha <= v.Fecha).Select(x => x.Id).ToList(), true);
                Listo(T("Listo: se fue a la Papelera"), T("«{}» de las {} está en la Papelera de reciclaje. Si te equivocaste, sácalo de ahí con «Restaurar» y vuelve a salir aquí.", v.Titulo, Hora(v.Fecha)), true);
            }
            catch (Exception e)
            {
                Listo(T("No se pudo"), T("No pude mandarlo a la Papelera:") + " " + e.Message, false);
            }
            Cargar();
        }

        public void PreguntarUsar(Version v)
        {
            aviso.Visible = false;
            var t = Toma;
            string titulo, texto;
            if (v.EsRivet)
            {
                titulo = T("¿Abrir en rivet la de las {}?", Hora(v.Fecha));
                texto = T("rivet la abre como una toma nueva, junto a «{}». Tu toma de ahora no se toca ni se borra.", t != null ? t.Nombre : T("tu toma")) + "\n\n" + T("Después de darle aquí, regresa a Roblox Studio: rivet la abre solo.");
            }
            else if (v.EsActual)
            {
                titulo = T("¿Recargar lo guardado en Blender?");
                texto = T("Blender vuelve a lo que guardaste a las {}. Si tenía cambios sin guardar, primero los guarda como copia, por si acaso.", Hora(v.Fecha));
            }
            else
            {
                titulo = T("¿Volver en Blender a la de las {}?", Hora(v.Fecha));
                texto = T("Tu .blend de ahora se guarda primero como copia (en Copias automáticas, como «Copia de antes de recuperar»), así que siempre puedes regresar.") + "\n\n" + T("Si Blender tiene la toma abierta, se recarga solo en unos segundos. Si rivet está en vivo, lo trae solo; si no, en rivet dale Traer de Blender.");
            }
            var bs = new[] { T("Cancelar"), v.EsRivet ? T("Abrir en rivet") : (v.EsActual ? T("Recargar") : T("Volver a esta")) };
            using (var p = new Pregunta(v, titulo, texto, bs, 1))
            {
                p.ShowDialog(this);
                if (p.Elegido == 1) Usar(v);
            }
        }

        public void Usar(Version v)
        {
            var t = Toma;
            if (t == null) return;
            try
            {
                if (v.EsRivet)
                {
                    UsarEnRivet(v, t.Lugar);
                    Listo(T("Listo: regresa a Roblox Studio"),
                        T("rivet abre «{}» de las {} como una toma nueva en cuanto vuelvas a Studio. Tu toma de ahora no se tocó. Si es la buena, guárdala en rivet.", v.Titulo, Hora(v.Fecha)), true);
                }
                else
                {
                    string copia = UsarEnBlender(v, v.Blend != null ? Path.GetFileNameWithoutExtension(v.Blend) : t.Nombre);
                    Listo(v.EsActual ? T("Listo: Blender recarga lo guardado") : T("Listo: Blender vuelve a la de las {}", Hora(v.Fecha)),
                        (copia != null ? T("Lo que había antes quedó como «Copia de antes de recuperar» (en Copias automáticas).") + " " : "")
                        + T("Si tienes la toma abierta en Blender, se recarga sola en unos segundos. Si rivet está en vivo la trae solo; si no, en rivet dale Traer de Blender."), true);
                }
            }
            catch (Exception e)
            {
                Listo(T("No se pudo"), T("No pude preparar esa versión:") + " " + e.Message, false);
            }
            Cargar();
        }

        // pruebas: elegir una toma por nombre y abrir Copias automáticas
        public void ElegirPorNombre(string nombre)
        {
            var t = tomas.FirstOrDefault(x => x.Nombre == nombre);
            if (t != null) { elegida = t.Id; Pintar(); }
        }
        public void AbrirAuto() { abiertas.Add("auto"); Pintar(); }
        public Version BuscarVersion(string fin)
        {
            foreach (var t in tomas)
            {
                var v = t.Versiones.FirstOrDefault(x => x.Archivo.EndsWith(fin, StringComparison.Ordinal));
                if (v != null) { elegida = t.Id; return v; }
            }
            return null;
        }
        public string Resumen()
        {
            var t = Toma;
            return "tomas=" + tomas.Count + " versiones=" + (t != null ? t.Versiones.Count : 0) + " urgentes=" + (t != null ? t.De(0).Count : -1) + " ignorados=" + (t != null ? t.Versiones.Count(x => x.Ignorado) : -1);
        }
    }

    // pruebas: RIVET_FOTO=<png> dibuja la ventana con los datos de RIVET_PRUEBA, escribe qué pasó en <png>.txt y sale.
    // RIVET_FOTO_TOMA=<nombre> elige la escena · RIVET_FOTO_AUTO=1 abre Copias automáticas ·
    // RIVET_FOTO_ACCION=usar:<fin> | ignorar:<fin> | tirar:<fin> hace eso con la versión cuyo archivo termina así
    static void FotoDeVentana(string ruta)
    {
        Application.EnableVisualStyles();
        var w = new VentanaRecuperar();
        w.StartPosition = FormStartPosition.Manual;
        w.ShowInTaskbar = false;
        w.Bounds = new Rectangle(-4000, -4000, 860, 580);
        w.Show();
        Application.DoEvents();
        string pa = Environment.GetEnvironmentVariable("RIVET_FOTO_PARTE");
        if (!string.IsNullOrEmpty(pa)) w.Ir(pa);
        string n = Environment.GetEnvironmentVariable("RIVET_FOTO_TOMA");
        if (!string.IsNullOrEmpty(n)) w.ElegirPorNombre(n);
        if (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("RIVET_FOTO_AUTO"))) w.AbrirAuto();
        string acc = Environment.GetEnvironmentVariable("RIVET_FOTO_ACCION") ?? "";
        int dp = acc.IndexOf(':');
        if (dp > 0)
        {
            var v = w.BuscarVersion(acc.Substring(dp + 1));
            string que = acc.Substring(0, dp);
            if (v != null)
            {
                if (que == "usar") w.Usar(v);
                else if (que == "ignorar") w.Ignorar(new List<Version> { v }, true);
                else if (que == "tirar") w.Tirar(v);
            }
            w.AbrirAuto();
        }
        Application.DoEvents();
        w.PerformLayout();
        Application.DoEvents();
        using (var bmp = new Bitmap(w.Width, w.Height))
        {
            w.DrawToBitmap(bmp, new Rectangle(0, 0, w.Width, w.Height));
            bmp.Save(ruta, System.Drawing.Imaging.ImageFormat.Png);
        }
        File.WriteAllText(ruta + ".txt", "listo: " + w.UltimoListo + "\n" + w.Resumen() + "\n", Encoding.UTF8);
        w.Close();
    }
}
