# CLAUDE.md

Hinweise für Claude Code (claude.ai/code) zur Arbeit in diesem Repository.

## Projekt

**Lyrics-Liste** — eine PWA zum Anzeigen und Drucken von Liedtexten für die
Familienandachten einer Familie (privater Gebrauch).

Kernidee: Die App ist **beim Aufruf leer** (öffentlich nur eine leere Hülle). Lieder
kommen über Lieder-Dateien: vom Besitzer auf seinem Mac erstellt (`tools/lieder.py`,
Vorlage `lieder-prompt.md`) oder von Familienmitgliedern aus der App weitergegeben.

Entscheid des Besitzers (13.10.2026, Familiengebrauch nach Art. 19 URG):
- **Bearbeiten und neu anlegen** in der App ist erlaubt, für alle in der Familie. Die
  Änderung bleibt auf dem Gerät (`edited: true`, neue Lieder mit id `app-…`).
- **Weitergeben** aus der App ist erlaubt, aber nur als Datei über das Teilen-Fenster an
  selbst gewählte Empfänger (WhatsApp-Familiengruppe). Kein Upload, kein öffentlicher Link,
  kein Server (Ausnahme: gemeinfreie Lieder zum Laden, siehe Architektur), keine Suche im Netz oder KI-Dienst – Texte gehen nur von Gerät zu Gerät.
- **Liederheft für Gäste** (Entscheid 18.12.2026): Startseite ⋯ → „📖 Liederheft für Gäste“ (oder seit 1.1.2027 in der geöffneten Liste ⋯, dann steht die Liste fest: `fixedSel`) →
  `ShareChooser` (`mode` `book`, Häkchen „Mit Gitarrenakkorden“, „Mit Noten“) → `ShareRights` (Rechte-Kategorien) → `songbookPdf`: ein PDF mit Inhaltsverzeichnis, je Lied
  eine neue Seite (je Lied die auf dem Gerät gewählte Version/Arrangement/Akkorde `loadSelection` und Tonart `lyrics-tonart`;
  Akkorde transponiert; Noten: MusicXML über `musicXmlPages` in der gewählten Tonart ohne ausgeblendete Stimmen, nur wenn kein
  MusicXML da ist das Notenbild `scores` im Original – Entscheid 19.12.2026; Noten stehen vor dem Liedtext (zugeschnitten mit
  `trimCanvas`, ohne OSMD-Titel, Tonart in der Unterzeile „Noten in D-Dur“), in der HTML als `<img>`; Listen mit „Eigene Sortierung“ in ihrer Reihenfolge, sonst alphabetisch; `SongbookDialog` zeigt
  „wird erstellt …“), gezeichnet mit `sheetPages`/`sheetRows` (wie `chordSheetToPdf`), zum Ausdrucken; dazu dasselbe als
  `.html` zum Lesen auf dem Handy (`songbookHtml`: ohne JavaScript, Schriftgrösse über versteckte Radio-Knöpfe `#fs1–5` + CSS `~ main` (5 Stufen, oben klebende Leiste „Schrift“), jedes Lied ein aufklappbares `<details>` – Sprungmarken gehen in der WhatsApp-Vorschau nicht –, Akkorde per CSS,
  hell/dunkel) → `SongbookDialog`: Auswahl „Zum Lesen auf dem Handy (HTML)“, „Zum Ausdrucken (PDF)“ oder „Zum Bearbeiten in
  Word (DOCX)“, es wird nur die gewählte Datei geteilt.
  **Arrangement und Akkorde wählen** (Entscheid 1.1.2027, `BookChoices`): letzter Schritt nach `ShareRights` (damit nur Erlaubtes zur Wahl
  steht), nur wenn ein Lied mehrere Arrangements mit Noten bzw. mehrere Akkord-Varianten hat (`bookOptions`); Vorgabe = Auswahl der
  Liedansicht, sonst das erste Arrangement mit Noten. Gilt nur für dieses Heft (`picks`, nicht gespeichert), für HTML, PDF und Word.
  **Word-Datei** (Entscheid 1.1.2027, `songbookDocx`): eigener Schreiber über `zipBlob`, ohne Bibliothek. Formatvorlagen (Lied =
  Überschrift 1, selbst nummeriert, neue Seite), Inhaltsverzeichnis als Feld, Noten als Bild; Akkorde als eigene Zeile über dem
  Text mit Tabulatoren an der Silbe (Masse aus `sheetRows`, Schrift Arial). Chrome/Android lädt sie herunter statt zu teilen.
  **Speicher** (30.12.2026): iOS bricht ab, wenn zu viele Zeichenflächen offen sind. `sheetPages` nutzt eine einzige Fläche und verpackt jede Seite
  sofort als JPEG (`canvasJpeg`, `pagesToPdf`), Noten werden je Lied gezeichnet und gleich freigegeben (`prepare`, `freeCanvas`); Fortschritt und Abbrechen im Dialog.
  Gäste brauchen keine App. Ein Gäste-Link mit den Liedern in der Adresse (`#lieder=…`) wurde probiert und verworfen:
  WhatsApp kürzt lange Links. Eine HTML-Datei mit der App läuft in der WhatsApp-Vorschau (iOS) nicht.
  **QR-Code für Gäste** (Entscheid 1.1.2027, `QrDialog`, `openQr`): für Leute ohne WhatsApp-Kontakt. Die App lädt weiterhin **nichts** hoch: Der Nutzer
  lädt das PDF selbst hoch (WeTransfer: Link verfällt von selbst) und setzt den Link ein; `qrMatrix` rechnet den Code auf dem Gerät (eigener Code,
  Stufe M, Version 1–20), `qrSheet` zeichnet das A4-Blatt (PDF/PNG). Wege: „Liederheft ist bereit“ und Liste ⋯. Der Link wird nicht gespeichert.
- **Teilen in Chrome/Android** (26.12.2026): Chrome teilt nur bestimmte Dateiarten; bei `.json`, `.mid`, `.musicxml` sagt
  `canShare` Ja, `share()` scheitert mit `NotAllowedError`. `shareBlocked` erkennt das → `downloadFiles` und Hinweis
  `savedNotice` (Backup, „Exportieren“). Lieder-Dateien heissen auf Android `.txt` (gleicher Inhalt), damit das
  Teilen-Fenster geht; die Dateiauswahl nimmt `.json` und `.txt`, auf Android ohne Filter.
- Ein **Import führt zusammen**: neue Lieder kommen dazu, gleiche ids werden durch die
  Fassung aus der Datei ersetzt, alles andere bleibt. Jede Textfassung hat einen Zeitstempel
  `updated` (UTC `JJJJ-MM-TTThh:mm:ssZ`, unter dem Text als „Textstand …“). Ist die Fassung
  auf dem Gerät neuer (oder selbst bearbeitet ohne Zeitstempel), fragt `ImportDialog` je Lied,
  welche bleibt (`analyzeImport`, `mergeCollection(…, keepDeviceIds)`). `lieder.py` setzt
  `updated` beim Aufnehmen und bei geändertem Text/Angaben; `uebernehmen` übergeht bei
  `--alle` Lieder, deren Mac-Fassung neuer ist. Der Export-Vergleich ignoriert `updated`. Gelöschtes verschwindet deshalb
  nicht durch einen Import, nur über ⋯ → „Alle Lieder entfernen“ oder „Lied löschen“.
- **Import mit gleichem Titel** (Entscheid 28.12.2026): Hat ein Lied der Datei eine unbekannte id, aber denselben Titel wie
  ein Lied auf dem Gerät (`titleKey`: ohne Gross/klein, Satzzeichen, Apostroph), wird es kein zweites Lied, sondern eine neue Version
  des vorhandenen (`matchByTitle` → `splitImport` → `addVersions`). `ImportDialog` zeigt es je Lied, umstellbar auf „Eigenes
  Lied“ (`choice`). **Ähnliche** Lieder (Tippfehler, Zusatz, verlängerter Titel: `similarTitle`; gleicher Textanfang:
  `similarStart`) bleiben ohne Wahl eigene Lieder, der Dialog fragt aber nach. Stehen beide ids in der Datei, bleiben es zwei Lieder. Die Version trägt `from: {id, name, updated}`:
  nochmals importieren verdoppelt nichts, eine neuere Datei erneuert sie, und ein Import des Hauptliedes ohne sie lässt sie
  stehen (`completePartial`). Dazu eigene `rights` (ohne Angabe `unklar`, wenn das Hauptlied Rechte hat) und `writers`, wenn
  anders; `versionRights` = Rechte der Version, sonst des Liedes (Weitergeben filtert je Version, Editor zeigt die Felder nur
  dort). Listen der Datei zeigen auf das vorhandene Lied. `lieder.py` reicht diese Felder und `credits`
  durch (`_rest`, `VERSION_FIELDS`); fehlen sie in einer Datei, bleiben sie beim `uebernehmen` wie auf dem Mac (`keep_fields`).
- **Papierkorb:** Löschen (Lied, Liste mit Liedern, Alle Lieder entfernen) verschiebt Lieder nach
  `collection.trash` (`trashSongs`, merkt Listen-Zugehörigkeit). Startseite ⋯: „Gelöschte
  wiederherstellen“ (`RestoreDialog`/`restoreSongs`, setzt Lieder an ihre Stelle zurück, legt
  mitgelöschte mitgeschickte Listen neu an) und „Gelöschte endgültig entfernen“. Kommt ein
  gelöschtes Lied mit einer Lieder-Datei, verlässt es den Papierkorb.
- **Backup** (Entscheid 25.12.2026, getrennt vom Weitergeben): Startseite ⋯ → „💾 Backup erstellen“ (`backupFile`,
  über `shareFiles` ohne Begleittext, z.B. in iCloud Drive) sichert alles auf dem Gerät in `lieder-backup-….json`:
  `{type: "lyrics-liste-backup", version: 1, created, app, collection (samt trash, Tags, edited), myLists, favorites,
  settings}`; `settings` = Rohwerte aus `localStorage` der Schlüssel in `backupKeys()` – **neue Einstellungen dort
  ergänzen** (je Lied gespeicherte auch in `backupSongKeys()`). Bug-Melder-Daten gehören nicht dazu. „⏪ Backup einlesen“ und
  „Lieder importieren“ nehmen dieselbe Dateiauswahl, `isBackup` erkennt die Art. `BackupDialog`: „Nur Fehlendes ergänzen“
  (`addFromBackup`: Vorhandenes bleibt unverändert, auch gelöschte Lieder aus dem Backup kommen zurück) oder „Alles auf diesen
  Stand zurücksetzen“ (mit Rückfrage und „Zuerst den jetzigen Stand sichern“); leeres Gerät: nur „Einlesen“.

**Mitgeschickte Listen** (aus einer Lieder-Datei, `collection.lists`) darf jeder auf seinem Gerät
ändern wie eigene (Entscheid 15.11.2026): Lieder hinzufügen/entfernen/verschieben, umbenennen,
löschen; sie erscheinen auch in „Zu Liste hinzufügen“ (`ListChooser` bekommt `allLists`). Eine
Änderung setzt `edited: true` und `updated` (`updateSharedList`). Kommt die Liste mit einem
Import anders wieder, fragt `ImportDialog` je Liste, welche Fassung bleibt (`analyzeImport` →
`listConflicts`, `sameList`, `mergeCollection(…, keepListIds)`). Eine gelöschte mitgeschickte Liste
kommt mit dem nächsten Import zurück. Beim Weitergeben werden `edited`/`own`/`shared` entfernt.

**Sortierung** (Entscheid 25.12.2026): Lieder stehen überall **alphabetisch**, auch in eigenen und mitgeschickten Listen,
Favoriten, Druck und Liederheft (`listSongs`). Je Liste gibt es im Menü ⋯ die Option „Eigene Sortierung“ (`toggleCustom`,
Feld `custom: true` an der Liste; Favoriten: `localStorage` `lyrics-favoriten-sortierung`), nur dann gibt es die Pfeile ↑ ↓
und die Lieder sind nummeriert (`songNumbers`: Liste, Suche in der Liste, Liedtitel, Druck; das Liederheft nummeriert immer).
`songIds` behält die eigene Reihenfolge auch bei ausgeschalteter Option – wieder einschalten holt sie zurück. `custom` reist
mit der Lieder-Datei und dem Backup mit; `sameList` vergleicht die Reihenfolge nur bei eigener Sortierung.

**Strophen je Liste** (Entscheid 1.1.2027): Lied aus einer eigenen oder mitgeschickten Liste öffnen, ⋯ → „✂ Strophen auswählen“ (`PartsDialog`).
Gespeichert an der Liste: `parts = {Lied-id: {v: Version, n: Anzahl Teile, off: [weggelassene Teile, ab 0]}}`, Teil = Block zwischen Leerzeilen
(`splitParts`); das Lied bleibt ganz. `withParts` kürzt Text und Akkorde in Liedansicht (mit „Ganzes Lied zeigen“), Liste, Druck, Liederheft und
Export der Liste; Noten, Üben, Bearbeiten und der Export aus dem Lied bleiben beim ganzen Lied. Passt Version oder Anzahl Teile nicht mehr, wird
das ganze Lied gezeigt. Reist mit Lieder-Datei (`parseParts`), Backup und Listenkopie mit, zählt in `sameList`; Lied aus der Liste nehmen
vergisst die Auswahl. Nicht bei Favoriten, Tags und „Alle Lieder“. `lieder.py` kennt `parts` nicht.

**Rechte** (Entscheid 25.12.2026): `rights = {status?, note?}` am Lied (Text und Melodie) und getrennt an jedem Arrangement;
`status` aus `RIGHTS` (gemeinfrei, geschuetzt, eigen, ki, erlaubnis, frei, unklar; gleich in `lieder.py`), `note` frei (© …, CCLI-Nr.).
Eingabe im `SongEditor` (`RightsField`), Anzeige klein unter dem Liedtext. Zweck: wissen, welche Lieder man an wen weitergeben
darf; Hilfetexte je Kategorie in `RIGHTS_HELP` (Schweiz, URG Art. 19/29), Dialog `RightsHelp` („Hilfe“ am Feld und beim Weitergeben);
`RIGHTS_ARR_HELP`: neuer KI-Satz = `ki` „Eigenes Werk, mit Hilfe von KI“, abgeleitet („2-stimmig“) = wie der Chorsatz, abgeschrieben = wie die gedruckten Noten.
**Weitergeben nach Rechten** (alle drei Wege: Startseite, Liste, Lied): `App.share` öffnet `ShareRights` – „Familie, enge Freunde“
(alle Kategorien) oder „Andere Personen“ (`RIGHTS_OTHERS`: gemeinfrei, eigen, ki, frei), danach je Kategorie an-/abwählbar; ohne
Angabe zählt als eigene Kategorie. `filterByRights` lässt Lieder bzw. einzelne Arrangements (samt Akkorden) weg und setzt dann
`partial: true` an Lied/Liste; `completePartial` (Import) und `complete_partial` (`lieder.py uebernehmen`) behalten deshalb, was auf
dem Gerät schon da ist und in der Datei fehlt. Das Liederheft für Gäste
fragt dasselbe (`sel.book`); das Arrangement zählt dort nur mit Häkchen Akkorde/Noten, statt eines gesperrten nimmt es ein erlaubtes.
Reist mit Lieder-Datei und Backup mit, zählt beim Import-Vergleich; ein Arrangement nur mit Rechten bleibt erhalten.
`lieder.py`: flach `rights`/`arrangementRights`, `uebersicht` zeigt sie, `uebernehmen` übernimmt sie (nur wenn die
Datei sie hat).

**Tags** (Entscheid 22.11.2026): Lieder können Tags haben, jeder Tag gehört zu einer
Tag-Kategorie. `collection.tagCategories = [{id, name}]` (id `kat-<slug>`), `collection.tags =
[{id, name, categoryId}]` (id `tag-<kategorie>-<name>`), `song.tags = [Tag-id]`. Startseite:
Abschnitt „Tag-Kategorien“ + „Neue Tag-Kategorie“ → `TagCategoryView` (Tags mit Anzahl, neuer Tag,
Kategorie umbenennen/löschen) → Tag öffnet eine Ansicht wie eine Liste (`activeListId` `tag:<id>`,
`tagView`, nur lesen) mit ⋯ „Als Liste speichern“ (eigene Liste gleichen Namens mit den Liedern,
alphabetisch; gibt es die Liste schon, werden fehlende Lieder angefügt), Tag umbenennen/löschen.
Im Lied ⋯ → „🏷 Tags“ (`TagChooser`: Kategorie wählen oder anlegen, Tags ankreuzen oder anlegen);
Tags stehen im Menü ⋯ unter „🏷 Tags“ (kleine Zeile darunter, `sub`). Taggen ändert weder `edited` noch `updated`. Tags reisen mit der
Lieder-Datei (`shareSongs` gibt nur die benutzten Tags samt Kategorien mit); beim Import werden
Tags je Lied vereinigt (auch wenn die Gerätefassung bleibt), Definitionen nach id ergänzt,
vorhandene (evtl. umbenannte) bleiben. Tag-Funktionen bauen auf `collRef.current` auf.
**Vorgegebene Tags** (`TAG_SEED`): Kategorie „Genre“ mit Worship, Taizé, Kirchengesangbuch,
Traditionell. `seedTags` legt sie auf jedem Gerät einmal an (sobald es eine Sammlung gibt,
fehlende nach Name), Merker `localStorage` `lyrics-tags-vorgaben` = `TAG_SEED_VERSION`; danach
frei änderbar/löschbar. Neue Vorgaben: `TAG_SEED` ergänzen und `TAG_SEED_VERSION` hochzählen.

Erlaubt sind **eigene Listen** der Familienmitglieder: Sie verweisen nur per Lied-id
auf vorhandene Lieder (keine Texte), liegen nur auf dem jeweiligen Gerät und bleiben
bei einem Import erhalten. Deshalb Lied-ids in der Sammlung nie ändern.

## Architektur

**Eine einzige Datei:** `index.html` enthält die gesamte App (React via
Babel-Standalone über CDN, kein Build-Schritt, kein npm).

**Gemeinfreie Lieder zum Laden** (Entscheid 29.12.2026, Ausnahme von „keine Texte im Repo“, nur für Gemeinfreies):
Öffentlicher Ordner `dev/lieder/` (nach der Freigabe auch `lieder/`): `katalog.json` (Angaben ohne Texte) und je Lied
`<sammlung>/<id>.json` (normale Lieder-Datei), dazu die Noten einzeln für MuseScore & Co. in `musicxml/<sammlung>/` (je Version und
Arrangement eine Datei, Urheber und Lizenz im Kopf; die App nutzt sie nicht). Gebaut mit `tools/freie_lieder.py <lieder-datei>…`; Sammlung, Sprache
und Themen je Lied stehen in `tools/freie_lieder.tsv`. Das Skript nimmt nur Lieder, bei denen Lied und alle Arrangements als
`gemeinfrei`, `frei` oder `ki` markiert sind. Private Sammlung und geschützte Lieder gehören nie dorthin. Lizenzvermerke (CC BY 4.0,
CC BY-NC 4.0) in den Rechten nie entfernen, `dev/lieder/LIESMICH.md` nennt die Quellen. Lieder aus dem
Gemeinschaftsliederbuch (Gnadauer Verband, 734 Nummern; 29.12.2026: 104 aufgenommen) haben ids `gl-…`, liegen in `kirchenlieder-de` bzw. `weihnachten-de` und
tragen ihre Nummer im Rechtevermerk; Text, Melodie und Akkorde aus `reckel-jm/cantara-songrepo`, Verzeichnis: evangeliums.net. In der App: Startseite ⋯ → „Kostenfreie
Lieder laden“ (Bezeichnung seit 31.12.2026; Rechte und Listen heissen weiter „gemeinfrei“) (`LibraryView`, `phase` `library`): Sammlung → Lied, Suche (auch „RG 242“), Filter Sprache, Thema,
2. Stimme, vierstimmig, noch nicht geladen. Geladen wird über den normalen Import (`libImport` → `importFromLibrary`), ohne
Rückfrage, ausser bei gleichem/ähnlichem Titel oder neuerer eigener Fassung. Je Sammlung eine Liste „… (gemeinfrei)“; `library`
und `catalogIds` am Import: Lieder des Verzeichnisses werden untereinander nicht als ähnlich gemeldet. Der Service Worker
speichert nur den Katalog, nicht die einzelnen Lieder.
**Umfang beim Laden** (Entscheid 30.12.2026): `LibScope` „Nur Text“ | „Text + Akkorde“ | „Alles“ (`localStorage` `lyrics-laden-umfang`), auf der
Seite, im Lied-Dialog und in der Rückfrage. Für die ersten zwei holt die App die kleinen Dateien `klein/<sammlung>/<id>.json` (ohne Noten,
gebaut von `freie_lieder.py`; das Arrangement mit den Akkorden bleibt nur mit Rechten und Urhebern). So geladene Lieder tragen
`partial: true` (als Version eines vorhandenen Liedes `from.partial`); `libLevels` erkennt daran, was fehlt, der Knopf heisst dann
„Ergänzen“; in der Liedansicht ⋯ „Akkorde und Noten nachladen“ bzw. „Noten nachladen“ (`loadSongRest`). Nie weniger laden, als schon auf dem Gerät ist (`scopeOf`).
**Sammlungen** (Entscheid 29.12.2026): nur noch Deutsche/Englische Kirchenlieder, Deutsche/Englische Weihnachtslieder (samt Advent),
Deutsche, Schweizer (alle Landessprachen) sowie Französische und italienische Volkslieder, ohne Untergruppen; Feines über den Filter
Thema. Neujahrslieder sind Kirchenlieder. `migrateLibLists` stellt die Listen der alten Sammlungen auf den Geräten beim Start um.
**Vierstimmige Sätze** (Entscheid 29.12.2026): `tools/vierstimmig.py` ergänzt „4-stimmig“ bei Liedern, die nur Melodie und 2. Stimme
haben: zuerst ein freier Satz zur gleichen Melodie (`--choralbuch`), sonst gerechnet nach den Akkorden (`ki`, Verfasser „Claude (KI)“);
`--erneuern` rechnet frühere neu. Danach `freie_lieder.py`.

**Kein Einreichen durch andere** (Entscheid 29.12.2026): „Lied einreichen“ (GitHub-Issue mit Prüfung) war kurz in DEV und wurde
vorläufig wieder entfernt, weil zu komplex, auch rechtlich. Nicht ungefragt wieder einbauen; der Stand liegt im Commit 5ea7d1c.

**Urheber und Jahre** (Entscheid 29.12.2026): `credits` an der Version `{text, textYear, melody, melodyYear}` und am Arrangement
`{arranger, year}`, alles freier Text („um 1530“, „unbekannt“). `parseCredits` hält die Feldreihenfolge fest (Import-Vergleich);
Anzeige klein über den Rechten und im Lade-Dialog, Eingabe im `SongEditor` (`CreditField`). Für die gemeinfreien Lieder stehen die
Angaben samt Quelle in `tools/freie_lieder_angaben.tsv` (Zeile je Lied und Version), `freie_lieder.py` trägt sie in Lieder und
MusicXML-Kopf ein und setzt `updated` neu, wenn sich etwas ändert. Nie raten: ohne Quelle „unbekannt“, Schranken als „spätestens …“.

**Sprachen der Oberfläche** (Entscheid 29.12.2026): Deutsch, Englisch, Französisch, Italienisch, gewählt auf der Startseite ⋯ →
„🌐 Sprache“ (`LanguageDialog`, `localStorage` `lyrics-sprache` = `auto`|`de`|`en`|`fr`|`it`; `auto` = Sprache des Geräts, andere
Sprachen → Englisch). Sie hat nichts mit der Sprache der Lieder zu tun. Beim Wechsel lädt die Seite neu, `LANG`/`LOCALE` stehen im `<head>`.
**Jeder neue sichtbare Text gehört in `tl('deutscher Text mit {0}', wert)`** und mit `[en, fr, it]` in `I18N` (im `<head>`; der deutsche
Text ist der Schlüssel, ohne Eintrag bleibt er Deutsch; ganze Sätze statt Satzteile, Einzahl/Mehrzahl getrennt). Prüfen mit
`tools/sprachen_pruefen.py`. Gespeicherte Namen (Standard, 4-stimmig, Sopran, „… (gemeinfrei)“) nie übersetzt speichern, nur mit `tn()`
anzeigen (`tq()` = mit Anführungszeichen), Namen aus `katalog.json` mit `tk()` (`I18N_CATALOG`, bei neuen Gruppen/Themen ergänzen),
feste Wendungen der Urheberangaben mit `tc()`. Freitexte (Rechte-Notizen, eigene Namen) und der Bug-Melder bleiben Deutsch. Tonnamen
`noteName`/`keyLabel`: H (de), B (en), si/Si (fr/it); deutsch geschriebene Akkorde zeigt `respell` ausserhalb von Deutsch englisch
an (H7 → B7), gespeichert bleibt die Schreibweise des Liedes, Eingaben im `ChordEditor` rechnet es zurück.

**Hilfe** (Entscheid 31.12.2026): `HelpView`, 22 Themen in sechs Gruppen (`HELP_GROUPS`) mit Suche, als eigene Ebene über der Seite
(`openHelp(thema)`, darunter bleibt alles stehen, auch ein halb bearbeitetes Lied). Wege: „❓ Hilfe“ im Menü ⋯ (Startseite, Liste, Tags, Lied) und
runder Knopf „?“ (`HelpButton topic`) bei Import, Laden, Weitergeben, Liederheft, Export, Backup, Papierkorb, Stimmen üben, Editor, Akkorden.
Texte in `HELP` (im `<head>`, je Thema de/en/fr/it mit gleich vielen Zeilen; „- “ = Aufzählung). Bezeichnungen aus der App immer als
`[[deutscher I18N-Text]]`, so stimmen sie in jeder Sprache; `tools/sprachen_pruefen.py` meldet solche, die es nicht mehr gibt.
**Ändert sich eine Funktion oder kommt eine dazu, das Hilfethema nachführen.**

**DEV-Version** (Entscheid 10.12.2026): https://dfoerder.github.io/lyrics-liste/dev/ — Ordner `dev/`
mit `index.html` und `sw.js` (beide **gleich** wie oben; DEV erkennt sich zur Laufzeit am Pfad `/dev/`),
eigenem `dev/manifest.webmanifest` („Lyrics DEV“) und `dev/icons/` (Symbol mit „DEV“-Band).
**Ablauf: Änderungen an der App zuerst nur in `dev/index.html` (bzw. `dev/sw.js`) machen und pushen;
der Besitzer testet. Erst nach seinem „passt“ mit `tools/dev_freigeben.sh` nach oben kopieren** (danach
sind beide Dateien wieder gleich). Getrennte Daten: ein Skript ganz oben im `<head>` (`window.IS_DEV`)
leitet in DEV alle `localStorage`-Schlüssel `lyrics-…` auf `lyrics-dev-…` und die IndexedDB
`lyrics-liste` auf `lyrics-liste-dev` um (Patch von `Storage.prototype` / `IDBFactory.prototype.open`),
setzt `html.is-dev` (Band „DEV-VERSION“ oben) und Titel „Lyrics DEV“; `formatVersion` hängt „· DEV“ an.
Service Worker: eigener Cache je Version (`lyrics-liste-v2` / `lyrics-liste-dev-v2`, aus
`registration.scope`); beim Aufräumen werden nur eigene Caches gelöscht (`isOwnCache`) – nicht die der
anderen Version und nicht die anderer Apps auf dfoerder.github.io.

**App-Version:** `APP_VERSION` in `index.html` (Datum `JJJJ-MM-TT`) steht unten auf der
Startseite. Bei jeder Änderung an der App auf das aktuelle Datum setzen, damit man auf den
Geräten sieht, ob die neue Version geladen ist. Mehrere Änderungen am selben Tag: `-2`,
`-3`, … anhängen (Anzeige „5.10.2026 (2)“).

**Offline / PWA:**
- `sw.js` — Service Worker. Cacht App-Shell und die CDN-Bibliotheken beim Install.
  Eigene Dateien: Netz zuerst, offline aus dem Cache. CDN: Cache zuerst.
  **Wenn die CDN-Versionen in `index.html` geändert werden:** `CDN_ASSETS` (beim Install
  geladen) bzw. `LAZY_ASSETS` (erst bei Bedarf, z.B. Notenanzeige, PDF-Leser) in `sw.js`
  anpassen und die Versionsnummer in `CACHE` hochzählen (zurzeit `…-v2`).
- `manifest.webmanifest` + `icons/` — Installierbarkeit (Homescreen)

**Aufbau eines Liedes** (Entscheid 15.12.2026, hierarchisch):
Lied `{id, title, writers, rights?, partial?, tags?, updated?, versions}` → Version `{name, performer, year, lyrics, link?, chords?, arrangements?}`
→ Akkord-Varianten `chords: [{name, chords, capo?}]` (verschiedene Griffschemas; ChordPro, ohne `[..]` genau gleich `lyrics` der
Version) und Arrangements `{name, rights?, musicxml?, voices?, scores?, chords?}` (Noten, Übungsstimmen).
**Akkorde gelten für alle Arrangements der Version** (Entscheid 29.12.2026); nur ein Arrangement mit anderen Harmonien hat eigene
`chords`, sie ersetzen dort die der Version (`chordVariantsOf(v, a)`). `shareChords` bringt jede Version beim Lesen und Speichern in
diese Form: Ohne `chords` an der Version (alter Stand) kommen die Akkorde, die am meisten Arrangements abdecken, an die Version,
abweichende bleiben als eigene. `chords: []` = die Version hat keine, nur einzelne Arrangements. Lieder-Dateien und Backups führen
sie zusätzlich an jedem Arrangement mit (`expandChords`), damit ältere App-Stände sie lesen; `dev/lieder` hat sie nur dort.
Rechte: Akkorde der Version zählen zu den Arrangements, die sie benutzen (`rightsUnits`), und gehen mit, solange eines davon erlaubt ist. Namen je
Ebene eindeutig, fehlt einer = „Standard“ (`DEFAULT_NAME`). So speichert die App (IndexedDB) und so schreibt sie Dateien:
`type: "lyrics-liste-sammlung-v3"`, `version: 3`, `songs:[{id, title, writers, updated?, tags?, versions}]`. Der neue
`type` ist Absicht: ältere App-Stände lehnen solche Dateien ab, statt Lieder ohne Text zu übernehmen. Alte flache Dateien
(`type: "lyrics-liste-sammlung"`, unten) liest die App weiter: `normalizeSong`/`songFromFlat` macht daraus eine Version
„Standard“, Hauptfassung + `arrangements` → Arrangements, die Akkorde kommen an die Version.
Gespeicherte alte Stände rechnet `migrateCollection` beim Laden um. **Bezeichnungen** (Entscheid 29.12.2026): nie „SATB“/„SAB“,
sondern „4-stimmig“/„3-stimmig“ – `plainArrangementName` benennt Arrangements bei jedem Lesen um (auch Dateien und Backups),
`renameStoredArrangements` die gemerkte Auswahl; `lieder.py` ebenso (`plain_name`). Listen, Suche (über alle Versionen: `searchLyrics`,
`searchPeople`), Druck und Startseite sehen je Lied `flatSong(song)` (erste Version/erstes Arrangement/erste Akkorde, flach
wie früher); `App` hält dazu `songs`/`viewColl`, gespeichert und weitergegeben wird `collection.songs` (`exportSong`).
Der Import-Vergleich (`sameContent`) vergleicht Titel, Songwriter und alle Versionen.

**Alte Import-Datei** (`type: "lyrics-liste-sammlung"`, `version: 2`, wird weiter gelesen, z.B. aus `lieder-prompt.md`):
`{type, version, created, lists:[{id, name, songIds, updated?}], tagCategories?:[{id, name}],
tags?:[{id, name, categoryId}], songs:[{id, title, writers,
performer, year, lyrics, updated?, scores?, voices?, link?, chords?, capo?, musicxml?, tags?, arrangementName?, arrangements?}]}` — `lists` optional. `scores` = optionale Liste von
Notenbildern als data-URI (`data:image/gif|png|jpeg;base64,…`), unverändert eingebettet.
`voices` = optionale Übungsstimmen `[{name, midi}]`, `midi` als data-URI
(`data:audio/midi;base64,…`), Reihenfolge Sopran, Alt, Tenor, Bass. Ältere App-Stände
ignorieren das Feld, deshalb bleibt `version: 2`. `link` = optionaler https-Link zum
Anhören (Spotify, YouTube, …), in der Liedansicht als Knopf „▶ Song spielen“; `chords` =
optionale Gitarrenakkorde: derselbe Text wie `lyrics` mit ChordPro-Akkorden („Her[E]bei“),
ohne die `[..]` genau gleich `lyrics` (sonst verworfen); deutsche (H, Fis, fis = Moll) oder
englische Schreibweise; `capo` = Kapodaster-Bund; `musicxml` = optionale Partitur als
MusicXML-Text (Probelauf: die App zeichnet sie statt des Notenbilds, `MusicXmlScore`). **Fassungen**
(Entscheid 13.12.2026, z.B. „4-stimmig“ und „2-stimmig“): `scores`/`voices`/`musicxml` des Liedes sind die
Hauptfassung (Name `arrangementName`, fehlt = „Standard“), weitere in `arrangements = [{name, musicxml?, voices?,
scores?}]` (Namen eindeutig, mind. Noten oder Stimmen). Text und Akkorde gelten für alle Fassungen. Ältere
App-Stände ignorieren das Feld und zeigen die Hauptfassung. Den Link setzt
`lieder.py bearbeiten <id> --link URL` (oder `hinzufuegen --link`), `--link ""` entfernt ihn. Format-Spezifikation für Claude
steht in `lieder-prompt.md`; bei Formatänderungen beide Stellen anpassen.

**Lieder-Sammlung pflegen (auf dem Mac):**
- `tools/lieder.py` — CLI für `privat/familien-lieder.json`: Text aus der
  Zwischenablage formatieren und speichern, Noten anhängen (`--noten`, `noten`;
  GIF/PNG/JPEG unverändert, PDF seitenweise als PNG über `tools/pdf_seiten.swift`,
  dabei wird nur leerer weißer Rand abgeschnitten), Übungsstimmen als MIDI anhängen
  (`stimmen`; Stimme aus dem Dateiende `-s/-a/-t/-b`), Angaben/Listen ändern, Vorschau, Export nach `privat/versand/`. Gibt
  bewusst nie Songtexte oder Bildinhalte aus.
- **Ordner `privat/data`** (mit Unterordnern): je Lied `name.txt` (1. Zeile „Titel,
  Person, Jahr“, Leerzeile, Text; eine Zeile nur mit Link wird zu `link`), `name.pdf` (Noten), `name.mid` (Stimmen, eine Spur je
  Stimme). `lieder.py scan` findet neue/geänderte Lieder, `aus-ordner "<gruppe>"` liest
  eins ein. Was schon eingelesen ist, steht in `privat/data-import.json` (Gruppe → id +
  Prüfsummen); `verknuepfen`/`ignorieren` pflegen das. Unterordner `alt`/`mp3` werden
  übergangen.
- Fehlt die `.mid`: PDF mit Audiveris (installiert, `-batch -export`) erkennen,
  `tools/mxl_zu_stimmen.py` repariert typische Erkennungsfehler und meldet unklare Takte
  als PRÜFEN → `privat/data/<name>.stimmen`; unklare Stellen mit
  `tools/noten_raster.swift` (Lesehilfe mit Tonhöhen-Raster) nachsehen; MIDI mit
  `tools/midi_schreiben.py`; als Partitur für MuseScore & Co. `tools/stimmen_zu_musicxml.py`
  (`.stimmen` → `.musicxml`, je Stimme eine Partie, ohne Liedtext; `taktwechsel: ja` für wechselnde
  Taktlängen, `tonart: Dm` für Moll) bzw. `tools/midi_zu_musicxml.py`
  (eine oder mehrere `.mid` → `.musicxml`; rückt eingespielte Töne aufs Raster 1/12 Viertel,
  schließt Artikulationslücken, Triolen/Taktwechsel/Akkorde; `write_score` gemeinsam). `pdf_seiten.swift` beachtet Seitendrehung und CropBox und
  rendert kleine Seiten mit mindestens 1100 px Breite.
- **MusicXML in der App (Probelauf):** `stimmen_zu_musicxml.py <name>.stimmen --chorsatz` schreibt
  `<name>.chorsatz.musicxml` (2 Systeme: Sopran/Alt, Tenor/Bass, wie im Gesangbuch; dreistimmig ohne
  Tenor: Bass allein unten; eine Stimme `Überstimme` bekommt oben ein eigenes System);
  `lieder.py musicxml <id> <datei>` / `--entfernen` hängt sie an (bleibt beim Neu-Einlesen
  erhalten). Bisher die Weihnachtslieder (`privat/data/weihnachtslieder/*.chorsatz.musicxml`); bei „Amazing grace“ und
  „Stern über Bethlehem“ ist der Satz selbst geschrieben (nur die Melodie stammt aus den Noten).
- **Gitarrenakkorde:** `name.akkorde` neben der `.txt` (Muster vom Akkordblatt: je Strophe
  `Suchtext=Akkord` der Reihe nach, `kapo: N`; Liedtext wird nie abgetippt) → `aus-ordner` setzt
  `chords`; für vorhandene Lieder `lieder.py akkorde <id> <datei>` / `--entfernen`. Ändert sich der
  Text, fallen die Akkorde weg (Hinweis). Alternative ohne Liedtext im Muster: Zeilenmuster
  `z<Zeile>/<Silben>: Silbe=Akkord` (zwei Akkorde auf einer Silbe mit Komma) gilt für jede Strophe;
  Silben zählt `syllable_starts`, passt eine Zeile nicht, bricht es mit Strophe und Zeile ab.
- `lieder.py uebernehmen <datei> [--alle | --id …] [--liste …]` — Datei aus der App (von der
  Familie weitergegeben) mit der Sammlung vergleichen: NEU/GEÄNDERT anzeigen (ohne Texte) und
  auf Wunsch übernehmen, auch Akkorde und MusicXML (nur wenn die Datei sie hat). **Tags:** neue
  Tags eines Liedes werden angezeigt und mit `--alle`/`--id` vereinigt (Mac + App, nie entfernt),
  auch wenn die Mac-Fassung neuer ist (Text bleibt dann); Definitionen ergänzt `merge_tag_defs`.
  `aus-ordner` und `hinzufuegen` behalten vorhandene Tags; `uebersicht` zeigt Tags je Lied und je
  Kategorie (`tag_names`); `validate` meldet unbekannte Tags/Kategorien; `export` gibt sie mit.
- Skills `/lied-hinzufuegen` und `/lieder-verschicken` (`.claude/skills/`) nutzen
  das Skript. Versand per WhatsApp wird nur vorbereitet, gesendet wird vom Nutzer.
- `lieder-prompt.md` — Alternative für ein Claude-Projekt in der Claude-App.

**Daten:**
- **IndexedDB** `lyrics-liste` / Store `daten` / Schlüssel `sammlung` — die zuletzt
  importierte Sammlung: `{created, importedAt, lists:[...], songs:{ [id]: {...} }, trash?:{ [id]: {song, deletedAt, lists} }}`.
  IndexedDB statt localStorage wegen der Notenbilder (localStorage auf iOS ~5 MB).
  Laden/Speichern asynchron (`loadCollection`/`saveCollection`); beim Import wird
  erst gespeichert, dann angezeigt. Ältere Stände unter `localStorage`
  `lyrics-sammlung` werden beim ersten Laden übernommen und danach dort gelöscht.
  `navigator.storage.persist()` wird angefragt.
- `localStorage` `lyrics-eigene-listen` — eigene Listen: `[{id, name, songIds}]`
  (ids beginnen mit `meine-`, `custom: true` = eigene Sortierung). Werden weder vom Import noch vom
  Mülleimer gelöscht; ids fehlender Lieder bleiben stehen und erscheinen wieder,
  sobald das Lied zurückkommt.
- `localStorage` `lyrics-favoriten` — Favoriten: Lied-ids in eigener Reihenfolge. Auf der
  Startseite ganz oben, im Lied Knopf „☆ Zu Favoriten“ / „★ Favorit“. In `ListView` wie eine
  eigene Liste (`FAV_ID`, `own` + `fixed`: verschieben/entfernen ja, umbenennen/löschen nein).
  Bleibt bei Import und Mülleimer erhalten.
- `localStorage` `lyrics-noten-zeigen` — Noten in der Liedansicht ein-/ausgeblendet (Menü ⋯,
  gilt für alle Lieder auf dem Gerät; Druck zeigt Noten immer).
- `localStorage` `lyrics-darstellung` — `auto` (folgt Hell/Dunkel des iPhones,
  `prefers-color-scheme`), `hell` oder `dunkel` (Menü ⋯ auf der Startseite). Ein kleines Skript
  im `<head>` setzt `data-theme` vor dem ersten Zeichnen. Farben nur über die CSS-Variablen in
  `:root` (dunkle Werte in `@media screen`), der Druck bleibt immer hell; Noten bleiben weiß.
- `localStorage` `lyrics-akkorde-zeigen` (Akkord-Ansicht an/aus, für alle Lieder) und
  `lyrics-tonart` (`{id: Grundton 0–11}`, gewählte Zieltonart je Lied; fehlt = Original).
- `localStorage` `lyrics-noten-stimmen` — in den gezeichneten Noten ausgeblendete Stimmen je Lied
  (`{id: [Namen]}`, bei einer weiteren Fassung Schlüssel `id#Fassung`), Leiste `ScoreVoiceBar` über den Noten.
- `localStorage` `lyrics-auswahl` — gewählte Version/Arrangement/Akkorde je Lied (`{id: {v, a, c}}`, Namen; fehlt = die
  erste). Der alte Schlüssel `lyrics-fassung` (`{id: Name}`) wird als Arrangement gelesen.
- `localStorage` `lyrics-stimmen-wie-noten` — Option im `VoicePlayer` „Nur Stimmen aus den Noten“ (Standard
  an, gilt für alle Lieder): Der Mixer zeigt dann nur die in den Noten eingeblendeten Stimmen, die anderen
  sind stumm. Der Knopf erscheint nur, wenn ausgeblendete Namen zu den Übungsstimmen passen und eine übrig bleibt.
- `localStorage` `lyrics-stimmen-mix` — Übungsstimmen je Stimmname `{on, level}` (an/aus, Lautstärke
  5–100 %), gilt für alle Lieder auf dem Gerät; fehlt ein Name: an, 100 %. Der alte Schlüssel
  `lyrics-stimme` wird einmalig übernommen (gewählte Stimme 100 %, andere 50 %) und gelöscht.
- `localStorage` `lyrics-schriftgroesse` — Index in `FONT_SCALES` für die Schrift der
  Liedtexte (Knöpfe A/A in Lied- und Druckansicht); der Ausdruck bleibt bei 13pt.
- Alte Schlüssel `lyrics-lists` / `lyrics-songs` (v1) werden beim Import bzw.
  beim Entfernen gelöscht.

**React-Komponenten (in index.html):**
- `App` — verwaltet `phase` (`home`, `list`, `song`, `print`), `collection`, Import
- `HomeView` — Suchfeld (Volltextsuche nur auf dem Gerät: `buildSearchIndex`/`searchSongs`,
  fehlertolerant, ohne Netz und ohne KI-Dienst – Texte dürfen das Gerät nicht verlassen; Treffer
  mit Fundstelle, Suchbegriff bleibt in `App` erhalten), „Favoriten", „Alle Lieder", unter „Listen" alle Listen (mitgeschickte und eigene gemeinsam alphabetisch, Entscheid 27.12.2026) + „Neue Liste",
  Menü ⋯ (importieren, weitergeben, alles entfernen), Stand-Datum
- `ListView` — oben ein Suchfeld, das nur in den Liedern dieser Liste sucht (`SearchField`/
  `SearchResults`, gleiche Suche wie auf der Startseite; Begriff in `App` `listQuery`, beim
  Öffnen einer Liste geleert); Lieder einer Liste; alle Listen (`list.own`, mitgeschickte zusätzlich
  `list.shared` über `sharedListView`) mit Hinzufügen/Verschieben/Entfernen/Umbenennen/Löschen;
  alphabetisch, ausser bei „Eigene Sortierung“ (`listSongs`, siehe oben)
- `SongPicker` — Lieder aus der Sammlung zu einer eigenen Liste hinzufügen
- `PromptDialog` — Namenseingabe (neue Liste, umbenennen)
- `VoicePlayer` — Übungsplayer für `song.voices`: liest die MIDI-Dateien selbst
  (`parseMidi`, nur erstes Tempo) und erzeugt den Klang mit Web Audio (`playTone`,
  keine Bibliothek, keine Klangdateien). Mixer: jede Stimme einzeln an/aus und mit eigener Lautstärke
  (`mixOf`, `mixGain`), auch während der Wiedergabe; „Alle an, gleich laut“ setzt zurück.
  Tempo 50–130 %, Takt springen, Wiederholen. Geplant wird laufend 2 Schläge voraus.
  **Quelle** (Entscheid 21.12.2026): Hat das Arrangement MusicXML, spielt der Player daraus (`xmlVoices`: je Partie und
  `<voice>` eine Spur wie aus `parseMidi`, Namen wie `xmlVoiceList`, Bindebögen zusammengefasst, Wiederholungen mit 1./2.
  Schluss ausgespielt über `xmlPlaybackOrder` – wie `playback_order` in `zweistimmig.py`; Tempo aus `<sound tempo>`/
  `<metronome>`, sonst aus dem MIDI, sonst 90; Spuren liegen in `parsedVoicesCache`). Nur ohne MusicXML wird das MIDI
  (`voices`) gespielt. `SongView` `playVoices`; ♫ erscheint auch bei Arrangements nur mit MusicXML. „Exportieren“
  gibt weiter nur ein vorhandenes MIDI mit (`hasMidi`).
  **Markierung in den Noten:** Sind gezeichnete Noten sichtbar, springt beim Abspielen und mit ⏭ eine Markierung (OSMD-Cursor,
  orange) von Ton zu Ton (`onBeat` → `playBeat` → `MusicXmlScore cursorBeat`; `cursorStops` ordnet die Cursor-Stellen nach
  der Singreihenfolge, weil der OSMD-Cursor Wiederholungen nicht ausspielt; scrollt mit, wenn die Stelle aus dem Bild läuft).
  **Anordnung** (Entscheid 21.12.2026): oben die Einstellungen (Mixer, Tempo, „Endlos wiederholen“, Klang, darunter zugeklappt `<details>` „Weitere Einstellungen“ mit „Reine Stimmung“), dann
  Töne abnehmen/Schritt für Schritt/Passage, Takt-Regler und ganz unten Start/Stopp (`vp-top`: ⏮ zum Anfang, ▶/■ ohne Text, ⏭ Ton für Ton – `stepPlay`: erst der Ton an der Stelle, dann `step(1)`, „Takt x / y“; oben Titel „Stimmen üben“) – direkt über Noten bzw.
  Text. Ist dieser Knopf beim Abspielen nicht im Bild (`IntersectionObserver`, `topVisible`), schwebt unten in der Mitte
  „■ Stopp · Takt x / y“ (`vp-float`).
  „Anfangstöne abnehmen“ ist seit 21.12.2026 nur noch kleine Überschrift (ohne Bildchen) über den Ton-Knöpfen (ab einem Takt > 1 „Töne bei
  Takt N abnehmen“; `startPitches` hat keinen Knopf mehr, früher: erster Ton jeder eingeschalteten Stimme ab `pos`, mit Tonart und Bass-Lage wie beim
  Üben, einzeln von der tiefsten aufwärts (`playPitches`); `stopPitches` beim Start.
  Schritt für Schritt (`step`, nur noch über ⏭ in der Abspielleiste – die Knöpfe „◀ Zurück“, „↻ Nochmal“, „Nächster ▶“ sind
  seit 21.12.2026 weg; die Leiste zeigt dann „Takt x / y · Schlag n“) springt zu den Einsatzstellen
  (`onsets`: Schläge, an denen eine eingeschaltete Stimme einen Ton beginnt), setzen `pos` (Üben startet
  dann dort) und spielen je Stimme den dort klingenden Ton (`pitchesAt`, gehaltene Töne zählen mit).
  Anfangstöne und ⏭ spielen die Töne immer nur einzeln von der tiefsten aufwärts (Entscheid 21.12.2026; das Häkchen
  „Beim Weitergehen erst einzeln, dann zusammen“ ist weg), zusammen nur über „🎶 Zusammen“.
  Darunter je Stimme ein Knopf „Sopran H“ (Tonname deutsch, ♭/♯ nach Tonart) für den Einzelton und
  „🎶 Zusammen“ für den Akkord an der aktuellen Stelle (`currentBeat`, `playPitches(…, 'one'|'chord')`).
  Passage üben: „⇤ Anfang hier“ / „Ende hier ⇥“ setzen `passA`/`passB` auf die aktuelle Einsatzstelle
  (erster bzw. letzter Ton); „🔁 Passage üben“ (`startPassage`) spielt in Endlosschleife
  `start(a, {a, last, b})`: nur Töne mit Einsatz ≤ `last`, die ganz ausklingen (`b` = Ende des längsten),
  dann 1 Schlag Pause und neu (`round` = Durchgang, Anzeige oben). Tempo/Takt-Regler behalten die Passage.
  iPhone-Stummschalter: `navigator.audioSession.type='playback'` plus stummes
  `<audio>` im Hintergrund (`setSilentAudio`; läuft vom ersten Start bis zum Schließen des Players,
  Stopp pausiert es bewusst nicht – sonst unterbrach iOS manchmal den Ton). `getAudio` legt bei
  `state` `interrupted`/`closed` im Tipp einen neuen AudioContext an, ruft sonst `resume()` und spielt
  einen stummen 1-Sample-Puffer zum Freischalten; `ctx.onstatechange` stoppt bei Unterbrechung.
  **Reine Stimmung** (Entscheid 15.12.2026, Häkchen im Player, `localStorage` `lyrics-reine-stimmung`, Standard an, nur bei
  mehreren Stimmen): gleichstufige Terzen/Sexten schweben bei gehaltenen Tönen („klingt minim falsch“). `noteTuning` stimmt
  jeden Ton bei seinem Beginn und bei jedem Einsatz einer anderen hörbaren Stimme rein zum Grundton des Zusammenklangs
  (`chordRootPc`: Dreiklang/Septakkord mit Terz, sonst tiefster Ton; `JUST_CENTS` 5-Limit, kleine Septime 16/9); der
  Grundton bleibt wie am Klavier. `playTone(…, tune)` gleitet in 15 ms auf die neue Höhe. „🎶 Zusammen“ ebenso,
  Einzeltöne bleiben gleichstufig.
  **Klang** (Entscheid 15.12.2026, Knöpfe „Klang: Stimme | Orgel“ im Player, `localStorage` `lyrics-klang`, Standard
  `stimme`, Modulvariable `toneStyle`): `playVoiceTone` – drei Sägezähne ±6 Cent (mehrere Sänger), Vokal „Aah“ über drei
  Bandpässe (Formanten je nach Tonlage), Tiefpass-Anteil für den Grundton, Vibrato 5–5,7 Hz bis 13 Cent ab 0,22 s, weicher
  Einsatz; `VOICE_TONE_GAIN` gleicht die Lautstärke an. „Orgel“ = der frühere Klang (Dreieck + Oktave).
  Lautstärke: Player und Töne-Knöpfe gehen über `voiceOut(ctx)` (Begrenzer −12 dB, Ratio 12, danach
  ×0,85) mit `VOICE_VOLUME` 0,55 (früher 0,2 direkt): eine Stimme ~9 dB lauter, vier Stimmen
  zusammen ohne Übersteuern.
- `Scores` / `ScoreViewer` — Notenbilder über dem Text; Antippen öffnet Vollbild mit
  Zoomstufen
- `MusicXmlScore` — zeichnet `song.musicxml` mit OpenSheetMusicDisplay 1.8.9 (jsDelivr, erst bei
  Bedarf geladen, `sw.js` `LAZY_ASSETS` speichert sie dann für offline; ebenso pdf.js); weißer
  Hintergrund auch im Dunkelmodus; Umschalter „Original-Notenblatt zeigen“, wenn es auch `scores`
  gibt; bei Fehler Rückfall aufs Notenbild; `hideXmlVoices` nimmt ausgeblendete Stimmen nach dem
  Transponieren aus der Partitur (Namen aus dem Partienamen „Sopran/Alt“, `xmlVoiceList`)
- `SongEditor` — „✎ Bearbeiten“ im Lied und „+ Neues Lied“ (Alle Lieder, leere Startseite;
  `phase` `new`): Titel, Interpret, Jahr, Songwriter, Text, Link (https), Noten hochladen (PDF
  über pdf.js 3.11.174 von cdnjs, nur bei Bedarf geladen – braucht dann Internet; Seiten als
  JPEG mit abgeschnittenem Rand, `pdfToScores`/`trimCanvas`; oder PNG/JPEG unverändert),
  Noten als MusicXML hochladen (`fileToMusicXml`: .musicxml, .xml oder .mxl, Letzteres entpackt
  `mxlToXml` ohne Bibliothek; das Dateifeld hat bewusst kein `accept`, weil iOS die Endung sonst
  sperren kann), über dem Liedtext (Entscheid 18.12.2026: kein eigener Import-Knopf mehr, normales Kopieren/Einsetzen genügt) die Knöpfe „Kopieren“ (`copyLyrics`: Markierung oder ganzer Text) und „Einsetzen“
  (`insertClipboard`: an der Cursorstelle) – weil das iPhone-Menü beim langen Drücken im Feld fehlte – sowie „Zeile markieren“ und
  „Strophe markieren“ (`markLyrics` mit `lineRange`/`stanzaRange`; Cursor bzw. Auswahl, letzte Stelle in `lastSelRef`).
  Entscheid 14.12.2026: Markieren per Knopf statt Doppeltippen – im Textfeld steuert iOS Tipps selbst (verschluckt oder
  bricht sie ab, setzt eigene Auswahl), eine eigene Doppeltipp-Erkennung war nicht zuverlässig und wurde entfernt; CSS erlaubt
  in `input`/`textarea` ausdrücklich `user-select:text`, Gitarrenakkorde (`ChordEditor`),
  Übungsstimmen hochladen (MIDI, `filesToVoices`: mehrstimmige Datei wird je Spur aufgeteilt,
  sonst Name aus `-s/-a/-t/-b`); speichert über `saveSong` in IndexedDB, Verwerfen mit
  Rückfrage, „Lied löschen“ (`deleteSong`)
- `ChordEditor` / `ChordDialog` — Akkorde im Editor: auf eine Silbe tippen (`syllableStarts`, zählt
  wie `syllable_starts` in `lieder.py`), Akkord eintragen; schon benutzte Akkorde als Knöpfe,
  Kapo-Feld, „Strophe 1 auf alle übertragen“ (`chordsToAllStanzas`: nur Zeilen ohne Akkorde und mit
  gleicher Silbenzahl). Der Text ist dort nicht änderbar, `stripChords(chords)===lyrics` bleibt so
  immer wahr. Eckige Klammern im Liedtext sperren die Eingabe.
- `ExportDialog` (Entscheid 31.12.2026, ersetzt „Als Dateien sichern“): Teile einzeln ankreuzen und als Dateien über das
  Teilen-Fenster (`shareFiles`) sichern. Wege: Lied ⋯ „💾 Exportieren“, Liste ⋯ „💾 Liste exportieren“, Startseite ⋯ „💾 Lieder
  exportieren“ (zuerst `ShareChooser` `mode` `export`). Für alle Lieder (`EXPORT_KINDS`, `exportParts`): „Nur Text“ (`name.txt`,
  Kopf „Titel, Person, Jahr“, Link-Zeile, Text – wie in `privat/data`), „Text mit Akkorden“ (`name-akkorde.txt`, `chordsOverText`:
  Akkorde über dem Text, in der gewählten Tonart, für gleich breite Schrift) und „Noten als MusicXML“ (unverändert, Originaltonart,
  alle Stimmen; Häkchen: alle Arrangements der Version). Es zählt die auf dem Gerät gewählte Version (`loadSelection`). Mehrere Lieder:
  einzeln abwählbar, eine ZIP (`zipBlob`, eigener Schreiber ohne Kompression) mit einem Ordner je Teil. Zuletzt Angekreuztes in
  `localStorage` `lyrics-export`. Es geht um eigene Ablage und Bearbeitung, deshalb keine Rechte-Frage (wie früher beim Sichern).
  Nur im einzelnen Lied (`exportExtra`, `songExtraFiles`): „Noten als PDF“ (`musicXmlToPdf`, OSMD, gewählte Tonart, ohne
  ausgeblendete Stimmen; braucht beim ersten Mal Internet), „Akkordblatt als PDF“ (`chordSheetToPdf`), Original-Notenblatt als PDF
  (`scoresToPdf`), Übungsstimmen (`voicesToMidi`, Format 1). Verweigert iOS das Teilen, weil das Zeichnen zu lange dauerte
  (`NotAllowedError`), gibt `shareFiles` `{retry}` zurück und der Dialog zeigt „Dateien sind bereit“ mit „Teilen“.
- `ShareChooser` / `shareSongs` — ⋯ → „Lieder weitergeben“ auf der Startseite (Alle Lieder, Favoriten, eine Liste)
  und „📤 Weitergeben“ im Lied: baut eine Import-Datei (ohne `edited`) und öffnet
  `navigator.share`; ohne Teilen-Funktion Download. `mergeCollection` beim Import
- `ActionMenu` — Menü „⋯“ oben rechts. Startseite: Neues Lied, Lieder importieren, weitergeben, alle
  entfernen, Darstellung. Listenansicht: Neues Lied und Alle Lieder entfernen (Alle Lieder), Lieder hinzufügen (eigene
  Listen, Favoriten), Drucken / Anzeigen, Liste weitergeben (alle Listen), Liste duplizieren (`duplicateList`,
  Entscheid 25.12.2026: fragt den Namen, Kopie ist immer eine eigene Liste; auch Favoriten und mitgeschickte), Liste umbenennen
  (eigene), Liste löschen (alle außer „Alle Lieder“ und Favoriten; `deleteList(withSongs)`:
  nur die Liste oder auch ihre Lieder, die dann aus allen Listen verschwinden; eine
  mitgeschickte Liste kommt mit dem nächsten Import zurück). Ohne
  Einträge wird kein Menü gezeigt. Liedansicht: Favoriten, Zu Liste hinzufügen, Noten ein-/ausblenden,
  Stimmen üben
  (blendet `VoicePlayer` ein, nur bei `voices`), Bearbeiten, Weitergeben. Darunter nur noch
  „▶ Song spielen“, keine Statuszeile mehr (Entscheid 16.12.2026: Favorit, Listen, Tags und „bearbeitet“ nicht mehr oben – Favorit steht im Menü als „★ Aus Favoriten entfernen“, „auf diesem Gerät bearbeitet“ klein unter „✎ Bearbeiten“,, sondern im
  Menü als kleine Zeile unter „📋 Listen“ bzw. „🏷 Tags“ – `ActionMenu`-Eintrag mit `sub`) und die Noten-Knöpfe
  (`note-tools`): ♪ blendet ausgeblendete Noten ein, ♫ öffnet „Stimmen üben“; über sichtbaren
  Noten oben rechts ✕ zum Ausblenden
- **Liedansicht nach Kontext** (Entscheid 21.12.2026): Ebene 1 immer – Liedtext, Schrift, „▶ Song spielen“, Zeile
  `note-tools` mit den Ansichts-Knöpfen ♪ Noten, 🎸 Akkorde, ♫ Stimmen üben (je mit `on`, gezeigt, wenn *irgendein*
  Arrangement der gewählten Version das hat, `versionHas`) und rechts daneben „Version“. Fehlt dem aktuellen Arrangement
  die Ansicht, wechselt der Knopf zum ersten passenden (`modeScores`/`modeChords`/`modePractice`, `ensureArrangement`).
  Ebene 2 nur bei offener Ansicht: „Arrangement“ (`showArrangement`; nur wegen der Akkorde nicht, ausser ein Arrangement hat eigene), „Akkorde“ (nur bei sichtbaren Akkorden), `KeyBar`
  nur bei sichtbaren Akkorden, gezeichneten Noten oder Stimmen üben (`showKeyBar`; nicht mehr bloss, weil eine Tonart
  gewählt ist – die gewählte Tonart bleibt gespeichert). Ebene 3: `ScoreVoiceBar` nur bei gezeichneten Noten, im Player
  „Nur Stimmen aus den Noten“ nur, wenn die gezeichneten Noten sichtbar sind (`notesDrawn`).
- **Versionen/Arrangements/Akkorde in der Liedansicht:** `SongView` bekommt das gespeicherte Lied als `baseSong`;
  Aufklappmenüs `ChoiceSelect` „Version“, „Arrangement“ und (bei sichtbaren Akkorden) „Akkorde“ (Entscheid 16.12.2026,
  native `<select>` in `.choice-row`) – je nur bei mehr als einer Möglichkeit. Auswahl nach Namen `{v, a, c}` in `localStorage` `lyrics-auswahl` (`loadSelection`/`saveSelection`; der
  alte Schlüssel `lyrics-fassung` wird als Arrangement gelesen); `song = flatSong(baseSong, sel)` ist das Angezeigte,
  Bearbeiten und Weitergeben nutzen `baseSong`. `selectionMediaKey`: `id` (erste Version, erstes Arrangement),
  `id#Arrangement` (erste Version, wie früher die Fassung), sonst `id#Version#Arrangement` – trennt Notenstimmen-Auswahl
  und Player. „Exportieren“ hängt bei PDF und MIDI „(Version, Arrangement, Akkorde)“ an den Titel, soweit es mehrere gibt.
  `SongEditor` (beginnt bei der angezeigten Auswahl, `start`): Titel, Songwriter; Abschnitt „Version“ (Chips + „+ Version“,
  neue übernimmt den Text als Ausgangspunkt; Name, Interpret, Jahr, Liedtext, Link; entfernen), darin „Gitarrenakkorde“ der Version
  (`ChordFields`: Chips + „+ Variante“, neue = Kopie der gewählten; Bezeichnung, `ChordEditor`) und „Arrangement“ (Chips + „+ Arrangement“;
  Bezeichnung, Notenbild, MusicXML, MIDI; bei mehreren Arrangements „Eigene Akkorde“, Kopie der Version als Ausgangspunkt). Leere Arrangements (ohne Noten, Stimmen, Akkorde, Rechte) fallen
  beim Speichern weg, Akkorde, die nicht mehr zum Text passen, ebenso (`reconcileChords`). Auf dem Mac:
  `lieder.py fassung <id> "<Name>" --musicxml D --midi D… [--bilder D…]`, `--entfernen`, `--hauptname 4-stimmig`
  (weiteres Arrangement der ersten Version; die Akkorde der Version gelten auch dort); Neu-Einlesen behält Arrangements, weitere Versionen
  und Akkord-Varianten.
- **lieder.py und das neue Modell:** `privat/familien-lieder.json` ist im neuen Aufbau (`type` v3). Die Befehle arbeiten
  wie bisher auf einem flachen Lied: `load` → `flatten_song` (erste Version, erstes Arrangement mit `arrangementName`,
  erste Akkorde der Version als `chords`/`capo`, weitere Arrangements der ersten Version in `arrangements`, `chords` dort nur eigene;
  `share_chords`/`expand_chords` wie in der App, eigene Akkorde des ersten Arrangements in `_rest.main_chords`);
  weitere Versionen, Akkord-Varianten und Namen liegen in `_rest`. `save`/`export` → `fold_song`/`stored`/`export_song`
  bauen den Aufbau zurück (unpassende Akkorde fallen mit Hinweis weg). `uebernehmen` liest v3- und alte Dateien, zeigt Änderungen an weiteren
  Versionen/Akkord-Varianten (`REST_NAME`) und übernimmt `_rest`. `uebersicht` zeigt Arrangements, Versionen und
  Akkord-Varianten (`rest_info`). `zweistimmig.py` nutzt `flatten_song`/`stored` und schreibt v3, wenn die Datei v3 ist.
  `tools/zweistimmig.py <sammlung.json> [--id …] [--ziel D]` leitet aus jedem Chorsatz (Stimmen Sopran, Alt,
  Bass, meist Tenor) die Fassung „2-stimmig“ ab: Melodie = Sopran, 2. Stimme im Rhythmus des Alts mit Akkordtönen
  möglichst als Terz/Sexte unter der Melodie, kleinste Sprünge (Viterbi), Altton bevorzugt; singen alle Stimmen im Einklang,
  Töne des ersten Hauptdreiklangs (I, V, IV) mit dem Melodieton; Sopran und Alt im Einklang: leitereigene Terz (nur wenn sie mit dem Basston einen Dreiklang bildet); Oktaven vermeiden; Schlusston im Einklang mit der Melodie, wenn sie auf dem Grundton (Basston) endet, sonst der Grundton darunter;
  `--rhythmus-melodie ID…` (z.B. o-du-froehliche): 2. Stimme im Rhythmus der Melodie statt des Alts;
  `--einklang ID:TAKT.SCHLAG…` (z.B. tochter-zion:2.3 tochter-zion:18.3): dort singt die 2. Stimme den Melodieton. MIDI: Sopran/Alt-Spuren mit neuen Tönen; MusicXML: Sopran/Alt-System des Chorsatzes
  („Melodie/2. Stimme“), Wiederholungen über `playback_order`. Hauptfassung heißt dann „4-stimmig“/„3-stimmig“.
- `SongView` / `SongMeta` — Liedtext mit Titel, Interpret · Jahr und „Songwriter: …“;
  ohne Interpret (Choräle) stattdessen „Songwriter · Jahr“ in einer Zeile ohne Beschriftung;
  „▶ Song spielen“ öffnet `song.link` (falls vorhanden); „Zu Liste hinzufügen" öffnet `ListChooser` (Lied in eigene Listen legen/
  herausnehmen, neue Liste mit dem Lied anlegen)
- `ChordSheet` — Akkord-Ansicht (🎸 in den Noten-Knöpfen und im Menü ⋯, nur bei `chords`):
  Akkorde über der Silbe, Wörter brechen nie mittendrin. `transposeChord` kennt deutsche und
  englische Namen und wählt ♭/♯ nach der Ziel-Tonart.
- `KeyBar` — gemeinsame Tonart-Leiste (sichtbar, sobald Akkorde, Übungsstimmen oder gezeichnete
  Noten offen sind): −/+ Halbton, „Original“ (Entscheid 16.12.2026: keine Angaben/Knöpfe „wie Akkorde“/„wie Noten“
  mehr). Eine Zieltonart je Lied; jede Quelle rechnet ihre Verschiebung aus der eigenen
  Tonart (`shiftTo`, −6…+5): Noten aus `<fifths>` (`xmlKey`, `transposeXml` setzt Vorzeichen und
  Schreibweise neu), Stimmen aus dem MIDI-Tonart-Ereignis (`voicesKey`, `VoicePlayer transpose`),
  Akkorde aus dem ersten Akkord (`chordsKey`). Das gescannte Notenbild bleibt im Original.
  Bass-Lage: `liftBass` (für Noten über `xmlLines`, für Stimmen über `voicesBassLift`) hebt die
  tiefste Stimme abschnittsweise um eine Oktave, wo sie durchs Transponieren unter F2
  (`BASS_FLOOR`, oder den tiefsten Ton des Originals) fiele; kleinste Sprünge, möglichst nicht über
  die nächsthöhere Stimme; Hinweis in der Leiste. Druck und Suche nutzen weiter `lyrics`. Ändert der
  Editor den Text, bleiben Akkorde nur in Zeilen mit gleichem Text (`reconcileChords`, mit Warnung).
- `FontSizeButtons` — Schrift der Liedtexte kleiner/größer (CSS-Variable `--lyrics-scale`)
- `PrintView` — Druckansicht der ganzen Liste

## Bug-Melder (Testen, wie in der Bibel-App)

- **Einschalten:** unten auf der Startseite fünfmal auf die Versionszeile tippen (`VersionTap`),
  dieselben fünf Tipps schalten ihn aus; alternativ `?bugs=1` / `?bugs=0` an der URL
  (`localStorage` `lyrics-bugmode`). Dann schwebt unten rechts ein 🐞-Knopf (`BugReporter`).
- **Art:** 🐞 Fehler (mit Schwere) oder 💡 Neues Feature (`kind`).
- **Erfasst:** Text, Schwere, Ansicht (`window.__bugCtx`: phase, Liste, Liedtitel – nie
  Liedtext), App-Version, Gerät, letzte JS-Fehler (`window.__bugLog`, früher Script im `<head>`).
- **Versand als GitHub-Issue:** „Als GitHub-Issue senden“ öffnet ein vorausgefülltes Issue in
  `dfoerder/lyrics-liste` (Label `bug` bzw. `enhancement`), dort „Submit new issue“ tippen (GitHub-
  Konto nötig). Kein Token im Code. Issues sind öffentlich – nie Liedtext mitschicken. Bugs liegen
  in `lyrics-bugs`, Gesendete mit `mailed` markiert (Feldname aus Kompatibilität).

## Copyright / CCLI

Songtexte christlicher Lieder sind urheberrechtlich geschützt. Die App liefert bewusst
**keine Texte mit** und ist öffentlich (GitHub Pages) nur als leere Hülle erreichbar.
Texte liegen nur im Browser-Speicher der Familiengeräte. Keine Songtexte ins Repo
committen (auch nicht als Beispiel- oder Testdaten); einzige Ausnahme sind die geprüften gemeinfreien Lieder in
`dev/lieder/` und `lieder/` (Entscheid 29.12.2026). Lieder-Dateien gehören in den
Ordner `privat/`, der per `.gitignore` von Git ausgenommen ist. Keine Features bauen,
die Texte aus dem Netz beziehen oder veröffentlichen; Weitergeben nur wie oben beschrieben
(Datei über das Teilen-Fenster an die Familie).

## Testen

Lokaler Server im Projektordner:

```
python3 -m http.server 8322
```

Dann `http://localhost:8322` aufrufen.

## Keine Browser-Dialoge

Nie `alert()`, `confirm()`, `prompt()` verwenden — immer Custom-Dialoge mit
Ja/Nein-Buttons (siehe `Confirm` und `PromptDialog` in `index.html`).

## Beim Zusammenfassen (compact)

Die zuletzt bearbeitete Aufgabe ausführlich behalten: genaue Befehle, Dateipfade,
Fehlermeldungen, offene Rückfragen und den letzten Stand von Dateien, die gerade
geändert werden.
