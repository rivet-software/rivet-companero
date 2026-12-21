#!/bin/bash
# Compila la app de Mac (chip Apple + Intel) en "compilado/rivet companion.app"
set -euo pipefail
cd "$(dirname "$0")/.."
APP="compilado/rivet companion.app"
rm -rf "$APP" && mkdir -p "$APP/Contents/MacOS"
cp mac/Info.plist "$APP/Contents/"
mkdir -p "$APP/Contents/Resources" && cp mac/recursos/* "$APP/Contents/Resources/" && cp idiomas/companero.json "$APP/Contents/Resources/"
# el nombre de la app en cada idioma (Finder, Launchpad y Spotlight lo muestran en el idioma de la Mac)
for l in en es pt fr it ru; do
  n=$(python3 -c "import json,sys;d=json.load(open('idiomas/companero.json'));print('rivet compañero' if sys.argv[1]=='es' else d['rivet compañero'][sys.argv[1]])" $l)
  mkdir -p "$APP/Contents/Resources/$l.lproj"
  printf '"CFBundleName" = "%s";\n"CFBundleDisplayName" = "%s";\n' "$n" "$n" > "$APP/Contents/Resources/$l.lproj/InfoPlist.strings"
done
swiftc -O -target arm64-apple-macos13.0 mac/main.swift mac/firma.swift mac/video.swift mac/recuperar.swift mac/trabajos.swift mac/idioma.swift -o compilado/arm64
swiftc -O -target x86_64-apple-macos13.0 mac/main.swift mac/firma.swift mac/video.swift mac/recuperar.swift mac/trabajos.swift mac/idioma.swift -o compilado/x86_64
lipo -create compilado/arm64 compilado/x86_64 -output "$APP/Contents/MacOS/rivet-companero"
rm compilado/arm64 compilado/x86_64
xattr -cr "$APP"
codesign --force --sign - "$APP"
echo "listo: $APP"
