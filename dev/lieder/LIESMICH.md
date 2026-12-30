# Gemeinfreie Lieder

817 Lieder zum Laden in die App: deutsche und englische Kirchenlieder, deutsche und englische Weihnachtslieder, deutsche, Schweizer
sowie französische und italienische Volkslieder.
Je Lied eine Datei, `katalog.json` ist das Verzeichnis. Gebaut mit `tools/freie_lieder.py`.
Im Ordner `klein` liegen dieselben Lieder ohne Noten (nur Text und Gitarrenakkorde), damit man auch nur das laden kann.

## Noten für MuseScore und andere Notenprogramme

Im Ordner [`musicxml`](musicxml) liegen dieselben Noten einzeln als MusicXML, je Lied und Arrangement eine Datei:
`…-melodie`, `…-2-stimmig`, `…-4-stimmig` (Sopran, Alt, Tenor, Bass) oder `…-3-stimmig`. Urheber, Rechte und Lizenz stehen im Dateikopf.
Die Gitarrenakkorde sind darin nicht enthalten, sie stehen in den JSON-Dateien.

## Urheber und Jahre

Bei jedem Lied stehen unter `credits` der Autor des Textes und der Komponist der Melodie, beim mehrstimmigen Satz auch, von wem er ist,
je mit dem Jahr der ersten Veröffentlichung. Die ganze Tabelle samt Quellen: [`freie_lieder_angaben.tsv`](https://github.com/dfoerder/lyrics-liste/blob/main/tools/freie_lieder_angaben.tsv).

- „unbekannt“: Wir haben keine verlässliche Angabe gefunden. Es wird nichts geraten.
- „um …“, „vor …“: ungefähr. „spätestens …“: Todesjahr oder ältester Druck, den wir kennen.
- „gedruckt …“ bei Volksliedern: Jahr des ältesten Drucks, den unsere Quelle nennt, oder der Quelle selbst. Das Lied ist meist älter.
- „spätere Form …“: Jahr der Fassung, die heute gesungen wird.
- „unbekannt (aus «…»)“ beim Satz: Das Buch oder die Sammlung, aus der er stammt, nennt niemanden.
- Zweite Stimmen („2-stimmig“) hat Claude (KI) 2026 geschrieben. Das Arrangement „Melodie“ hat keinen eigenen Satz.
- Bei vielen Liedern hat Claude (KI) 2026 auch den Satz „4-stimmig“ geschrieben (Alt, Tenor und Bass nach den Gitarrenakkorden). Wo es
  zur gleichen Melodie einen freien Satz gab, ist dieser übernommen, vor allem von Rudolf Haase aus dem «Anhaltischen Choralbuch digital».

## Rechte

Texte und Melodien sind nach unserer Prüfung in der Schweiz gemeinfrei (Urheber seit mehr als 70 Jahren tot oder
überliefert). In anderen Ländern kann etwas anderes gelten. Quelle und Urheber stehen in jeder Datei unter `rights`.
Zweite Stimmen, Gitarrenakkorde und die 427 so bezeichneten vierstimmigen Sätze sind mit Hilfe von KI neu gesetzt. Bei den Liedern aus dem Gemeinschaftsliederbuch (`gl-…`) stammen die
Akkorde aus dem [Cantara Songrepo](https://github.com/reckel-jm/cantara-songrepo) und sind vereinfacht.

Einzelne Notensätze haben eine Lizenz. Der Vermerk steht beim Lied und muss beim Weitergeben erhalten bleiben:

- **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de)**: Melodien aus dem «Neuen Thüringer Choralbuch digital» und dem
  «Anhaltischen Choralbuch digital» (Namen je Lied). Geändert: nur die Melodie, neu gesetzt; bei den vierstimmigen Sätzen Tonart und Rhythmus angepasst, wo vermerkt.
- **[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.de)**, nicht für kommerzielle Zwecke: Notensätze aus
  [«English Hymns»](https://github.com/magdalenesacredmusic/English-Hymns) von Musicam Ecclesiae. Geändert: in MusicXML übertragen,
  Melodie einzeln, zweite Stimme und Akkorde ergänzt.

Weitere Quellen: Cantara Songrepo, freehymns, Novo Cântico, Wikimedia Commons, Cyber Hymnal, Open Hymnal Project, «Echoes of Grace», Hymnsinger, «Singen im Advent» (Musikpiraten),
«A Collection of Christmas Carols», «Im Röseligarte», «Unsere Schweizerlieder», J.-B. Weckerlin, Liederprojekt, Allgemeines Deutsches Kommersbuch (Wikisource),
Silchers «Volkslieder für vier Männerstimmen» und Wikipedia.

Stimmt ein Vermerk nicht, bitte ein [Issue](https://github.com/dfoerder/lyrics-liste/issues) eröffnen.
