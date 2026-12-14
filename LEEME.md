# rivet compañero

**rivet compañero**, el compañero de **rivet** (el animador para Roblox Studio) guarda respaldos de tus animaciones en tu propia compu.
Un plugin de Roblox no puede escribir archivos en tu disco; este programa chiquito sí.

## Descargar

Bájalo **solo** de aquí, en **Releases**:

- **Mac:** `rivet-companero-mac.zip` → descomprímelo y arrastra `rivet compañero` a Aplicaciones.
- **Windows:** `rivet-companero.exe` → ábrelo con doble clic.
- **Versión con Python** (para quien la prefiera): `rivet_companero.py` → `python3 rivet_companero.py`

La primera vez te muestra un **código de 6 números**. Escríbelo en rivet: *Entregar › Respaldos en tu disco*.
Studio te pedirá permiso para **127.0.0.1**: acepta solo si dice esa dirección.

## Qué hace y qué no

- Solo escucha en **127.0.0.1**: tu propia compu. Nadie de internet ni de tu red puede entrar.
- Solo hace caso a quien tenga tu código.
- Rechaza a las páginas web aunque traigan el código.
- Solo lee y escribe en **Documentos/rivet**. No corre comandos ni abre nada que le pidan.
- Guarda las últimas 30 copias de cada toma.

Cada versión se compila y se ataca a propósito en las máquinas de GitHub antes de publicarse
(`pruebas/ataques.sh`). El código está aquí para que cualquiera pueda revisarlo.

---

**English:** rivet's companion app saves dated backups of your Roblox Studio animations on your own computer.
It only listens on 127.0.0.1, requires a 6-digit pairing code, rejects browser requests, and only touches
the Documents/rivet folder. Download it only from this repository's Releases.
