# Einrichtung

Einmalig ca. 30 Minuten. Danach läuft alles automatisch.

Voraussetzungen: Fire TV mit Fire OS (nicht Vega OS), ein Raspberry Pi mit Home Assistant OS im selben Netz, ein Mac oder PC.

## 1. Fire TV vorbereiten

1. **Entwickleroptionen freischalten:** Einstellungen → *Mein Fire TV* → *Info* → 7× auf den Gerätenamen klicken.
2. Unter *Mein Fire TV → Entwickleroptionen*:
   - **ADB-Debugging** einschalten
   - **Apps unbekannter Herkunft installieren** für die App „Downloader“ erlauben
3. **IP-Adresse** notieren (*Mein Fire TV → Info → Netzwerk*) und im Router fest vergeben.

## 2. PiPup installieren

PiPup zeigt die Einblendungen über anderen Apps an. Der Original-Entwickler stellt keine fertige Datei bereit; eine gepflegte Abwandlung mit unverändertem App-Namen (`nl.rogro82.pipup`) gibt es hier:

1. App **„Downloader“** aus dem Amazon Appstore installieren.
2. Im Downloader `github.com/steffjenl/PiPup/releases` öffnen und bei der neuesten Version die `.apk` installieren (Alternative: `github.com/desertblade/PiPup/releases`).

## 3. Overlay-Berechtigung geben

Ohne diese Berechtigung erscheint nichts über DAZN & Co. Am einfachsten über Home Assistant:

1. *Einstellungen → Geräte & Dienste → Integration hinzufügen → **Android Debug Bridge***. Host = IP des Fire TV, Port 5555, sonst nichts. Auf dem Fernseher „Von diesem Computer immer zulassen“ bestätigen.
2. *Entwicklerwerkzeuge → Aktionen* (YAML-Modus):
   ```yaml
   action: androidtv.adb_command
   target:
     entity_id: media_player.fire_tv   # deine Fire-TV-Entität
   data:
     command: appops set nl.rogro82.pipup SYSTEM_ALERT_WINDOW allow
   ```
3. **PiPup einmal öffnen** (auch nach jedem Neustart des Fire TV).

Test vom Mac aus (Terminal):
```
curl -X POST -H "Content-Type: application/json" -d '{"duration":8,"title":"Test","message":"Hallo"}' http://<FIRE-TV-IP>:7979/notify
```

**Fehlersuche:** `nc -vz <FIRE-TV-IP> 5555` – „Connection refused“ heißt: ADB-Debugging ist aus oder die IP gehört zu einem anderen Gerät.

## 4. App in Home Assistant installieren

1. *Einstellungen → Apps → App installieren* → ⋮ oben rechts → **Repositories** → `https://github.com/psclblnk/SleeperAlert` hinzufügen.
2. Im App Store erscheint **„Sleeper TV Alerts“** → installieren (der erste Build auf dem Pi dauert einige Minuten).
3. Reiter *Konfiguration*: `sleeper_username` und `firetv_ip` eintragen, speichern, starten.
4. Reiter *Protokoll*: Es sollte „Überwache … Liga(en)“ stehen, und auf dem Fernseher erscheint eine Test-Karte.
5. Optional im Reiter *Info* **automatische Updates** einschalten.

**Updates:** Neue Versionen erscheinen in Home Assistant als „Update verfügbar“, sobald sie im Repository liegen und die `version` in `sleeper_tv/config.yaml` erhöht wurde. Sofort prüfen: *App Store → ⋮ → Nach Updates suchen*.

**Für Sounds und Songs** (Schritt 6) wird weiterhin die App **„Samba share“** gebraucht.

## 5. Score-Leiste (optional)

- `scorebug_team` eintragen, z. B. `Texas` oder `Texas, Georgia`; `scorebug_league` auf `college-football` oder `nfl`.
- Die Leiste erscheint ab 30 Minuten vor Kickoff und zeigt den Endstand noch 10 Minuten.
- Abschalten: `scorebug_team` leeren und neu starten (die Leiste verschwindet spätestens nach 15 Minuten).
- Testen: `demo DET`.

## 6. Eigene Sounds und Team-Songs (optional)

Siehe [README](../README.md#eigene-sounds-und-team-songs). Ordner: Samba-Freigabe `share` → `sleeper_tv/sounds` und `sleeper_tv/songs`.
