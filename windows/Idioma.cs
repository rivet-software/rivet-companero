// rivet compañero (Windows) · idiomas
// Los textos se escriben en español y se buscan en idiomas\companero.json (va metido en el .exe).
// Al abrir por primera vez se usa el idioma de Windows (si no es uno de los 6, inglés). Lo que elijas en
// "Idioma" se guarda en Documentos\rivet\.idioma (lo comparte con la app de Mac).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

static partial class Companero
{
    static readonly string[][] IDIOMAS = {
        new[] { "es", "Español" }, new[] { "en", "English" }, new[] { "pt", "Português" },
        new[] { "fr", "Français" }, new[] { "it", "Italiano" }, new[] { "ru", "Русский" } };
    static Dictionary<string, Dictionary<string, string>> tablaIdiomas;
    static string idiomaActual;
    static Action alCambiarIdioma;

    static bool EsIdioma(string c) { return c != null && IDIOMAS.Any(x => x[0] == c); }

    static Dictionary<string, Dictionary<string, string>> Tabla()
    {
        if (tablaIdiomas != null) return tablaIdiomas;
        tablaIdiomas = new Dictionary<string, Dictionary<string, string>>();
        try
        {
            using (var s = typeof(Companero).Assembly.GetManifestResourceStream("companero.json"))
            using (var r = new StreamReader(s, Encoding.UTF8))
            {
                var j = Json().Deserialize<Dictionary<string, Dictionary<string, string>>>(r.ReadToEnd());
                if (j != null) tablaIdiomas = j;
            }
        }
        catch { }
        return tablaIdiomas;
    }

    static string IdiomaDeLaCompu()
    {
        string c = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName.ToLowerInvariant();
        return EsIdioma(c) ? c : "en";
    }

    static string Idioma
    {
        get
        {
            if (idiomaActual != null) return idiomaActual;
            string env = Environment.GetEnvironmentVariable("RIVET_IDIOMA");
            if (EsIdioma(env)) return idiomaActual = env;
            try
            {
                string g = File.ReadAllText(Path.Combine(CARPETA, ".idioma")).Trim();
                if (EsIdioma(g)) return idiomaActual = g;
            }
            catch { }
            return idiomaActual = IdiomaDeLaCompu();
        }
    }

    static void PonerIdioma(string c)
    {
        if (!EsIdioma(c)) return;
        idiomaActual = c;
        try { Directory.CreateDirectory(CARPETA); File.WriteAllText(Path.Combine(CARPETA, ".idioma"), c); } catch { }
        var a = alCambiarIdioma;
        if (a != null) a();
    }

    static CultureInfo CulturaIdioma()
    {
        string n;
        switch (Idioma)
        {
            case "es": n = "es-MX"; break;
            case "pt": n = "pt-BR"; break;
            case "fr": n = "fr-FR"; break;
            case "it": n = "it-IT"; break;
            case "ru": n = "ru-RU"; break;
            default: n = "en-US"; break;
        }
        try { return new CultureInfo(n); } catch { return CultureInfo.InvariantCulture; }
    }

    // el texto en el idioma elegido. "{}" se cambia, en orden, por cada valor que le pases
    static string T(string s, params object[] v)
    {
        string r = s;
        Dictionary<string, string> x;
        string t;
        if (Idioma != "es" && Tabla().TryGetValue(s, out x) && x.TryGetValue(Idioma, out t) && !string.IsNullOrEmpty(t)) r = t;
        foreach (var a in v)
        {
            int i = r.IndexOf("{}", StringComparison.Ordinal);
            if (i < 0) break;
            r = r.Substring(0, i) + Convert.ToString(a, CultureInfo.InvariantCulture) + r.Substring(i + 2);
        }
        return r;
    }
}
