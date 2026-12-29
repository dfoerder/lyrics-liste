#!/bin/sh
# DEV-Version (Ordner dev/) als normale Version freigeben: dev/index.html, dev/sw.js und die gemeinfreien
# Lieder (dev/lieder) nach oben kopieren. Beide Dateien sind in beiden Ordnern gleich – DEV erkennt sich zur Laufzeit am Pfad /dev/.
set -e
cd "$(dirname "$0")/.."
cp dev/index.html index.html
cp dev/sw.js sw.js
rm -rf lieder && cp -R dev/lieder lieder
git --no-pager diff --stat -- index.html sw.js
git --no-pager status --short -- lieder | wc -l | xargs echo 'Geänderte Lieder-Dateien/-Ordner:'
echo "Freigegeben. Jetzt committen und pushen."
