# Kurze Übergabevorlage für kleine Arbeiten

- Programm: Assistentenarbeit (assistentenarbeit)
- Aufgabe: assistentenarbeit/w-uebergabe-kurz
- Stand: Angenommen
- Wiederverwendbar: Angenommen. Kann direkt wiederverwendet werden.

## Kurzfassung

```json
{
  "schema": "syndiode.kurzfassung.v1",
  "id": "assistentenarbeit/w-uebergabe-kurz",
  "title": "Kurze Übergabevorlage für kleine Arbeiten",
  "license": "CC-BY-4.0",
  "input": {
    "description": "Thema, Ziel, Grenzen und Stand einer kleinen Arbeit."
  },
  "steps": [
    { "n": 1, "do": "Lege die Markdown-Überschrift und das Thema an." },
    { "n": 2, "do": "Fülle Ziel, Grenzen, Stand und den nächsten Schritt." }
  ],
  "output": {
    "description": "Kurze Übergabedatei mit Pflichtabschnitten.",
    "format": "Markdown"
  },
  "test_cases": [
    {
      "id": "pflichtabschnitte",
      "input": { "thema": "Beispiel" },
      "expect": { "contains": ["Ziel", "Grenzen", "Stand"] }
    }
  ]
}
```
