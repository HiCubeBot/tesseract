# Datenschutz

**Deutsch** · [English](en/datenschutz.md)

Einstellungen › Datenschutz zeigt, welche personenbezogenen Daten Tesseract speichert, und stellt
auf Wunsch datensparsame Werte ein. Das ersetzt **keine Rechtsberatung**: Ob ein Betrieb die DSGVO
einhält, hängt auch davon ab, wofür er Tesseract nutzt und was die Dienste dahinter speichern.

Nach einem Update ändert sich nichts von selbst. Alle Fristen unten sind ab Werk aus, bis auf die
Aufbewahrung der Logs (14 Tage).

## Was wo gespeichert ist

| Daten | Ort | Frist ab Werk | Empfohlen |
|---|---|---|---|
| Zugriffs-Logs (IP, Adresse, Gerät, User-Agent) | Datenbank | 14 Tage | 14 Tage, IP nach 7 Tagen gekürzt |
| Zugriffs- und WAF-Log von Caddy | Datei je Node | nach Größe | 14 Tage |
| Zugriffs-Logs im externen Speicher | Loki, VictoriaLogs | 90 Tage | 14 Tage, IP gekürzt |
| Adressen für „verschiedene Adressen“ | Datenbank | keine | Kennung, Schlüssel wechselt monatlich |
| Standorte und Warnungen | Datenbank | wie Logs | aus oder bewusst an |
| Audit-Log (Namen, IP) | Datenbank | keine | 180 Tage |
| Personen, Geräte, Einladungen | Datenbank | bis zum Löschen | bis zum Löschen |
| Backups | eigenes Ziel, verschlüsselt | 14 Stück | höchstens 30 Stück |

Tageswerte der Statistik (Anfragen je Host, Statuscodes, Clients) enthalten keine Personen und
bleiben erhalten.

## Empfohlene Einstellungen anwenden

Der Knopf zeigt zuerst eine Vorschau: was sich ändert und wie viele Einträge dabei gelöscht oder
gekürzt werden. Einzelne Punkte lassen sich abwählen. Sobald Daten verloren gehen, braucht es eine
ausdrückliche Bestätigung – vorher ein Backup anlegen, wenn die Daten noch gebraucht werden. Unter
„Eigene Werte“ gilt derselbe Ablauf. Jede Änderung steht im Audit-Log.

`TESSERACT_LOGS_DAYS` in der `.env` hat Vorrang und lässt sich nur dort ändern. Die Frist des
externen Log-Speichers liegt in einem anderen Container:

```bash
VICTORIALOGS_RETENTION=14d
LOKI_RETENTION=336h
```

Danach den Container neu starten und den Punkt bestätigen. Liest Tesseract Logs und Statistik aus
diesem Speicher, reichen beide nur noch so weit zurück.

## Folgen der einzelnen Punkte

- **IP-Adressen kürzen** (IPv4 auf /24, IPv6 auf /48): Vor der Frist bleibt die volle Adresse, denn
  Auto-Sperre, WAF und Anmelde-Bremse brauchen sie. Danach finden Suche und Absender-Auswertung nur
  noch das Netz. Aktive Sperren behalten die volle Adresse, bis sie enden. Im Audit-Log bleiben
  Adressen bis zu dessen Frist stehen, weil sich Einträge dort nicht ändern lassen.
- **Externer Log-Speicher:** Einträge lassen sich dort nicht nachträglich kürzen. Deshalb kürzt
  Tesseract vor dem Senden. Schon gesendete Einträge bleiben bis zur Frist des Speichers.
- **Parameter in Adressen:** `/suche?q=Name` wird zu `/suche?q=***`. In den Log-Dateien von Caddy
  stehen sie bis zu deren Frist weiter vollständig, sonst ließen sich WAF-Treffer nicht zuordnen.
- **Besucher zählen:** Statt der Adresse wird ein HMAC gespeichert. Zum Monatswechsel verschwinden
  Schlüssel und Kennungen, nur die Anzahl bleibt. Wer in zwei Monaten kommt, zählt zweimal.
- **Log-Dateien:** Ab Caddy 2.11 wechselt die Datei täglich. Meldet ein Node keine Caddy-Version,
  wechselt sie nach 10 MB und kann bei wenig Verkehr länger liegen.
- **Standorte aus:** löscht alle gespeicherten Standorte; Warnungen bei auffälligem Ortswechsel
  ([standorte.md](standorte.md)) entfallen.

## Audit-Log und Prüfsummenkette

Mit einer Frist löscht Tesseract immer nur die ältesten Einträge. Die Prüfsumme des letzten
gelöschten bleibt als Kontrollpunkt gespeichert, dort beginnt die Prüfung. Eine Manipulation fällt
weiterhin auf. Die Seite „Audit-Log“ nennt die Zahl der gelöschten Einträge.

## Auskunft und Löschen

Unter **Nutzer** › Person:

- **Auskunft** (JSON oder CSV): Stammdaten, Gruppen, freigegebene Hosts, Geräte, Einladungen,
  Anmeldungen, Standorte, Zugriffe der Geräte und Einträge im Audit-Log. Schlüssel, Codes und
  Passwörter sind nicht enthalten. Die Auskunft umfasst auch Einträge, die andere Personen nennen
  können – vor dem Weitergeben durchsehen.
- **Löschen** entfernt die Person mit Geräten, Anmeldungen und Standorten. Der Name bleibt im
  Audit-Log, die Zugriffe bleiben ohne Gerät im Log.
- **Mit allen Spuren löschen** entfernt zusätzlich die Zugriffe der Geräte und ersetzt den Namen im
  Audit-Log und im Verlauf der Hosts durch ein Pseudonym. Dafür prüft Tesseract die Kette, rechnet
  sie ab dem ersten geänderten Eintrag neu und hält alte und neue Prüfsumme fest. Ist die Kette
  beschädigt, bricht der Vorgang ab, ohne etwas zu löschen.

Gesucht wird der Name als ganzes Wort. Trägt jemand anderes denselben Namen, betrifft es auch
dessen Einträge. Nicht erreichbar sind der externe Log-Speicher, Backups, der Git-Verlauf und LDAP;
Tesseract weist vor dem Löschen darauf hin.

## Von Hand zu erledigen

Mit Datum und Notiz bestätigen: Datenschutzerklärung nennt die Protokollierung, Nutzer sind
informiert, Verträge zur Auftragsverarbeitung liegen vor, Verzeichnis der Verarbeitungstätigkeiten
ist aktuell. Welche Dritten beteiligt sind, zeigt die Liste „Verbindungen zu Dritten“.
