# Gemeinfreie Lieder

704 Lieder zum Laden in die App: Weihnachtslieder, Gesangbuch, Englische Kirchenlieder und Volkslieder.
Je Lied eine Datei, `katalog.json` ist das Verzeichnis. Gebaut mit `tools/freie_lieder.py`.

## Noten für MuseScore und andere Notenprogramme

Im Ordner [`musicxml`](musicxml) liegen dieselben Noten einzeln als MusicXML, je Lied und Arrangement eine Datei:
`…-melodie`, `…-2-stimmig`, `…-satb` (vierstimmig) oder `…-sab` (dreistimmig). Urheber, Rechte und Lizenz stehen im Dateikopf.
Die Gitarrenakkorde sind darin nicht enthalten, sie stehen in den JSON-Dateien.

## Rechte

Texte und Melodien sind nach unserer Prüfung in der Schweiz gemeinfrei (Urheber seit mehr als 70 Jahren tot oder
überliefert). In anderen Ländern kann etwas anderes gelten. Quelle und Urheber stehen in jeder Datei unter `rights`.
Zweite Stimmen und Gitarrenakkorde sind mit Hilfe von KI neu gesetzt.

Einzelne Notensätze haben eine Lizenz. Der Vermerk steht beim Lied und muss beim Weitergeben erhalten bleiben:

- **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de)**: Melodien aus dem «Neuen Thüringer Choralbuch digital» und dem
  «Anhaltischen Choralbuch digital» (Namen je Lied). Geändert: nur die Melodie, neu gesetzt.
- **[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.de)**, nicht für kommerzielle Zwecke: Notensätze aus
  [«English Hymns»](https://github.com/magdalenesacredmusic/English-Hymns) von Musicam Ecclesiae. Geändert: in MusicXML übertragen,
  Melodie einzeln, zweite Stimme und Akkorde ergänzt.

Weitere Quellen: Open Hymnal Project, «Echoes of Grace», Hymnsinger, «Singen im Advent» (Musikpiraten),
«A Collection of Christmas Carols», «Im Röseligarte», «Unsere Schweizerlieder», J.-B. Weckerlin und Liederprojekt.

Stimmt ein Vermerk nicht, bitte ein [Issue](https://github.com/dfoerder/lyrics-liste/issues) eröffnen.
