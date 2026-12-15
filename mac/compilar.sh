#!/bin/bash
# Compila la app de Mac (chip Apple + Intel) en "compilado/rivet compañero.app"
set -euo pipefail
cd "$(dirname "$0")/.."
APP="compilado/rivet compañero.app"
rm -rf "$APP" && mkdir -p "$APP/Contents/MacOS"
cp mac/Info.plist "$APP/Contents/"
mkdir -p "$APP/Contents/Resources" && cp mac/recursos/* "$APP/Contents/Resources/" && cp idiomas/companero.json "$APP/Contents/Resources/"
swiftc -O -target arm64-apple-macos13.0 mac/main.swift mac/video.swift mac/recuperar.swift mac/idioma.swift -o compilado/arm64
swiftc -O -target x86_64-apple-macos13.0 mac/main.swift mac/video.swift mac/recuperar.swift mac/idioma.swift -o compilado/x86_64
lipo -create compilado/arm64 compilado/x86_64 -output "$APP/Contents/MacOS/rivet-companero"
rm compilado/arm64 compilado/x86_64
xattr -cr "$APP"
codesign --force --sign - "$APP"
echo "listo: $APP"
