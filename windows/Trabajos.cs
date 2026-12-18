// rivet compañero (Windows) · ventana "Trabajos": los apartados Rigs y Recetas, y las tomas que ya no están en Studio.
// Lo mismo que mac/trabajos.swift. Nada se borra de verdad: todo se va a la Papelera de reciclaje.
//
// C# 5 (.NET Framework 4): sin $"", sin ?. y sin => en miembros, para el compilador que ya trae Windows.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows.Forms;

static partial class Companero
{
    // ------------------------------------------------------------ lo que rivet dice que hay en tu lugar
    static string ArchivoStudio(string lugar) { return Path.Combine(Path.Combine(RESPALDOS, lugar), ".studio.json"); }
    static void AnotarStudio(string lugar, Dictionary<string, object> d)
    {
        string c = Path.Combine(RESPALDOS, lugar);
        Directory.CreateDirectory(c);
        object ln;
        string nombre = d.TryGetValue("lugarNombre", out ln) ? ln as string : null;
        if (!string.IsNullOrEmpty(nombre) && !nombre.Contains("_AutoRecovery_"))
            EscribirSeguro(Path.Combine(c, ".nombre"), Encoding.UTF8.GetBytes(nombre.Length > 80 ? nombre.Substring(0, 80) : nombre));
        var j = R("cuando", Unix());
        foreach (string k in new[] { "tomas", "rigs" })
        {
            object x;
            if (!d.TryGetValue(k, out x) || x is string) continue;
            var xs = x as IEnumerable;
            if (xs != null) j[k] = xs.OfType<string>().Take(5000).Select(n => Limpio(n)).ToList(); // como se llaman sus carpetas
        }
        EscribirSeguro(ArchivoStudio(lugar), Encoding.UTF8.GetBytes(Json().Serialize(j)));
    }
    // null = rivet todavía no lo dice (no se sabe): entonces nada se aparta
    static List<string> LeerStudio(string lugar, string que)
    {
        var j = LeerJson(ArchivoStudio(lugar));
        object x;
        if (j == null || !j.TryGetValue(que, out x) || x is string) return null;
        var xs = x as IEnumerable;
        return xs == null ? null : xs.OfType<string>().ToList();
    }
    static Dictionary<string, object> LeerJson(string ruta)
    {
        try
        {
            if (!File.Exists(ruta) || new FileInfo(ruta).Length > 2 * 1024 * 1024) return null;
            return Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(ruta, Encoding.UTF8));
        }
        catch { return null; }
    }

    // ------------------------------------------------------------ rigs y recetas
    class Cosa
    {
        public string Id, Parte, Seccion, Nombre, Sub, Descripcion = "", Archivo;
        public List<string[]> Datos = new List<string[]>();
        public List<string> Acompanan = new List<string>(); // se van con él a la Papelera (el .json del rig, el .blend1)
        public bool EsBlend, EnStudio = true;
        public DateTime Fecha;
    }

    static string Peso(string u)
    {
        long n = 0;
        try { n = new FileInfo(u).Length; } catch { }
        return n < 1024 * 1024 ? Math.Max(1, n / 1024) + " KB" : (n / 1048576.0).ToString("0.0") + " MB";
    }
    static Dictionary<string, object> Sub(Dictionary<string, object> d, string k)
    {
        object x;
        return d != null && d.TryGetValue(k, out x) ? x as Dictionary<string, object> : null;
    }
    static string Dato(Dictionary<string, object> d, string k, int maximo)
    {
        object x;
        if (d == null || !d.TryGetValue(k, out x) || x == null || x is IDictionary || (x is IEnumerable && !(x is string))) return "";
        string s = Convert.ToString(x);
        return s.Length > maximo ? s.Substring(0, maximo) : s;
    }

    static List<Cosa> HallarRigs()
    {
        var res = new List<Cosa>();
        foreach (var x in Hallar.Archivos(BIBLIOTECA, ".rbxm").OrderBy(n => n, StringComparer.OrdinalIgnoreCase))
        {
            string u = Path.Combine(BIBLIOTECA, x), n = Path.GetFileNameWithoutExtension(x), meta = Path.Combine(BIBLIOTECA, n + ".json");
            string pz = Dato(Sub(LeerJson(meta), "info"), "piezas", 10);
            var c = new Cosa { Id = u, Parte = "rigs", Seccion = T("Tu biblioteca"), Nombre = n, Archivo = u, Fecha = Hallar.Mod(u) };
            c.Sub = pz == "" ? Hace(c.Fecha) : (pz == "1" ? T("1 pieza") : T("{} piezas", pz));
            c.Descripcion = T("Está en tu biblioteca: lo puedes poner en cualquier juego desde rivet (Rigs › Tus rigs).");
            c.Datos.Add(new[] { T("Guardado"), Hace(c.Fecha) });
            if (pz != "") c.Datos.Add(new[] { T("Piezas"), pz });
            c.Datos.Add(new[] { T("Tamaño"), Peso(u) });
            c.Acompanan.Add(meta);
            res.Add(c);
        }
        foreach (var lugar in Hallar.Dirs(BLENDERS))
        {
            if (lugar == "copias" || lugar == "papelera") continue;
            string dir = Path.Combine(Path.Combine(BLENDERS, lugar), "rigs");
            var vivos = LeerStudio(lugar, "rigs");
            string nl = Hallar.NombreLugar(lugar);
            foreach (var x in Hallar.Archivos(dir, ".blend").OrderBy(n => n, StringComparer.OrdinalIgnoreCase))
            {
                string u = Path.Combine(dir, x), n = Path.GetFileNameWithoutExtension(x);
                var c = new Cosa { Id = u, Parte = "rigs", Seccion = T("En Blender") + " · " + nl, Nombre = n, Archivo = u, Fecha = Hallar.Mod(u), EsBlend = true };
                c.Sub = Hace(c.Fecha);
                c.EnStudio = vivos == null || vivos.Contains(n);
                c.Descripcion = T("El archivo de Blender de este rig. Se conecta solo con el taller de rivet cuando los dos están abiertos.");
                c.Datos.Add(new[] { T("Guardado"), Hace(c.Fecha) });
                c.Datos.Add(new[] { T("Juego"), nl });
                c.Datos.Add(new[] { T("Tamaño"), Peso(u) });
                c.Acompanan.Add(u + "1");
                res.Add(c);
            }
        }
        return res;
    }

    static List<Cosa> HallarRecetas()
    {
        var res = new List<Cosa>();
        foreach (var x in Hallar.Archivos(RECETAS, ".receta").OrderBy(n => n, StringComparer.OrdinalIgnoreCase))
        {
            string u = Path.Combine(RECETAS, x);
            var r = LeerJson(u);
            if (r == null) continue;
            string autor = Dato(Sub(r, "autor"), "nombre", 60), titulo = Dato(r, "titulo", 120);
            var c = new Cosa { Id = u, Parte = "recetas", Seccion = T("Tu biblioteca"), Archivo = u, Fecha = Hallar.Mod(u) };
            c.Nombre = titulo == "" ? Path.GetFileNameWithoutExtension(x) : titulo;
            c.Sub = autor == "" ? Hace(c.Fecha) : T("de {}", autor);
            c.Descripcion = Dato(r, "descripcion", 400);
            if (autor != "") c.Datos.Add(new[] { T("Autor"), autor });
            object bo;
            var basada = new List<string>();
            if (r.TryGetValue("basadaEn", out bo) && bo is IEnumerable && !(bo is string))
                foreach (var b in ((IEnumerable)bo).OfType<Dictionary<string, object>>().Take(5))
                {
                    string ti = Dato(b, "titulo", 80), no = Dato(b, "nombre", 60);
                    if (ti != "" || no != "") basada.Add(ti != "" && no != "" ? ti + " (" + no + ")" : ti + no);
                }
            if (basada.Count > 0) c.Datos.Add(new[] { T("Basada en"), string.Join(" · ", basada.ToArray()) });
            string pz = Dato(r, "piezas", 10), ve = Dato(r, "version", 10);
            if (pz != "") c.Datos.Add(new[] { T("Piezas"), pz });
            if (ve != "") c.Datos.Add(new[] { T("Versión"), ve });
            c.Datos.Add(new[] { T("Guardado"), Hace(c.Fecha) });
            res.Add(c);
        }
        return res;
    }

    static void APapelera(string u)
    {
        if (File.Exists(u)) Microsoft.VisualBasic.FileIO.FileSystem.DeleteFile(u, Microsoft.VisualBasic.FileIO.UIOption.OnlyErrorDialogs, Microsoft.VisualBasic.FileIO.RecycleOption.SendToRecycleBin);
        else if (Directory.Exists(u)) Microsoft.VisualBasic.FileIO.FileSystem.DeleteDirectory(u, Microsoft.VisualBasic.FileIO.UIOption.OnlyErrorDialogs, Microsoft.VisualBasic.FileIO.RecycleOption.SendToRecycleBin);
    }

    static Label Parrafo(string texto, float px, Color color, int ancho, Padding margen)
    {
        return new Label { Text = texto, Font = Fuente(px, false), ForeColor = color, AutoSize = true, MaximumSize = new Size(ancho, 0), Margin = margen, UseMnemonic = false };
    }

    // ------------------------------------------------------------ piezas
    class FilaCosa : Pieza
    {
        readonly Cosa c;
        readonly bool sel;
        public FilaCosa(Cosa c, bool sel, Action alElegir)
        {
            this.c = c;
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
            Escribir(g, c.EsBlend ? "B" : (c.Parte == "rigs" ? "r" : "R"), Fuente(14, true), new Rectangle(13, 14, 20, 20), sel ? AMBAR : SUAVE);
            Escribir(g, c.Nombre, Fuente(13, true), new Rectangle(38, 7, Width - 48, 18), TEXTO);
            Escribir(g, c.Sub, Fuente(11, false), new Rectangle(38, 26, Width - 48, 16), SUAVE);
        }
    }

    // los datos de un rig o receta (Autor, Piezas…)
    class FichaCosa : Pieza
    {
        readonly Cosa c;
        public FichaCosa(Cosa c) { this.c = c; BackColor = FONDO; Margin = new Padding(0, 4, 0, 12); Height = 28 + c.Datos.Count * 24; }
        protected override void OnLayout(LayoutEventArgs e)
        {
            base.OnLayout(e);
            int y = 28;
            foreach (var d in c.Datos) y += Alto(d);
            if (Height != y) Height = y;
        }
        int Alto(string[] d) { return Math.Max(24, AltoTexto(d[1], Fuente(12, true), Width - 150) + 8); }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Caja(g, new Rectangle(0, 0, Width - 1, Height - 1), 10, TARJETA, RAYA);
            int y = 14;
            foreach (var d in c.Datos)
            {
                Escribir(g, d[0], Fuente(12, false), new Rectangle(14, y + 3, 116, 18), SUAVE);
                TextRenderer.DrawText(g, d[1], Fuente(12, true), new Rectangle(134, y + 3, Width - 150, Alto(d) - 4), TEXTO, TextFormatFlags.NoPrefix | TextFormatFlags.WordBreak);
                y += Alto(d);
            }
        }
    }

    // ------------------------------------------------------------ la ventana: apartados
    partial class VentanaRecuperar
    {
        string parte = "tomas";
        List<Cosa> cosas = new List<Cosa>();
        string cosaElegida;
        bool verIdas; // "Ya no están en Studio" empieza cerrado
        readonly Dictionary<string, Button> pestanas = new Dictionary<string, Button>();

        void ArmarPestanas(Panel cab)
        {
            int x = 14;
            foreach (string k in new[] { "tomas", "rigs", "recetas" })
            {
                string p = k;
                var b = Boton("", false);
                b.SetBounds(x, 46, 76, 28);
                b.Click += (a, e) => Ir(p);
                cab.Controls.Add(b);
                pestanas[k] = b;
                x += 78;
            }
        }
        void PintarPestanas()
        {
            foreach (var kv in pestanas)
            {
                bool si = kv.Key == parte;
                kv.Value.Text = kv.Key == "tomas" ? T("Tomas") : (kv.Key == "rigs" ? T("Rigs") : T("Recetas"));
                kv.Value.BackColor = si ? AMBAR : Mezcla(PANEL, TEXTO, 0.07);
                kv.Value.ForeColor = si ? TINTA : TEXTO;
                kv.Value.FlatAppearance.BorderColor = kv.Value.BackColor;
                kv.Value.FlatAppearance.MouseOverBackColor = kv.Value.BackColor;
            }
            l2.Text = parte == "tomas" ? T("Elige una toma para ver sus versiones") : (parte == "rigs" ? T("Tu biblioteca y tus rigs de Blender") : T("Tus recetas y las que te compartan"));
            v1.Text = parte == "tomas" ? T("Todavía no hay nada que recuperar") : (parte == "rigs" ? T("Todavía no tienes rigs guardados") : T("Todavía no tienes recetas"));
            v2.Text = parte == "tomas" ? T("Cuando guardes en rivet o en Blender, tus versiones aparecen aquí.")
                : (parte == "rigs" ? T("Guarda un rig en tu biblioteca desde rivet, o trabájalo en Blender, y aparece aquí.") : T("Guarda una desde el taller de rivet o importa la que te mandaron."));
        }
        public void Ir(string p)
        {
            if (p != "rigs" && p != "recetas") p = "tomas";
            if (p == parte) return;
            parte = p;
            cosaElegida = null;
            verIdas = false;
            aviso.Visible = false;
            Cargar(true);
        }

        void TituloLista(string s)
        {
            izq.Controls.Add(new Label { Text = s.ToUpper(ES), Font = Fuente(10, true), ForeColor = SUAVE, AutoSize = true, MaximumSize = new Size(230, 16), AutoEllipsis = true, Margin = new Padding(10, 12, 0, 3), UseMnemonic = false });
        }
        void CabezaIdas(int n)
        {
            var l = new Label { Text = (verIdas ? "▾  " : "▸  ") + T("Ya no están en Studio") + " (" + n + ")", Font = Fuente(11, true), ForeColor = SUAVE, AutoSize = true, Margin = new Padding(10, 16, 0, 6), Cursor = Cursors.Hand, UseMnemonic = false };
            l.Click += (a, e) => { verIdas = !verIdas; Luego(Pintar); };
            izq.Controls.Add(l);
        }
        // después del clic: Pintar tira el control que lo mandó
        void Luego(Action f) { BeginInvoke(f); }

        void FilasDeTomas(List<TomaR> ts)
        {
            foreach (var g in ts.GroupBy(x => x.LugarNombre))
            {
                TituloLista(g.Key);
                foreach (var x in g)
                {
                    var tx = x;
                    izq.Controls.Add(new FilaToma(tx, tx.Id == elegida, () => { elegida = tx.Id; aviso.Visible = false; Pintar(); }));
                }
            }
        }

        void PintarCosas()
        {
            var c = cosas.FirstOrDefault(x => x.Id == cosaElegida);
            vacio.Visible = c == null;
            if (c == null) vacio.BringToFront();
            int yIzq = izq.VerticalScroll.Value;
            izq.SuspendLayout();
            Vaciar(izq);
            if (parte == "recetas")
            {
                var b = Boton(T("Importar una receta…"), false);
                b.Margin = new Padding(10, 6, 0, 2);
                b.Click += (a, e) => ElegirRecetas();
                izq.Controls.Add(b);
            }
            foreach (var g in cosas.Where(x => x.EnStudio).GroupBy(x => x.Seccion))
            {
                TituloLista(g.Key);
                foreach (var x in g) FilaDe(x);
            }
            var idas = cosas.Where(x => !x.EnStudio).ToList();
            if (idas.Count > 0)
            {
                CabezaIdas(idas.Count);
                if (verIdas) foreach (var x in idas) FilaDe(x);
            }
            Anchos(izq);
            izq.ResumeLayout();
            if (yIzq > 0) izq.AutoScrollPosition = new Point(0, yIzq);

            lista.SuspendLayout();
            Vaciar(lista);
            lTitulo.Text = c == null ? "" : c.Nombre;
            lSub.Text = c == null ? "" : (c.EnStudio ? c.Seccion : T("Este rig ya no está en Studio"));
            if (c != null)
            {
                int w = Math.Max(lista.ClientSize.Width - 60, 200);
                if (c.Descripcion != "") lista.Controls.Add(Parrafo(c.Descripcion, 13, TEXTO, w, new Padding(0, 0, 0, 8)));
                lista.Controls.Add(new FichaCosa(c));
                var bs = new FlowLayoutPanel { FlowDirection = FlowDirection.LeftToRight, WrapContents = true, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, BackColor = FONDO, Margin = new Padding(0, 0, 0, 10) };
                var b1 = Boton(c.EsBlend ? T("Abrir en Blender") : T("Exportar…"), true);
                b1.Click += (a, e) => { if (c.EsBlend) AbrirBlend(c); else Exportar(c); };
                var b2 = Boton(T("Ver en el Explorador"), false);
                b2.Click += (a, e) => { try { Process.Start("explorer.exe", "/select,\"" + c.Archivo + "\""); } catch { } };
                var b3 = Boton(T("Papelera"), false);
                b3.Click += (a, e) => PreguntarTirarCosa(c);
                bs.Controls.Add(b1);
                bs.Controls.Add(b2);
                bs.Controls.Add(b3);
                lista.Controls.Add(bs);
                if (c.Parte == "recetas") lista.Controls.Add(Parrafo(T("Para compartirla, expórtala y manda el archivo. Para copiarla, editarla o cambiarle el nombre, ábrela en el taller de rivet (paso Controles, «Mi biblioteca»)."), 11, SUAVE, w, Padding.Empty));
            }
            Anchos(lista);
            lista.ResumeLayout();
        }
        void FilaDe(Cosa x) { izq.Controls.Add(new FilaCosa(x, x.Id == cosaElegida, () => { cosaElegida = x.Id; aviso.Visible = false; Luego(Pintar); })); }

        void AbrirBlend(Cosa c)
        {
            try { Process.Start(c.Archivo); } catch (Exception e) { Listo(T("No se pudo"), e.Message, false); }
        }
        void Exportar(Cosa c)
        {
            using (var p = new SaveFileDialog { FileName = Limpio(c.Nombre) + Path.GetExtension(c.Archivo), Filter = "*" + Path.GetExtension(c.Archivo) + "|*" + Path.GetExtension(c.Archivo) })
            {
                if (p.ShowDialog(this) != DialogResult.OK || string.Equals(Path.GetFullPath(p.FileName), Path.GetFullPath(c.Archivo), StringComparison.OrdinalIgnoreCase)) return;
                try { File.Copy(c.Archivo, p.FileName, true); Listo(T("Listo: exportado"), T("Guardé una copia donde elegiste. Ya la puedes mandar."), true); }
                catch (Exception e) { Listo(T("No se pudo"), e.Message, false); }
            }
        }
        void ElegirRecetas()
        {
            using (var p = new OpenFileDialog { Multiselect = true, Title = T("Elige las recetas que te mandaron (.receta)"), Filter = "*.receta|*.receta" })
                if (p.ShowDialog(this) == DialogResult.OK && p.FileNames.Length > 0) Importar(p.FileNames);
        }
        // una receta que te mandaron se copia a tu carpeta (solo si de verdad es una receta)
        public void Importar(string[] us)
        {
            int buenas = 0;
            string ultima = null;
            foreach (string u in us)
            {
                var r = LeerJson(u);
                object x;
                if (r == null || !r.ContainsKey("rivetReceta") || !r.TryGetValue("cadenas", out x) || x is string || !(x is IEnumerable)) continue;
                try
                {
                    Directory.CreateDirectory(RECETAS);
                    string n = Limpio(Path.GetFileNameWithoutExtension(u)), dest = Path.Combine(RECETAS, n + ".receta");
                    for (int k = 2; File.Exists(dest); k++) dest = Path.Combine(RECETAS, n + " " + k + ".receta");
                    File.Copy(u, dest);
                    buenas++;
                    ultima = dest;
                }
                catch { }
            }
            if (ultima != null) cosaElegida = ultima;
            if (buenas == us.Length) Listo(T("Listo: receta importada"), T("Ya sale en rivet: en el taller, paso Controles, «Mi biblioteca»."), true);
            else Listo(T("No se pudo importar"), buenas > 0 ? T("Algunos archivos no son recetas de rivet. Las demás sí quedaron.") : T("Ese archivo no es una receta de rivet."), false);
            Cargar();
        }

        void PreguntarTirarCosa(Cosa c)
        {
            aviso.Visible = false;
            string texto = c.EsBlend ? T("Se va a la Papelera de reciclaje; mientras no la vacíes, lo puedes restaurar. Si lo tienes abierto en Blender, ciérralo antes. El rig de Studio no se toca.")
                : T("Se va a la Papelera de reciclaje; mientras no la vacíes, lo puedes restaurar. Lo que ya pusiste en tus juegos no cambia.");
            using (var p = new Pregunta(null, T("¿Mandar «{}» a la Papelera?", c.Nombre), texto, new[] { T("Cancelar"), T("A la Papelera") }, 1))
            {
                p.ShowDialog(this);
                if (p.Elegido != 1) return;
            }
            try
            {
                APapelera(c.Archivo);
                foreach (string u in c.Acompanan) APapelera(u);
                Listo(T("Listo: se fue a la Papelera"), T("«{}» está en la Papelera de reciclaje. Si te equivocaste, sácalo de ahí con «Restaurar».", c.Nombre), true);
            }
            catch (Exception e) { Listo(T("No se pudo"), T("No pude mandarlo a la Papelera:") + " " + e.Message, false); }
            Cargar();
        }

        // tomas que ya no están en Studio, con todas sus copias
        void PreguntarTirarTomas(List<TomaR> ts)
        {
            aviso.Visible = false;
            using (var p = new Pregunta(null, ts.Count == 1 ? T("¿Mandar «{}» a la Papelera?", ts[0].Nombre) : T("¿Mandar {} tomas a la Papelera?", ts.Count),
                T("Se van con todas sus copias y rescates, y también sus .blend. Mientras no vacíes la Papelera de reciclaje, las puedes restaurar."), new[] { T("Cancelar"), T("A la Papelera") }, 1))
            {
                p.ShowDialog(this);
                if (p.Elegido != 1) return;
            }
            string fallo = null;
            foreach (var t in ts)
            {
                if (t.EnStudio) continue;
                try
                {
                    string bl = Path.Combine(RESPALDOS, t.Lugar);
                    foreach (string d in Hallar.Dirs(bl)) if (Hallar.Base(d)[0] == t.Nombre) APapelera(Path.Combine(bl, d));
                    foreach (var v in t.Versiones) if (!v.EsRivet) APapelera(v.Archivo);
                }
                catch (Exception e) { fallo = e.Message; }
            }
            if (fallo != null) Listo(T("No se pudo"), T("No pude mandarlo a la Papelera:") + " " + fallo, false);
            else Listo(T("Listo: se fue a la Papelera"), ts.Count == 1 ? T("«{}» está en la Papelera de reciclaje. Si te equivocaste, sácalo de ahí con «Restaurar».", ts[0].Nombre)
                : T("{} tomas están en la Papelera de reciclaje. Si te equivocaste, sácalas de ahí con «Restaurar».", ts.Count), true);
            Cargar();
        }
    }
}
