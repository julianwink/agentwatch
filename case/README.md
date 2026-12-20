# AgentWatch — Gehäuse (3D-Druck)

Erzeugt von `gen_case.py` (Python 3, nur Standardbibliothek). Alle Maße sind Parameter oben im Skript.

| Datei | Was | Druck |
|---|---|---|
| `lid_gauge.stl` | Lehre für die Deckelstärke: 7 Schlitze 4,0 / 4,5 / 5,0 / 5,5 / 6,0 / 6,5 / 7,0 mm, **Nase = 4,0-mm-Ende** | flach, ~10 min |
| `agentwatch_case.stl` | Gehäuse mit Haken (vorn Lippe 10 mm, hinten Lasche 30 mm, Keil + 2 Dreieck-Stützen) | stehend, siehe unten |
| `agentwatch_cover.stl` | Schiebedeckel oben (63,8 × 12,6 × 1,4 mm): läuft in einer Nut innen in Front- und Rückwand, wird vom USB-Ende her eingeschoben bis an die Stirnwand. Rastbeule auf der USB-Stirnwand + Tasche unten im Deckel = Klick in Endlage. 3 Griffrillen am USB-Ende | flach, Unterseite aufs Bett (wie die STL kommt), ~5 min |

## Reihenfolge

1. **Lehre drucken**, auf die Deckeloberkante schieben. Der engste Schlitz, der ohne Druck drüber geht = Deckelstärke.
2. **Stapel messen**, sobald Display + Super Mini verlötet sind (Messschieber): Länge × Höhe des Display-Moduls, Dicke von Displayglas bis Rückseite Super Mini inkl. Kabel.
3. Neu erzeugen: `python3 gen_case.py` (Deckel 4,0 mm ist Standard, `--lid` nur bei anderem Mac) (Modulmaße stehen gemessen in `P`: Platine 62 × 28, Bildschirm 46 × 25 mittig, Stapel 11)
4. Gehäuse drucken.

Aktuell erzeugt mit MacBook-Deckel **4,0 mm** (gemessen), Platine 62 × 28 mm, Bildschirm 46 × 25 mm mittig drauf, Stapel (Display + Super Mini dahinter + Kabel) 11 mm dick.

## Druckeinstellungen (PrusaSlicer)

- **Material**: PETG (wird am Deckel warm, steckt Biegung besser weg), PLA geht auch
- **Lage**: so wie die STL kommt — **stehend auf der Stirnseite an der Notch**. Keine Stützen: die Deckelnut läuft senkrecht, nur die Rastbeule (0,4 mm) steht minimal über. Die Schichten liegen in der Biegeebene von Lippe und Lasche → Haken bricht nicht an Schichtgrenzen
- **Brim 5 mm** (hohes, schmales Teil)
- Schichthöhe 0,2 mm, **4 Perimeter**, 20 % Infill
- Lehre: flach, Standard
- Schiebedeckel: flach, keine Stützen. Klemmt: `slide_clr` 0,3 / `slide_gap` 0,35; wackelt: 0,15. Klick zu stramm: `det_i` 0,1, zu schwach: 0,25

## Montage

- Super Mini direkt auf die Stiftleiste des Displays gelötet (5V-Loch frei), Kapton dazwischen. USB-C zeigt **nach unten**
- Stapel **von oben** einlegen, Display nach vorn, Stiftleiste/USB zur USB-Seite (rechts). Rutscht hinter dem Frontrahmen runter, USB-Buchse landet über dem Bodenloch
- Schiebedeckel vom USB-Ende her in die Nut schieben bis es klickt (an der Stirnwand)
- Kabel von unten durch das Loch im Boden einstecken — es läuft hinter dem Deckel runter
- Kein Filz: Schlitz Lippe–Lasche = Deckel 4,0 + 2 × `pad` 0,5 = 5,0 mm. Zu locker: `pad` 0,3; zu stramm: 0,7. Gummipad unten an die Lasche optional
- Wackelt das Board: Schaumstoffstreifen hinter das Board

## Maße wie montiert

65,6 × 15,4 × 36,2 mm (Körper inkl. Wulst für die Deckelnut: vorn 0,8, hinten 0,4 mm auf den oberen 2,7 mm), darunter Lippe 10 mm (vorn) und Lasche 30 mm (hinten, endet neben dem Stecker). Keil über die ganze Breite zwischen Steg und Körperfront (bis zur Unterkante Display-Fenster). Fenster 45 × 24 mm mittig über dem Bildschirm (46 × 25, Rand deckt 0,5 mm Glaskante, `scr_overlap`), Rest der Front geschlossen. Beide Stirnseiten geschlossen. Hohlraum bleibt 31,9 mm hoch (28,5er Druck war zu eng, Ursache unklar): Platine liegt unten auf, oben ~3,5 mm Luft — wackelt sie, Schaumstoffstreifen oben drauf. An der Notch-Seite 2 Schienen hinter dem Display (bei 1/4 und 3/4 der Höhe, `rail_z`, 36 mm lang): da sitzt kein Super Mini, das Display kippt sonst nach hinten, dazu je eine Dreieck-Stütze (2 mm, 14 mm hoch) an beiden Enden. Platine hält in Längsrichtung über beide Stirnwände, nach oben über den Schiebedeckel. Körper sitzt **hinter** der Kante: Displayfront 1,6 mm vor Deckelmitte, Stecker komplett hinter der Deckelrückseite, Schwerpunkt über der Lasche. Gemessen (Fotos mit Zollstock): `usb_depth` 6,4 mm, `usb_x` 8,1 mm, Display allein 5 mm, `usb_x` (USB-Mitte ab Modulkante Stiftleistenseite, geschätzt 9,3 mm)

## Explosionszeichnung (3D-Vorschau)

`gen_parts.py` baut einfache Box-Modelle der Bauteile (Display-Modul mit Glas + Stiftleiste, Kapton, Super Mini mit USB-C-Buchse, USB-C-Stecker mit Kabel, MacBook-Deckel) **wie montiert** nach `parts/*.stl`, dazu `parts/case.stl` (Gehäuse inkl. Stützen, ungedreht — nur für die Ansicht, gedruckt wird `agentwatch_case.stl`). Positionen kommen aus denselben Parametern `P` wie `gen_case.py` (wird importiert), wandern also mit.

1. Nach jeder Gehäuseänderung: `python3 gen_case.py` (ggf. mit `--lid/--board`), dann `python3 gen_parts.py` mit denselben Flags
2. `../mockup/explosion.html` im Browser öffnen (Doppelklick reicht). Ansichten per Button oder Anker: `#assembled`, `#exploded`, `#section` (Schnitt durch die USB-Achse), `#behind`

`gen_parts.py` schreibt alle STLs zusätzlich base64-kodiert nach `../mockup/explosion-data.js` — deshalb klappt `file://` ohne Server (Browser blocken dort das Nachladen von STL-Dateien). three.js kommt vom CDN, braucht also Internet. Bauteilmaße (Glas, Super Mini, Stecker …) sind Schätzwerte oben in `gen_parts.py` (`C`).

