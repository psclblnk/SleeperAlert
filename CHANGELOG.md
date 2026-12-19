# Changelog

## Repository
- Als Home-Assistant-App-Repository aufgebaut (`repository.yaml`, App im Ordner `sleeper_tv/`): Installation und Updates direkt aus GitHub.

## 1.4.1
- Score-Leiste: Demo-Modus (`scorebug_team: demo DET`) – ein ausgedachtes Spiel punktet alle 25 Sekunden.
- Vorschauseite: Bereich zum Testen der Score-Leiste mit eigenem Song.

## 1.4.0
- Neue Sounds für alle Karten; Stadionjubel, Buhrufe, „Ooooh“ und „Awww“ aus einzelnen Stimmen statt Rauschen.
- Lautstärke und Länge des Jubels richten sich nach den Punkten des Plays.
- Eigene Sounddateien im Ordner `share/sleeper_tv/sounds` ersetzen den erzeugten Sound.
- Score-Leiste spielt bei einem Touchdown des eingestellten Teams dessen Song aus `share/sleeper_tv/songs`.

## 1.3.0
- Big Plays: Ball fliegt auf einem Mini-Spielfeld von der echten Start- zur Endposition (ESPN Play-by-Play), Strecke im Text („ATL 20 → TB 22“).
- Neue Option `field_position`.

## 1.2.1
- Score-Leiste ohne äußeren Rahmen, füllt das Fenster vollständig.

## 1.2.0
- Live-Score-Leiste für College Football und NFL (ESPN-Daten), kehrt nach Fantasy-Pop-ups zurück.

## 1.1.4
- Karten passen sich der tatsächlichen Fenstergröße des Fire TV an (Pixeldichte 2).

## 1.1.1
- Kein weißer Rand mehr um die Karten.

## 1.1.0
- Animierte Karten mit Teamfarben, Konfetti und Sounds; neue Ereignisse On Fire, Hat Trick, Home Run, Führungswechsel, Sacks.
- Test-Karte beim Start.

## 1.0.1
- Konfiguration wird im Add-on zuverlässig gefunden.

## 1.0.0
- Erste Version: Sleeper-Live-Stats, PiPup-Pop-ups mit Spielerfoto, Home-Assistant-App.
