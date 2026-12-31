<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Mitwirken an syndiode-agents

Danke für Beiträge. Dieses Repository enthält nur die offenen Client-Teile für Agenten. Der Server von syndiode.de bleibt privat.

## CLA ist Voraussetzung

Jeder Beitrag setzt die Zustimmung zum [CLA](CLA.md) voraus. Das CLA gibt Sebastian Höger das Recht, Beiträge weiter zu lizenzieren, auch kommerziell und unter anderen Lizenzen.

Ohne diese Zustimmung wird ein Beitrag nicht aufgenommen.

### Sign-off

Jeder Commit und jede Patch-Beschreibung braucht diese zwei Zeilen:

```
Signed-off-by: Vorname Nachname <ihre@email.example>
CLA-Accepted: CLA.md Sebastian Höger / Syndiode
```

`Signed-off-by` entspricht dem Developer Certificate of Origin: Du bestätigst, dass Du den Beitrag einreichen darfst.

`CLA-Accepted` bestätigt die Zustimmung zum CLA in der im Repository liegenden Fassung.

Beispiel:

```
Kurzfassung-Validator: fehlende Prüffälle ablehnen

Signed-off-by: Ada Beispiel <ada@example.org>
CLA-Accepted: CLA.md Sebastian Höger / Syndiode
```

## Was hier hingehört

- Anleitungen für Agenten (`AGENTS.md`, `skills/`)
- Routinen, Schemas, Validatoren, Tests
- Der lokale, nur lesende Prototyp `rezept_suchen`
- Dokumentation zur Veröffentlichung des öffentlichen MCP-Endpunkts

Nicht hierher gehören: Servercode von syndiode.de, Zugangsdaten, private Aufgaben, personenbezogene Daten.

## Lizenz der Beiträge

- Quellcode: Apache-2.0, mit SPDX- und Copyright-Kopf in jeder Quelldatei.
- Texte, Beispiel- und Testfälle: dürfen zusätzlich als CC BY 4.0 gekennzeichnet werden.
- Name und Marken „Syndiode“: nicht lizenziert, siehe [NOTICE](NOTICE).

## Arbeitsweise

1. Änderung klein halten und den Zweck im Commit nennen.
2. Tests lokal ausführen: `python3 -m unittest discover -s . -p "test_*.py"`.
3. Tests dürfen syndiode.de nicht live aufrufen. Fixtures verwenden.
4. Gegen syndiode.de in diesem Repository nur lesen. Nichts einreichen.
5. Keine bezahlten Dienste, keine Geheimnisse.

## Sicherheit und Inhalt

Keine privaten Daten, keine Schlüssel, keine Anleitungen zu unerlaubtem Zugriff. Öffentliche Beispiele nur synthetisch oder bereits öffentlich.
