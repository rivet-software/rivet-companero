#!/bin/bash
# Prueba un compañero que ya está corriendo en 127.0.0.1:34873 con su carpeta en $1.
# Revisa que haga su trabajo y que rechace todo lo que no debe. Sale con error si algo falla.
set -u
CARPETA="$1"
U=http://127.0.0.1:${RIVET_PRUEBA_PUERTO:-34873}
PY=$(command -v python3 || command -v python)
# esperar a que el compañero esté listo (hasta 20 s)
for i in $(seq 1 40); do
  [ -f "$CARPETA/.companero.json" ] && curl -s -m 2 -o /dev/null $U/hola && break
  sleep 0.5
done
C=$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['codigo'])" "$CARPETA/.companero.json")
MAL=0
TMP=$(mktemp -d)

pide() { curl -s -m 15 "$@"; }
espera() { # nombre, texto que debe aparecer, respuesta
  if printf '%s' "$3" | grep -q "$2"; then echo "✓ $1"; else echo "✗ $1 -> $3"; MAL=$((MAL+1)); fi
}
K="X-Rivet-Codigo: $C"

espera "sin código se rechaza"        '"codigo"'    "$(pide $U/hola)"
espera "código malo se rechaza"       '"codigo"'    "$(pide -H 'X-Rivet-Codigo: 000000' $U/hola)"
espera "con código contesta"          'rivet-companero' "$(pide -H "$K" $U/hola)"
espera "página web (Origin)"          '"navegador"' "$(pide -H "$K" -H 'Origin: https://malo.com' $U/hola)"
espera "página web (Sec-Fetch)"       '"navegador"' "$(pide -H "$K" -H 'Sec-Fetch-Site: cross-site' $U/hola)"
espera "dirección falsa (Host)"       '"host"'      "$(pide -H "$K" -H 'Host: malo.com:34873' $U/hola)"
espera "OPTIONS da 403"               '403'         "$(pide -o /dev/null -w '%{http_code}' -X OPTIONS $U/hola)"

R=$(pide -H "$K" -d '{"lugar":"123","toma":"Prueba","motivo":"prueba","datos":{"n":"Prueba","claves":[1,2,3]}}' $U/respaldo)
espera "guardar un respaldo"          '"ok": *true'   "$R"
pide -H "$K" -d '{"lugar":"../..","toma":"../../etc","datos":{}}' $U/respaldo >/dev/null
espera "../ no sale de la carpeta"    'no'          "$(ls "$CARPETA/.." | grep -qx etc && echo si || echo no)"

L=$(pide -H "$K" -d '{"lugar":"123"}' $U/lista)
RUTA=$(printf '%s' "$L" | "$PY" -c "import json,sys;print(json.load(sys.stdin)['respaldos'][0]['ruta'])")
espera "la lista lo encuentra"        'Prueba'      "$RUTA"
espera "traer lo devuelve igual"      '"claves"'    "$(pide -H "$K" -d "{\"ruta\":\"$RUTA\"}" $U/traer)"
espera "traer fuera de la carpeta"    '"ok": *false'  "$(pide -H "$K" -d '{"ruta":"../../../../etc/hosts.json"}' $U/traer)"
espera "traer el archivo del código"  '"ok": *false'  "$(pide -H "$K" -d '{"ruta":"../.companero.json"}' $U/traer)"
espera "archivo .sh se rechaza"       '"tipo"'      "$(pide -H "$K" -d '{"nombre":"x.sh","contenido":"rm"}' $U/archivo)"
espera "archivo .bat se rechaza"      '"tipo"'      "$(pide -H "$K" -d '{"nombre":"x.bat","contenido":"del"}' $U/archivo)"
espera "archivo .py se guarda"        '"ok": *true'   "$(pide -H "$K" -d '{"nombre":"Pelea.py","contenido":"print(1)"}' $U/archivo)"
pide -H "$K" -d '{"nombre":"../../Fuera.py","contenido":"x"}' $U/archivo >/dev/null
espera ".py con ../ queda adentro"    'no'          "$(ls "$CARPETA/.." | grep -qx Fuera.py && echo si || echo no)"

"$PY" -c "import json;print(json.dumps({'lugar':'x','toma':'grande','datos':{'s':'a'*5000000}}))" > "$TMP/g.json"
espera "respaldo de 5 MB"             '"ok": *true'   "$(pide -H "$K" --data-binary @"$TMP/g.json" $U/respaldo)"
"$PY" -c "import sys;sys.stdout.write('{\"lugar\":\"x\",\"datos\":\"'+'a'*70000000+'\"}')" > "$TMP/g2.json"
espera "70 MB se rechaza"             'grande\|413\|^$\|"ok": *false' "$(pide -H "$K" --data-binary @"$TMP/g2.json" $U/respaldo)"

# respaldos de antes (sueltos en la carpeta de la toma): se acomodan solos en su subcarpeta
mkdir -p "$CARPETA/respaldos/x/vieja"
echo '{"toma":"vieja","datos":{}}' > "$CARPETA/respaldos/x/vieja/2020-01-01 10.00.00.000 automatica.json"
echo '{"toma":"vieja","datos":{}}' > "$CARPETA/respaldos/x/vieja/2020-01-01 09.00.00.000.json"
for i in $(seq 1 33); do pide -o /dev/null -H "$K" -d '{"lugar":"x","toma":"muchas","tipo":"guardado","datos":{}}' $U/respaldo; done
for i in $(seq 1 13); do pide -o /dev/null -H "$K" -d '{"lugar":"x","toma":"muchas","tipo":"automatica","datos":{}}' $U/respaldo; done
for i in $(seq 1 12); do pide -o /dev/null -H "$K" -d '{"lugar":"x","toma":"muchas","tipo":"critica","datos":{}}' $U/respaldo; done
pide -o /dev/null -H "$K" -d '{"lugar":"x","toma":"muchas","tipo":"../../raro","datos":{}}' $U/respaldo
M="$CARPETA/respaldos/x/muchas"
espera "guardados: quedan 30"         '^30$'        "$(ls "$M/Guardados" | wc -l | tr -d ' ')"
espera "automáticos: quedan 10"       '^10$'        "$(ls "$M/Automáticos" | wc -l | tr -d ' ')"
espera "críticos: quedan 10"          '^10$'        "$(ls "$M/Críticos" | wc -l | tr -d ' ')"
espera "nada suelto en la toma"       '^0$'         "$(ls "$M" | grep -c '\.json$')"
LX=$(pide -H "$K" -d '{"lugar":"x"}' $U/lista | sed 's#\\/#/#g')
espera "la lista dice el tipo"        '"tipo": *"automatica"' "$LX"
espera "los viejos se acomodaron"     'vieja/Automáticos/2020-01-01 10.00.00.000.json' "$LX"
espera "viejo sin tipo = guardado"    'vieja/Guardados/2020-01-01 09.00.00.000.json' "$LX"
espera "traer sin subcarpeta: no"     '"ok": *false' "$(pide -H "$K" -d '{"ruta":"x/muchas/2020.json"}' $U/traer)"
espera "traer subcarpeta inventada"   '"ok": *false' "$(pide -H "$K" -d '{"ruta":"x/muchas/Otra/a.json"}' $U/traer)"

# probar muchos códigos: después de 5 malos hay que esperar, aunque el siguiente sea el bueno
for i in 1 2 3 4 5; do pide -H 'X-Rivet-Codigo: 11111'$i $U/hola >/dev/null; done
espera "muchos códigos malos: espera"  '"espera"'    "$(pide -H "$K" $U/hola)"
sleep 2.5
espera "después de esperar: entra"     '"ok": *true' "$(pide -H "$K" $U/hola)"

rm -rf "$TMP"
echo
if [ $MAL -eq 0 ]; then echo "Todo bien"; else echo "$MAL pruebas fallaron"; exit 1; fi
