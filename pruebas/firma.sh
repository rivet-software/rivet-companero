#!/bin/bash
# Prueba la revisión de la firma con las descargas ya firmadas (carpeta en $1), en Mac o en Windows:
# la buena debe decir que es la oficial, y las cambiadas a propósito que no.
set -eu
D=$(cd "$1" && pwd); T=$(mktemp -d); MAL=0
PY=$(command -v python3 || command -v python)
export RIVET_PRUEBA_PUERTO=${RIVET_PRUEBA_PUERTO:-34873}
hola() { # nombre, true|false, programa…
  local n="$1" quiero="$2"; shift 2
  local c="$T/c$RANDOM"; mkdir -p "$c"; local cw="$c"
  command -v cygpath >/dev/null && cw=$(cygpath -m "$c")
  if [ "$1" = PY ]; then shift; "$PY" "$@" "--carpeta=$cw" >/dev/null 2>&1 & else RIVET_PRUEBA="$cw" "$@" >/dev/null 2>&1 & fi
  local p=$! r=""
  for i in $(seq 1 40); do
    if [ -f "$c/.companero.json" ]; then
      local k; k=$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['codigo'])" "$cw/.companero.json")
      r=$(curl -s -m 5 -H "X-Rivet-Codigo: $k" "http://127.0.0.1:$PUERTO/hola" || true)
      [ -n "$r" ] && break
    fi
    sleep 0.5
  done
  kill $p 2>/dev/null || true; wait $p 2>/dev/null || true
  if printf '%s' "$r" | grep -q "\"oficial\": *$quiero"; then echo "✓ $n"; else echo "✗ $n -> $r"; MAL=1; fi
}
if [ "$(uname)" = Darwin ]; then
  PUERTO=$RIVET_PRUEBA_PUERTO
  ditto -x -k "$D/rivet-companion-mac.zip" "$T/buena"
  A="$T/buena/rivet companion.app"
  codesign --verify --strict "$A" && echo "✓ el sello de macOS sigue entero"
  hola "Mac: la oficial" true "$A/Contents/MacOS/rivet-companero"
  cp -R "$T/buena" "$T/texto"; printf ' ' >> "$T/texto/rivet companion.app/Contents/Resources/companero.json"
  hola "Mac: un texto cambiado" false "$T/texto/rivet companion.app/Contents/MacOS/rivet-companero"
  cp -R "$T/buena" "$T/extra"; echo x > "$T/extra/rivet companion.app/Contents/Resources/extra.txt"
  hola "Mac: un archivo de más" false "$T/extra/rivet companion.app/Contents/MacOS/rivet-companero"
  cp -R "$T/buena" "$T/sin"; rm "$T/sin/rivet companion.app/Contents/PkgInfo"
  hola "Mac: sin firma" false "$T/sin/rivet companion.app/Contents/MacOS/rivet-companero"
else
  PUERTO=34873 # la de Windows siempre usa el suyo
  cp "$D/rivet-companion.exe" "$T/buena.exe"
  hola "Windows: la oficial" true "$T/buena.exe"
  # un byte del texto "This program cannot be run in DOS mode": el programa abre igual, la firma ya no vale
  "$PY" -c "import sys;b=bytearray(open(sys.argv[1],'rb').read());i=b.index(b'DOS mode');b[i]=ord('d');open(sys.argv[2],'wb').write(b)" "$(cygpath -m "$T/buena.exe")" "$(cygpath -m "$T/cambiada.exe")"
  hola "Windows: un byte cambiado" false "$T/cambiada.exe"
fi
PUERTO=34873
cp "$D/rivet_companion.py" "$T/buena.py"
AB="$T/buena.py"; AC="$T/cambiada.py"
sed 's/^PUERTO = 34873/PUERTO =  34873/' "$AB" > "$AC"
command -v cygpath >/dev/null && AB=$(cygpath -m "$AB") && AC=$(cygpath -m "$AC")
if [ -z "${SIN_PYTHON:-}" ]; then
  hola "Python: la oficial" true PY "$AB"
  hola "Python: un espacio de más" false PY "$AC"
fi
exit $MAL
