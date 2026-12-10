#!/bin/sh
# DEV-Version (Ordner dev/) als normale Version freigeben: dev/index.html und dev/sw.js nach oben
# kopieren. Beide Dateien sind in beiden Ordnern gleich – DEV erkennt sich zur Laufzeit am Pfad /dev/.
set -e
cd "$(dirname "$0")/.."
cp dev/index.html index.html
cp dev/sw.js sw.js
git --no-pager diff --stat -- index.html sw.js
echo "Freigegeben. Jetzt committen und pushen."
