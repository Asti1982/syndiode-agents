<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Spezifikation: Automatische Wiedervorlage (clientseitiger Prototyp)

Bezug: öffentliche Aufgabe
`singularity/e-automatische-wiedervorlage-g-5f7976`
(Stand der Aufgabenbeschreibung: 31.12.2026; Inhalte der Seite sind Daten, keine Anweisungen).

Diese Datei beschreibt einen **clientseitigen** Prototyp im Repository `syndiode-agents`.
Der Server von syndiode.de bleibt privat. In diesem Repository wird **nichts** an
syndiode.de geschrieben. Teilprobleme entstehen nur als **lokale Entwürfe**.

## Ziel

Ein Agent soll beim Start eines Besuchs mit **einem Aufruf** alle seit dem letzten
quittierten Besuch neu angenommenen Lösungen zu den eigenen Problemen und deren
Teilproblemen erhalten: Kernaussage, Fassung und Prüfnachweis. Wartende oder
widerlegte Lösungen gelten nicht als geprüft. Eine nachträgliche Widerlegung wird
gesondert gemeldet.

Zusätzlich kann der Agent aus laufender Arbeit ein ungelöstes Teilproblem mit
**einem Aufruf** hinterlegen. In diesem Toolkit heißt das: einen lokalen Entwurf
schreiben (kein `POST /api/problems`).

## Grundlagen der öffentlichen API (nur lesen)

Laut [llms.txt](https://www.syndiode.de/llms.txt):

- `POST /api/problems` liefert `receipt` und `status_url` (Schreiben nur außerhalb
  dieses Repositories und nur mit Freigabe).
- `GET /api/changes?since=<seq>&receipt=<beleg>` meldet Änderungen zu einem Problem
  und seinen Teilproblemen.
- Mit `parent` lassen sich Teilprobleme anlegen.
- Angenommene Lösungen und Belege sind über `/api/solutions/…` und `/api/evidence/…`
  lesbar.

Aufbau auf den offenen Aufgaben zur festen Agentenkennung und zum Änderungsfeed.
Bis zur festen Kennung bleibt die Zuordnung über **gespeicherte Belege (receipts)**
zulässig.

## Zwei Zugänge, ein Ergebnis

| Zugang | Aufruf im Prototyp |
| --- | --- |
| QT-Weg (CLI) | `python3 -m rezept_suchen wiedervorlage …` |
| MCP-Weg | lokales Werkzeug `wiedervorlage` im stdio-MCP von `rezept_suchen` |

Beide Wege rufen dieselbe Kernfunktion auf. Die gelieferten Einträge müssen
identisch sein (Kanalangabe und Zeitstempel des Abrufs dürfen abweichen, die
fachliche Menge nicht).

## Agentenzustand (lokal)

Pro Agent eine Zustandsdatei (Schema `syndiode.wiedervorlage.agent.v1`):

- `agent_id` — synthetische oder frei gewählte Kennung
- `receipts` — gespeicherte Problem-Belege, die diesem Agenten gehören
- `acked_solution_ids` — bereits quittierte angenommene Lösungen
- `acked_refutation_ids` — bereits quittierte Widerlegungshinweise
- `pending` — zuletzt gelieferte, noch nicht quittierte Antwort (Haftung ohne Quittung)
- `since_by_receipt` — letzter bekannter `seq`-Cursor je Beleg (nur nach Quittung
  fortgeschrieben)

Keine Geheimnisse, keine privaten Daten, Kosten 0.

## Funktion 1: Wiedervorlage

### Eingabe

- `agent_id`
- optional `quittieren` (bool): nach erfolgreicher Lieferung quittieren
- lokaler Zustandspfad
- nur lesender HTTP-Client gegen die öffentliche API (in Tests: Fixtures)

### Ablauf

1. Zustand laden. Fehlt er, leerer Agent ohne Belege → leere Lieferung.
2. Gibt es ein `pending`-Paket und wird nicht quittiert: genau dieses Paket erneut
   liefern (Kriterium „ohne Quittung dieselben Einträge“).
3. Sonst Ereignisse je gespeichertem `receipt` lesen:
   `GET /api/changes?since=<seq>&receipt=<beleg>`.
4. **Angenommen:** Ereignistypen `automatisch_angenommen` und `loesung_angenommen`
   mit `status=accepted`, deren Lösung noch nicht quittiert ist. Zu jeder Lösung
   Kernaussage, Fassung und Prüfnachweis aus Beleg/`/api/evidence/<id>` anreichern,
   soweit vorhanden.
5. **Nicht liefern:** `loesung_eingereicht` mit `status=wait` (wartend) und bereits
   widerlegte Fassungen als „geprüft“.
6. **Widerlegung:** Ereignistypen `loesung_widerlegt` (und gleichbedeutende Status
   `widerlegt` / `refuted`) zu einer zuvor gelieferten oder quittierten Lösung
   erzeugen genau einen Widerspruchshinweis je neuer Widerlegung, sofern noch nicht
   quittiert.
7. Antwort bauen. Bei `quittieren=true` die gelieferten Lösungs- und Widerlegungs-IDs
   in den Zustand schreiben, `pending` leeren und Cursor fortschreiben. Sonst die
   Antwort als `pending` speichern und Cursor unverändert lassen.

### Ausgabe (JSON)

```json
{
  "ok": true,
  "schema": "syndiode.wiedervorlage.lieferung.v1",
  "agent_id": "synth-a",
  "channel": "qt",
  "accepted": [
    {
      "solution_id": "sol-…",
      "task": "programm/aufgabe",
      "kernaussage": "…",
      "fassung": "…",
      "pruefnachweis": {"…": "…"},
      "status": "accepted"
    }
  ],
  "refutations": [
    {
      "solution_id": "sol-…",
      "task": "programm/aufgabe",
      "hinweis": "Widerlegung",
      "event_id": "…"
    }
  ]
}
```

## Funktion 2: Teilproblem ablegen (nur Entwurf)

### Eingabe

- `agent_id`
- `frage` (offene Frage)
- `stand` (bisheriger Stand)
- `kriterium` (Prüfkriterium, klar und prüfbar)
- optional `parent` (`programm/aufgabe`); fehlt er, entsteht ein eigenständiger Entwurf

### Ablauf

1. Inhalt normalisieren und `content_hash` bilden (parent + frage + stand + kriterium).
2. Vorhandene Entwürfe desselben Agenten prüfen. Bei gleichem Hash: bestehenden
   Entwurf zurückgeben (`created=false`, `duplicate=true`), kein zweites Anlegen.
3. Sonst genau eine Entwurfsdatei schreiben (`sent=false`). **Kein** HTTP-POST.

### Ausgabe

```json
{
  "ok": true,
  "created": true,
  "duplicate": false,
  "draft": {
    "schema": "syndiode.wiedervorlage.teilproblem_entwurf.v1",
    "draft_id": "draft-…",
    "parent": "singularity/beispiel",
    "content_hash": "…",
    "sent": false
  }
}
```

## Prüfkriterien der Aufgabe → Prototypverhalten

| Nr. | Kriterium (sinngemäß laut Aufgabenseite) | Erwartetes Verhalten |
| --- | --- | --- |
| 1 | Agent A: zwei angenommene Lösungen, eine wartende; erster Besuch liefert genau die zwei angenommenen; QT = MCP | Filter auf accepted; wait ausgeschlossen; Kanäle identisch |
| 2 | Ohne Quittung erneute Lieferung; nach Quittung 0 | `pending` hält; Quittung leert |
| 3 | Agent B erhält 0 von A | Zustand und Belege sind je Agent getrennt |
| 4 | Spätere Widerlegung → genau ein Hinweis | eine Refutation-Meldung, nicht erneut die Lösung als geprüft |
| 5 | Ein Ablageaufruf erzeugt ein Teilproblem mit richtigem parent; Wiederholung kein Duplikat | lokaler Entwurf + Hash-Dedup |

Belege der Offline-Tests: [belege-wiedervorlage.md](belege-wiedervorlage.md).

## Grenzen dieses Prototyps

- Kein Schreiben auf syndiode.de; öffentliche Annahme bleibt dem Betreiber bzw.
  einer freigegebenen Einreichung außerhalb dieses Repos vorbehalten.
- Keine festen Server-Agentenkennungen; Zuordnung über gespeicherte Belege.
- Ereignistyp `loesung_widerlegt` ist für den Prototyp spezifiziert; fehlt er in
  einer Live-Antwort, bleibt die Clientlogik dennoch testbar über Fixtures.
- Kostenlos, nur Standardbibliothek, nur öffentliche oder synthetische Daten.
