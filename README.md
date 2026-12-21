<p align="center"><img src="marca/rivet-portada.png" alt="rivet · tecnología de movimiento" width="720"></p>

# rivet companion (rivet compañero)

**rivet compañero**, el compañero de **rivet** (el animador para Roblox Studio) guarda respaldos de tus animaciones en tu propia compu.
Un plugin de Roblox no puede escribir archivos en tu disco; este programa chiquito sí.

## Descargar

Bájalo **solo** de aquí, en **Releases**:

- **Mac:** `rivet-companion-mac.zip` → descomprímelo y arrastra `rivet companion` a Aplicaciones (en tu Mac se ve con su nombre en tu idioma).
- **Windows:** `rivet-companion.exe` → ábrelo con doble clic.
- **Versión con Python** (para quien la prefiera): `rivet_companion.py` → `python3 rivet_companion.py`
- **Addon de Blender** (opcional): `rivet_blender.zip` → en Blender, *Edit › Preferences › Get Extensions › Install from Disk…* y elige el .zip sin descomprimir. Necesita Blender 4.2 o más nuevo.

### La primera vez que lo abres

rivet todavía no paga firma de Apple ni de Microsoft, así que tu compu te va a avisar una vez:

- **Mac:** al abrirlo dice que no se puede comprobar. Ve a **Ajustes del Sistema › Privacidad y seguridad**,
  baja hasta el aviso de `rivet companion` y dale **Abrir de todos modos**.
- **Windows:** sale "Windows protegió tu PC". Dale **Más información › Ejecutar de todas formas**.

Si quieres asegurarte de que es el oficial, mira abajo en *Comprobar que es el oficial*.

La primera vez te muestra un **código de 6 números**. Escríbelo en rivet: *Conexiones › rivet compañero* (en el menú de inicio, no necesitas abrir una toma).
Studio te pedirá permiso para **localhost** (con un número de puerto): acepta solo si dice esa dirección. Es tu propia compu.

## Qué hace y qué no

- Solo escucha en tu propia compu (**localhost**, 127.0.0.1). Nadie de internet ni de tu red puede entrar.
- Solo hace caso a quien tenga tu código.
- Rechaza a las páginas web aunque traigan el código.
- Solo lee y escribe en **Documentos/rivet**. No corre comandos ni abre nada que le pidan.
- Guarda las últimas 30 copias de cada toma.

Cada versión se compila y se ataca a propósito en las máquinas de GitHub antes de publicarse
(`pruebas/ataques.sh`). El código está aquí para que cualquiera pueda revisarlo.

## Comprobar que es el oficial

**La app y el addon se revisan solos.** Cada descarga trae la firma de rivet. Al abrirse, comparan sus propios archivos
con esa firma: si alguien les cambió algo, o la copia no salió de aquí, te lo dicen antes de pedirte cualquier permiso, y
rivet también te avisa. Quien cambia el código podría quitar esa revisión, así que si tienes dudas compruébalo desde afuera:

Las descargas las compila GitHub solito, a la vista de todos, a partir de este código. Cada versión trae:

- `SHA256SUMS.txt`: la huella de cada archivo. Si tu archivo da otra huella, no es el oficial.
- Una **constancia de origen** firmada por GitHub. Con [GitHub CLI](https://cli.github.com):
  `gh attestation verify rivet-companion-mac.zip --repo rivet-software/rivet-companero`
  Si dice que todo bien, ese archivo salió de este repositorio y nadie lo cambió.

## Licencia

Código a la vista: puedes leerlo, auditarlo y compilarlo para comprobarlo, y usar la app gratis.
No puedes repartir copias ni versiones cambiadas. El addon de Blender es GPL 3 (Blender lo exige),
pero el nombre y el logo de rivet no se pueden usar en copias. Lee [LICENSE.md](LICENSE.md).

---

**English:** rivet's companion app saves dated backups of your Roblox Studio animations on your own computer.
It only listens on your own computer (localhost, 127.0.0.1); Studio asks permission for localhost. It requires a 6-digit pairing code, rejects browser requests, and only touches
the Documents/rivet folder. Download it only from this repository's Releases. Every release includes SHA256SUMS.txt and a GitHub build
attestation (`gh attestation verify <file> --repo rivet-software/rivet-companero`).
Source-available: you may read, audit and build it, and use it for free, but not redistribute it or modified
versions (see LICENSE.md). The Blender add-on is GPL-3.0-or-later, as Blender requires; the rivet name and logo are not. Unsigned for now: on Mac use System Settings › Privacy & Security › Open Anyway;
on Windows, More info › Run anyway.
The companion and the Blender add-on come in English, Spanish, Portuguese, French, Italian and Russian: they pick your
language on their own and you can change it (companion: Language menu; add-on: its preferences).

## rivet · Blender (addon)

`blender/rivet_blender.zip` es el addon que conecta Blender con rivet en tu propia compu (localhost, puerto 34875). Studio te pide permiso para localhost: acéptalo.
Instálalo en Blender 4.2 o más nuevo: Edit › Preferences › Get Extensions › flechita de arriba › Install from Disk.
El panel sale en la vista 3D › barra lateral (N) › pestaña rivet. En rivet: Conexiones › Blender.

- Mandar tu toma a Blender, traerla de regreso, o "En vivo" para los dos lados: lo que cambias en Blender
  llega solo a rivet, y lo que cambias en rivet (también Ctrl+Z) llega solo a Blender.
- Armar en Studio tu rig de Blender (+ › Rig de Blender): huesos, controles con su forma, IK (también de cadena larga),
  límites y drivers sencillos (giran igual que en Blender).
- Tu malla de verdad: en Blender, rivet › Exportar malla para Studio (.fbx); en Studio, Import 3D y
  Entregar › Blender en vivo › Poner la malla elegida en su rig. Se alinea sola y cada hueso sigue a su parte.
- Vestir con lo de Studio: el glTF/OBJ que exportas de Studio se pega a los huesos (solo lo que Roblox deja exportar).

`blender/BlenderVivo.lua` es la copia del módulo del plugin que habla con el addon.
