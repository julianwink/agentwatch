# AgentWatch — Gehäuse (3D-Druck)

Erzeugt von `gen_case.py` (Python 3, nur Standardbibliothek). Alle Maße sind Parameter oben im Skript.

| Datei | Was | Druck |
|---|---|---|
| `lid_gauge.stl` | Lehre für die Deckelstärke: 7 Schlitze 4,0 / 4,5 / 5,0 / 5,5 / 6,0 / 6,5 / 7,0 mm, **Nase = 4,0-mm-Ende** | flach, ~10 min |
| `agentwatch_case.stl` | Gehäuse mit Haken (vorn Lippe 10 mm, hinten Lasche 50 mm) | stehend, siehe unten |

## Reihenfolge

1. **Lehre drucken**, auf die Deckeloberkante schieben. Der engste Schlitz, der ohne Druck drüber geht = Deckelstärke.
2. **Stapel messen**, sobald Display + Super Mini verlötet sind (Messschieber): Länge × Höhe des Display-Moduls, Dicke von Displayglas bis Rückseite Super Mini inkl. Kabel.
3. Neu erzeugen: `python3 gen_case.py --lid 5.5 --board 58 29 11`
4. Gehäuse drucken.

Aktuell erzeugt mit Schätzwerten: Deckel 5,0 mm, Display-Modul 58 × 29 mm, Stapel (Display + Super Mini dahinter + Kabel) 11 mm dick. Ein Probedruck jetzt geht (PLA ist billig), passt aber evtl. nicht.

## Druckeinstellungen (PrusaSlicer)

- **Material**: PETG (wird am Deckel warm, steckt Biegung besser weg), PLA geht auch
- **Lage**: so wie die STL kommt — **stehend auf dem geschlossenen Ende**. Keine Überhänge, keine Stützen. Die Schichten liegen in der Biegeebene von Lippe und Lasche → Haken bricht nicht an Schichtgrenzen
- **Brim 5 mm** (hohes, schmales Teil)
- Schichthöhe 0,2 mm, **4 Perimeter**, 20 % Infill
- Lehre: flach, Standard

## Montage

- Super Mini hinter das Display kleben (doppelseitiges Schaumklebeband, isoliert gleich), USB-C bündig zum offenen Ende
- Stapel von der offenen Seite einschieben, Display nach vorn. Das USB-C-Kabel hält es dann zusätzlich
- Selbstklebenden Filz (1 mm) innen an Lippe und Lasche, Gummipad unten an die Lasche. Parameter `pad` = Filzdicke pro Seite
- Wackelt das Board: Schaumstoffstreifen hinter das Board

## Maße wie montiert

60 × 14,2 × 32,6 mm Körper, darunter Lippe 10 mm (vorn) und Lasche 50 mm (hinten). Körper sitzt mittig auf der Kante.
