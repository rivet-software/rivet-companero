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

## rivet para Blender (addon)

`blender/rivet_blender.zip` es el addon que conecta Blender con rivet en tu propia compu (127.0.0.1, puerto 34875).
Instálalo en Blender 4.2 o más nuevo: Edit › Preferences › Get Extensions › flechita de arriba › Install from Disk.
El panel sale en la vista 3D › barra lateral (N) › pestaña rivet. En rivet: Entregar › Blender en vivo.

- Mandar tu toma a Blender, traerla de regreso, o "En vivo" para los dos lados: lo que cambias en Blender
  llega solo a rivet, y lo que cambias en rivet (también Ctrl+Z) llega solo a Blender.
- Armar en Studio tu rig de Blender (+ › Rig de Blender): huesos, controles con su forma, IK (también de cadena larga),
  límites y drivers sencillos (giran igual que en Blender).
- Tu malla de verdad: en Blender, rivet › Exportar malla para Studio (.fbx); en Studio, Import 3D y
  Entregar › Blender en vivo › Poner la malla elegida en su rig. Se alinea sola y cada hueso sigue a su parte.
- Vestir con lo de Studio: el glTF/OBJ que exportas de Studio se pega a los huesos (solo lo que Roblox deja exportar).

`blender/BlenderVivo.lua` es la copia del módulo del plugin que habla con el addon.
