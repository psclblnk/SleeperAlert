# SleeperAlert – Fantasy-Football-Pop-ups auf dem Fire TV

SleeperAlert zeigt animierte Einblendungen über dem laufenden Football-Stream (DAZN, NFL Game Pass, Disney+ …) auf dem Fire TV, sobald einer deiner **Sleeper**-Fantasy-Spieler punktet – egal, welches Spiel gerade läuft. Dazu gibt es eine **Live-Score-Leiste** für einzelne Spiele, etwa College-Football-Übertragungen ohne eigene Einblendungen.

Es läuft als **Home-Assistant-App (Add-on)** auf einem Raspberry Pi und blendet über die Android-App **PiPup** auf dem Fire TV ein.

![Alle Karten](docs/images/alle-karten.png)

## Funktionen

**Fantasy-Karten** (animiert, mit Spielerfoto, Teamfarben, Punkten und Matchup-Stand)

| Karte | Wann | Sound |
|---|---|---|
| Touchdown | Pass-, Lauf-, Catch-, Return- oder Defense-TD | Pfiff, Horn, Stadionjubel |
| On Fire | 2. Touchdown eines Spielers am selben Tag | Feuerknistern, Horn, Jubel |
| Hat Trick | 3. Touchdown („3 TDs“-Stempel) | drei Hornstöße, Jubel |
| Big Play | viele Yards in einem Spielzug | Whoosh nach Länge, „Ooooh“ |
| Home Run | Big Play ab 50 Yards | Überschallknall, Jubel |
| Meilenstein | 100 Lauf-/Fang-Yards oder 300 Pass-Yards | „Ka-ching“, Stempel |
| Field Goal / Boom! 50+ | Field Goal deines Kickers | Kick, Pfiff, Applaus / Kanone |
| Defense | INT, Fumble Recovery, Safety, optional Sack | Helm-Crash, Jubel |
| 2-Point | 2-Point-Conversion | zwei Trommelschläge |
| Autsch | geworfene Interception, verlorener Fumble | Plattenkratzer, „Awww“ |
| Gegner-TD | Touchdown eines Spielers deines Gegners | Buhrufe |
| Du führst / Überholt | Führungswechsel im Matchup | Orgel-Fanfare / Alarm |

- Punkte werden mit den **Scoring-Regeln deiner Liga** berechnet; mehrere Ligen gleichzeitig sind möglich.
- Bei Big Plays fliegt der Ball auf einem Mini-Spielfeld von der **tatsächlichen Start- zur Endposition** des Spielzugs (ESPN Play-by-Play).
- Lautstärke und Länge des Jubels wachsen mit den Punkten des Plays.
- Alle Sounds werden in der Karte selbst erzeugt; jeder lässt sich durch eine eigene Datei ersetzen.

**Live-Score-Leiste** (ESPN-Daten, aktualisiert sich selbst)
- Spielstand mit Ranking, Viertel und Uhr, Down & Distance (Red Zone rot), Ballbesitz, Timeouts, letzter Spielzug als Laufschrift.
- „TOUCHDOWN“/„FIELD GOAL“-Blitz in Teamfarbe; optional der **Team-Song** bei einem Touchdown deines Teams.
- Kehrt nach jedem Fantasy-Pop-up automatisch zurück; zeigt den Endstand noch 10 Minuten.
- College Football und NFL; Demo-Modus zum Testen.

## Projektstruktur

```
SleeperAlert/
├── repository.yaml                   Macht das Repo zu einem Home-Assistant-App-Repository
├── sleeper_tv/                       Die Home-Assistant-App
│   ├── config.yaml                   App-Definition, Optionen und Version
│   ├── build.yaml                    Basis-Images je Architektur
│   ├── Dockerfile
│   ├── sleeper_tv.py                 Hauptprogramm (Python 3, nur Standardbibliothek)
│   ├── card.html                     Animierte Fantasy-Karte inkl. Sound-Erzeugung
│   └── scorebug.html                 Live-Score-Leiste
├── preview/
│   ├── kartenvorschau.html           Alle Karten + Score-Leiste im Browser testen (mit Sound)
│   └── walkout-vorschau.html         Entwurf: Vollbild-Walkout (noch nicht im Add-on)
├── standalone/config.example.json    Beispielkonfiguration für den Betrieb ohne Home Assistant
├── docs/
│   ├── EINRICHTUNG.md                Schritt-für-Schritt-Einrichtung (Fire TV, PiPup, Home Assistant)
│   └── images/
├── CHANGELOG.md
└── LICENSE
```

## Schnellstart

Die ausführliche Anleitung steht in [docs/EINRICHTUNG.md](docs/EINRICHTUNG.md). Kurzfassung:

1. **Fire TV:** PiPup installieren, Overlay-Berechtigung per ADB geben, PiPup einmal öffnen.
2. **Home Assistant:** *Einstellungen → Apps → App installieren → ⋮ → Repositories* → `https://github.com/psclblnk/SleeperAlert` hinzufügen, dann „Sleeper TV Alerts“ installieren.
3. **Konfiguration:** `sleeper_username` und `firetv_ip` eintragen, starten. Beim Start erscheint eine Test-Karte auf dem Fernseher.

## Konfiguration

Alle Optionen stehen im Reiter *Konfiguration* der App.

| Option | Standard | Bedeutung |
|---|---|---|
| `sleeper_username` | – | Dein Sleeper-Benutzername |
| `firetv_ip` | – | IP-Adresse des Fire TV (fest im Router vergeben) |
| `league_ids` | leer | Leer = alle Ligen der Saison, sonst nur die angegebenen |
| `animated_cards` | an | Animierte Karten; aus = einfache PiPup-Pop-ups |
| `sound` | an | Sounds abspielen |
| `test_popup_on_start` | an | Test-Karte beim Start |
| `poll_seconds` | 20 | Abfrageintervall für Sleeper |
| `delay_seconds` | 0 | Karten verzögern, falls der Stream hinter Sleeper herhängt |
| `popup_seconds` | 9 | Anzeigedauer einer Karte |
| `popup_position` | oben-rechts | Position der Karten |
| `only_starters` | an | Nur Starter melden (aus = auch Bank) |
| `notify_opponent_tds` | an | Touchdowns des Matchup-Gegners |
| `notify_turnovers` | an | Interceptions/Fumbles deiner Spieler |
| `notify_field_goals` | an | Field Goals deines Kickers |
| `notify_lead_changes` | an | Führungswechsel im Matchup |
| `notify_sacks` | aus | Sacks deiner Defense |
| `big_play_rush_yd` / `_rec_yd` / `_pass_yd` | 20 / 25 / 35 | Ab so vielen Yards in einem Spielzug gibt es ein Big Play |
| `milestone_rush_yd` / `_rec_yd` / `_pass_yd` | 100 / 100 / 300 | Yard-Marken für den Meilenstein |
| `card_port` | 8099 | Port, über den der Fire TV Karten, Sounds und Songs lädt |
| `field_position` | an | Feldposition bei Big Plays über ESPN ermitteln |
| `scorebug_team` | leer | Team für die Score-Leiste (z. B. `Texas`, `Detroit`); leer = aus; `demo DET` = Demo-Spiel |
| `scorebug_league` | college-football | `college-football` oder `nfl` |
| `scorebug_position` | unten-links | Position der Score-Leiste |
| `scorebug_delay_seconds` | 0 | Score-Leiste verzögern, passend zum Stream |

## Eigene Sounds und Team-Songs

Das Add-on legt in der Samba-Freigabe **`share`** den Ordner `sleeper_tv` an (`smb://homeassistant.local/share`). Dateien werden direkt gelesen, ein Neustart ist nicht nötig. Erlaubt sind `.mp3`, `.ogg`, `.wav`, `.m4a`, `.aac`; Groß-/Kleinschreibung ist egal.

**`sleeper_tv/sounds/`** – ersetzt den erzeugten Sound einer Karte:

| Datei | Karte | Datei | Karte |
|---|---|---|---|
| `td` | Touchdown | `fg` | Field Goal |
| `fire` | On Fire | `fg50` | Field Goal 50+ |
| `hattrick` | Hat Trick | `def` | Defense |
| `opp` | Gegner-TD | `two` | 2-Point |
| `big` | Big Play | `bad` | Autsch |
| `bigxl` | Home Run | `lead` | Du führst |
| `milestone` | Meilenstein | `lost` | Überholt |

**`sleeper_tv/songs/`** – Team-Song der Score-Leiste, benannt nach dem Teamkürzel, das die Leiste anzeigt (alternativ wie bei `scorebug_team` eingetragen):

`ARI` `ATL` `BAL` `BUF` `CAR` `CHI` `CIN` `CLE` `DAL` `DEN` `DET` `GB` `HOU` `IND` `JAX` `KC` `LV` `LAC` `LAR` `MIA` `MIN` `NE` `NO` `NYG` `NYJ` `PHI` `PIT` `SF` `SEA` `TB` `TEN` `WSH` – College z. B. `TEX`, `UGA`.

Sound- und Songdateien gehören nicht ins Repository (siehe `.gitignore`). Bitte nur Dateien aus legalen Quellen verwenden.

## Testen

- **Im Browser:** `preview/kartenvorschau.html` öffnen – alle Karten mit Animation und Sound, dazu ein Bereich zum Testen der Score-Leiste mit eigenem Song.
- **Auf dem Fernseher:** `scorebug_team` auf `demo DET` setzen – ein ausgedachtes Spiel punktet alle 25 Sekunden.
- **Ohne Home Assistant:** `standalone/config.example.json` nach `standalone/config.json` kopieren und anpassen, dann
  ```
  SLEEPER_TV_CONFIG=standalone/config.json python3 sleeper_tv/sleeper_tv.py --test
  ```
  Weitere Befehle: `--leagues` (Ligen und IDs), `--check` (überwachte Spieler), ohne Parameter Live-Modus.

## Entwicklung

- **Neue Version ausliefern:**
  1. Dateien ändern, in `sleeper_tv/config.yaml` die `version` erhöhen und einen Eintrag in `CHANGELOG.md` ergänzen.
  2. Committen und pushen: `git commit -am "…"`, `git tag vX.Y.Z`, `git push --follow-tags`.
  3. Home Assistant zeigt das Update von selbst an (sofort mit *App Store → ⋮ → Nach Updates suchen*) → *Aktualisieren*. Mit eingeschalteten automatischen Updates entfällt auch das.
- Ohne neue `version` erkennt Home Assistant keine Änderung.
- **Karte und Vorschau synchron halten:** Die Sound-Erzeugung steht in `card.html` zwischen `/*SFX-START*/` und `/*SFX-END*/`. Die Vorschauseite enthält eine Kopie davon und eine eingebettete Kopie der ganzen Karte; nach Änderungen an der Karte beide aktualisieren.
- Protokolle: Home Assistant → *Apps → Sleeper TV Alerts → Protokoll* (Zeiten in UTC).

## Datenquellen

- **Sleeper API** (`api.sleeper.app`): Ligen, Kader, Matchups, Spielerdatenbank – offiziell, ohne Schlüssel.
- **Sleeper Live-Stats** (`api.sleeper.com/stats`): inoffiziell. Fällt sie aus, meldet das Add-on Punkte-Sprünge aus dem Matchup.
- **ESPN** (`site.api.espn.com`): Scoreboard und Play-by-Play für Score-Leiste und Feldposition – inoffiziell, kann sich ohne Ankündigung ändern.

## Lizenz

[MIT](LICENSE). Privates Projekt, nicht mit Sleeper, ESPN, der NFL oder Amazon verbunden.
