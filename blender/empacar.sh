#!/bin/sh
# Arma rivet_blender.zip (el que se instala en Blender) con lo que hay en rivet_blender/.
# Correr en cada versión del addon: el zip se había quedado en la 1.11.34. Se detiene si las dos versiones no coinciden.
set -e
cd "$(dirname "$0")"
m=$(sed -n 's/^version = "\(.*\)"/\1/p' rivet_blender/blender_manifest.toml)
i=$(sed -n 's/^    "version": (\([0-9]*\), \([0-9]*\), \([0-9]*\)),/\1.\2.\3/p' rivet_blender/__init__.py)
[ "$m" = "$i" ] || { echo "Versiones distintas: manifest $m, __init__ $i"; exit 1; }
rm -f rivet_blender.zip
zip -r -X -q rivet_blender.zip rivet_blender -x '*__pycache__*' '*.DS_Store'
# con la llave de rivet a la mano (solo quien publica) sale firmado; si no, GitHub lo firma al publicar la versión
if [ -f "$HOME/.rivet/firma-privada.pem" ]; then python3 ../firma/firmar.py firmar rivet_blender.zip; fi
echo "rivet_blender.zip $m"
