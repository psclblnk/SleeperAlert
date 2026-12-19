#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sleeper -> Fire TV
==================
Zeigt Pop-ups (mit Spielerfoto) auf dem Fire TV, sobald einer deiner
Sleeper-Fantasy-Spieler einen Touchdown, ein Big Play o. ä. macht –
direkt über DAZN / Game Pass, egal welches Spiel gerade läuft.

Benötigt nur Python 3.8+ (keine Zusatzpakete) und die App "PiPup" auf dem Fire TV.

Aufruf:
  python sleeper_tv.py --leagues   # zeigt deine Ligen + IDs
  python sleeper_tv.py --check     # zeigt, welche Spieler überwacht werden
  python sleeper_tv.py --test      # schickt ein Demo-Pop-up an den Fire TV
  python sleeper_tv.py             # Live-Modus (am Spieltag laufen lassen)
"""
import argparse
import base64
import collections
import re
import http.server
import json
import socket
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://api.sleeper.app/v1"
# Live-Statistiken (inoffizieller Sleeper-Endpunkt, zwei Varianten als Fallback)
STATS_URLS = [
    "https://api.sleeper.com/stats/nfl/{season}/{week}?season_type={stype}",
    "https://api.sleeper.app/v1/stats/nfl/{stype}/{season}/{week}",
]
HEADSHOT = "https://sleepercdn.com/content/nfl/players/{pid}.jpg"
TEAM_LOGO = "https://sleepercdn.com/images/team_logos/nfl/{team}.png"

HERE = os.path.dirname(os.path.abspath(__file__))
# Im Home-Assistant-Add-on: Config = /data/options.json, Cache in /data
HA_OPTIONS = "/data/options.json"
IN_ADDON = os.path.exists(HA_OPTIONS)
CONFIG_PATH = os.environ.get("SLEEPER_TV_CONFIG") or (HA_OPTIONS if IN_ADDON else os.path.join(HERE, "config.json"))
DATA_DIR = os.environ.get("SLEEPER_TV_DATA") or ("/data" if IN_ADDON else HERE)
PLAYERS_CACHE = os.path.join(DATA_DIR, "players_cache.json")
MEDIA_ROOT = "/share/sleeper_tv" if os.path.isdir("/share") else os.path.join(HERE, "media")
SOUND_DIR = os.path.join(MEDIA_ROOT, "sounds")   # eigene Sounds, z. B. td.mp3 – ersetzt den erzeugten Sound
SONG_DIR = os.path.join(MEDIA_ROOT, "songs")     # Team-Songs für die Score-Leiste, z. B. DET.mp3
MEDIA_EXT = (".mp3", ".ogg", ".wav", ".m4a", ".aac")
MEDIA_TYPES = {".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac"}


def media_file(folder, names):
    """Erste vorhandene Datei zu einem der Namen (Groß-/Kleinschreibung egal)."""
    try:
        files = {f.lower(): f for f in os.listdir(folder)}
    except OSError:
        return None
    for n in names:
        for ext in MEDIA_EXT:
            hit = files.get((str(n) + ext).lower())
            if hit:
                return hit
    return None


def ensure_media_dirs():
    for d in (SOUND_DIR, SONG_DIR):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass

DEFAULTS = {
    "sleeper_username": "",
    "league_ids": [],
    "firetv_ip": "",
    "poll_seconds": 20,
    "delay_seconds": 0,
    "popup_seconds": 9,
    "popup_position": "oben-rechts",
    "only_starters": True,
    "notify_opponent_tds": True,
    "notify_turnovers": True,
    "notify_field_goals": True,
    "big_play_yards": {"rush_yd": 20, "rec_yd": 25, "pass_yd": 35},
    "milestones": {"rush_yd": 100, "rec_yd": 100, "pass_yd": 300},
    "fallback_min_points_jump": 3.0,
    "animated_cards": True,
    "sound": True,
    "notify_lead_changes": True,
    "notify_sacks": False,
    "test_popup_on_start": True,
    "card_port": 8099,
    "card_host": "",
    "card_width": 560,
    "card_height": 230,
    "field_position": True,
    "scorebug_team": "",
    "scorebug_league": "college-football",
    "scorebug_position": "unten-links",
    "scorebug_delay_seconds": 0,
    "scorebug_width": 600,
    "scorebug_height": 90,
}
POSITIONS = {"oben-rechts": 0, "oben-links": 1, "unten-rechts": 2, "unten-links": 3, "mitte": 4}

# --- Ereignisse ------------------------------------------------------------
TD_EVENTS = [
    ("pass_td", "Passing-Touchdown"),
    ("rush_td", "Rushing-Touchdown"),
    ("rec_td", "Receiving-Touchdown"),
    ("kr_td", "Kick-Return-Touchdown"),
    ("pr_td", "Punt-Return-Touchdown"),
    ("def_td", "Defensive Touchdown"),
    ("st_td", "Special-Teams-Touchdown"),
]
TWO_PT = [
    ("pass_2pt", "2-Point-Conversion (Pass)"),
    ("rush_2pt", "2-Point-Conversion (Lauf)"),
    ("rec_2pt", "2-Point-Conversion (Catch)"),
]
DEF_EVENTS = [("int", "Interception"), ("fum_rec", "Fumble Recovery"), ("safe", "Safety")]
TURNOVERS = [("pass_int", "Interception geworfen"), ("fum_lost", "Fumble verloren")]
YARD_LABEL = {"rush_yd": "Rushing-Yards", "rec_yd": "Receiving-Yards", "pass_yd": "Passing-Yards"}

# Art -> (Titelfarbe, Überschrift)
STYLE = {
    "td":   ("#FFD54F", "🏈 TOUCHDOWN!"),
    "big":  ("#4FC3F7", "⚡ BIG PLAY"),
    "good": ("#81C784", "✅ PUNKTE"),
    "bad":  ("#FF5252", "⚠️ AUTSCH"),
    "opp":  ("#B0BEC5", "😬 GEGNER-TOUCHDOWN"),
}
PRIORITY = ["td", "bad", "good", "big"]


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def fmt(x):
    return f"{x:.1f}".replace(".", ",")


def http_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "sleeper-tv-alerts/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def load_config():
    if not os.path.exists(CONFIG_PATH):
        sys.exit(f"Konfiguration fehlt (erwartet: {CONFIG_PATH}).")
    with open(CONFIG_PATH, encoding="utf-8") as f:
        user = json.load(f)
    cfg = dict(DEFAULTS)
    cfg["big_play_yards"] = dict(DEFAULTS["big_play_yards"])
    cfg["milestones"] = dict(DEFAULTS["milestones"])
    for k, v in user.items():
        if k.startswith("_"):
            continue
        # flache Add-on-Optionen, z. B. big_play_rec_yd / milestone_pass_yd
        if k.startswith("big_play_") and k[9:] in YARD_LABEL:
            cfg["big_play_yards"][k[9:]] = v
        elif k.startswith("milestone_") and k[10:] in YARD_LABEL:
            cfg["milestones"][k[10:]] = v
        else:
            cfg[k] = v
    cfg["league_ids"] = [str(x) for x in (cfg["league_ids"] or []) if str(x).strip()]
    if not cfg["sleeper_username"]:
        sys.exit("Bitte 'sleeper_username' eintragen (im Add-on: Reiter Konfiguration).")
    return cfg


# --- Sleeper-Daten -----------------------------------------------------------
def load_players():
    """Spielerdatenbank (Name/Position/Team), einmal pro Tag neu geladen (~5 MB)."""
    if os.path.exists(PLAYERS_CACHE) and time.time() - os.path.getmtime(PLAYERS_CACHE) < 86400:
        with open(PLAYERS_CACHE, encoding="utf-8") as f:
            cached = json.load(f)
        if any("espn" in v for v in list(cached.values())[:200]):   # alter Cache ohne ESPN-IDs -> neu laden
            return cached
    log("Lade Sleeper-Spielerdatenbank …")
    data = http_json(f"{API}/players/nfl", timeout=90)
    slim = {}
    for pid, p in data.items():
        name = p.get("full_name") or f"{p.get('first_name', '')} {p.get('last_name', '')}".strip()
        slim[pid] = {"name": name or pid, "pos": p.get("position") or "", "team": p.get("team") or "",
                     "espn": str(p.get("espn_id") or "")}
    with open(PLAYERS_CACHE, "w", encoding="utf-8") as f:
        json.dump(slim, f)
    return slim


def player_info(players, pid):
    return players.get(pid) or {"name": pid, "pos": "DEF" if pid.isalpha() else "", "team": pid if pid.isalpha() else ""}


def nfl_state():
    s = http_json(f"{API}/state/nfl")
    stype = s.get("season_type") or "regular"
    if stype == "off":
        stype = "regular"
    return str(s.get("season")), int(s.get("week") or s.get("display_week") or 1), stype


def get_user_id(username):
    u = http_json(f"{API}/user/{username}")
    if not u:
        sys.exit(f"Sleeper-User '{username}' nicht gefunden.")
    return u["user_id"]


def fetch_stats(season, week, stype):
    """Live-Stats aller Spieler als {player_id: {stat: wert}} – oder None bei Fehler."""
    for tpl in STATS_URLS:
        try:
            data = http_json(tpl.format(season=season, week=week, stype=stype), timeout=20)
        except Exception:
            continue
        if isinstance(data, list):
            return {str(e["player_id"]): (e.get("stats") or {}) for e in data if e.get("player_id")}
        if isinstance(data, dict) and data:
            return {str(k): v for k, v in data.items() if isinstance(v, dict)}
    return None


def stats_for(stats, pid):
    return stats.get(pid) or stats.get(f"TEAM_{pid}") or {}


def fantasy_points(s, scoring):
    return sum(v * scoring.get(k, 0) for k, v in s.items() if isinstance(v, (int, float)))


class League:
    def __init__(self, raw, uid):
        self.id = raw["league_id"]
        self.name = raw.get("name") or self.id
        self.scoring = raw.get("scoring_settings") or {}
        self.uid = uid
        self.my_rid = None
        self.owner_names = {}
        self.mine, self.opp, self.my_starters = set(), set(), set()
        self.my_pts = self.opp_pts = 0.0
        self.opp_name = "?"
        self.players_points = {}

    def refresh_rosters(self):
        rosters = http_json(f"{API}/league/{self.id}/rosters") or []
        users = {u["user_id"]: (u.get("display_name") or u.get("username") or "?")
                 for u in (http_json(f"{API}/league/{self.id}/users") or [])}
        for r in rosters:
            owners = [r.get("owner_id")] + (r.get("co_owners") or [])
            self.owner_names[r["roster_id"]] = users.get(r.get("owner_id"), f"Team {r['roster_id']}")
            if self.uid in owners:
                self.my_rid = r["roster_id"]

    def refresh_matchup(self, week):
        ms = http_json(f"{API}/league/{self.id}/matchups/{week}") or []
        me = next((m for m in ms if m.get("roster_id") == self.my_rid), None)
        if not me:
            return
        clean = lambda xs: {p for p in (xs or []) if p and p != "0"}
        self.my_starters = clean(me.get("starters"))
        self.mine = clean(me.get("players")) or self.my_starters
        self.my_pts = me.get("points") or 0.0
        self.players_points = dict(me.get("players_points") or {})
        opp = None
        if me.get("matchup_id") is not None:
            opp = next((m for m in ms if m.get("matchup_id") == me["matchup_id"]
                        and m.get("roster_id") != self.my_rid), None)
        if opp:
            self.opp = clean(opp.get("starters"))
            self.opp_pts = opp.get("points") or 0.0
            self.opp_name = self.owner_names.get(opp["roster_id"], "Gegner")
            self.players_points.update(opp.get("players_points") or {})
        else:
            self.opp, self.opp_pts, self.opp_name = set(), 0.0, "–"

    def scoreline(self, multi):
        prefix = f"{self.name}: " if multi else "Matchup: "
        return f"{prefix}{fmt(self.my_pts)} : {fmt(self.opp_pts)} vs. {self.opp_name}"


def load_leagues(cfg, uid, season):
    raw = http_json(f"{API}/user/{uid}/leagues/nfl/{season}") or []
    if cfg["league_ids"]:
        wanted = {str(x) for x in cfg["league_ids"]}
        raw = [l for l in raw if l["league_id"] in wanted]
    if not raw:
        sys.exit("Keine passende Liga gefunden – prüfe 'league_ids' (python sleeper_tv.py --leagues).")
    return [League(l, uid) for l in raw]


# --- Ereignis-Erkennung -------------------------------------------------------
TD_KEYS = [k for k, _ in TD_EVENTS]


def detect_events(prev, cur, pos, cfg):
    """Liste von (art, text, extra). Arten: td, two, def, fg, fg50, bad, big, bigxl, milestone"""
    d = lambda k: (cur.get(k) or 0) - (prev.get(k) or 0)
    ev = []
    for k, label in TD_EVENTS:
        n = d(k)
        if n > 0:
            ev.append(("td", label if n == 1 else f"{int(n)}× {label}", {}))
    for k, label in TWO_PT:
        if d(k) > 0:
            ev.append(("two", label, {}))
    if pos == "DEF":
        for k, label in DEF_EVENTS:
            if d(k) > 0:
                ev.append(("def", label, {}))
        if cfg["notify_sacks"] and d("sack") > 0:
            ev.append(("def", "Sack" if d("sack") == 1 else f"{int(d('sack'))} Sacks", {}))
    if pos == "K" and cfg["notify_field_goals"] and d("fgm") > 0:
        long_fg = d("fgm_50p") > 0
        ev.append(("fg50" if long_fg else "fg", "50+-Yard-Field-Goal!" if long_fg else "Field Goal", {}))
    if cfg["notify_turnovers"]:
        for k, label in TURNOVERS:
            if d(k) > 0:
                ev.append(("bad", label, {}))
    has_td = any(e[0] == "td" for e in ev)
    for k, thr in cfg["big_play_yards"].items():
        y = d(k)
        if not has_td and y >= thr:
            ev.append(("bigxl" if y >= 50 else "big", f"{int(y)} {YARD_LABEL.get(k, k)} in einem Play", {"yards": int(y)}))
    for k, m in cfg["milestones"].items():
        if (prev.get(k) or 0) < m <= (cur.get(k) or 0):
            ev.append(("milestone", f"{m}+ {YARD_LABEL.get(k, k)} erreicht", {"stamp": f"{m} YDS"}))
    return ev


# Kartenvariante -> klassischer Pop-up-Stil
CLASSIC = {"td": "td", "fire": "td", "hattrick": "td", "big": "big", "bigxl": "big", "bad": "bad", "opp": "opp",
           "fg": "good", "fg50": "good", "def": "good", "two": "good", "milestone": "good", "good": "good"}
VARIANT_PRIORITY = ["td", "bad", "fg50", "fg", "def", "two", "bigxl", "milestone", "big"]


# --- Animierte Karte (wird vom Add-on selbst ausgeliefert) ---------------------
CARD_FILE = os.path.join(HERE, "card.html")
SCOREBUG_FILE = os.path.join(HERE, "scorebug.html")
_card_url_base = None
_base_url = None


def local_ip(target):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target or "8.8.8.8", 7979))
        return s.getsockname()[0]
    finally:
        s.close()


def start_card_server(cfg):
    global _card_url_base, _base_url
    if _base_url:
        return
    if not cfg["animated_cards"] and not cfg["scorebug_team"]:
        return
    if not os.path.exists(CARD_FILE):
        log("card.html fehlt – nutze klassische Pop-ups.")
        cfg["animated_cards"] = False
    html = open(CARD_FILE, "rb").read() if os.path.exists(CARD_FILE) else b""
    sb_html = open(SCOREBUG_FILE, "rb").read() if os.path.exists(SCOREBUG_FILE) else b""

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path = urllib.parse.unquote(self.path.split("?")[0])
            if path.startswith("/sounds/") or path.startswith("/songs/"):
                folder = SOUND_DIR if path.startswith("/sounds/") else SONG_DIR
                name = os.path.basename(path)
                fp = os.path.join(folder, name)
                ext = os.path.splitext(name)[1].lower()
                if ext not in MEDIA_TYPES or not os.path.isfile(fp):
                    self.send_response(404)
                    self.end_headers()
                    return
                with open(fp, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", MEDIA_TYPES[ext])
                self.send_header("Cache-Control", "max-age=3600")
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/scorebug.json":
                body, ctype = json.dumps(scorebug_current() or {}).encode("utf-8"), "application/json"
            elif path == "/scorebug":
                body, ctype = sb_html, "text/html; charset=utf-8"
            else:
                body, ctype = html, "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    port = int(cfg["card_port"])
    try:
        srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), H)
    except OSError as e:
        log(f"Karten-Server konnte Port {port} nicht öffnen ({e}) – nutze klassische Pop-ups.")
        cfg["animated_cards"] = False
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host = cfg.get("card_host") or local_ip(cfg["firetv_ip"])
    _base_url = f"http://{host}:{port}"
    if cfg["animated_cards"]:
        _card_url_base = f"{_base_url}/card"
        log(f"Animierte Karten aktiv: {_card_url_base}")


def card_payload(cfg, data):
    data = dict(data, dur=cfg["popup_seconds"], sound=1 if cfg["sound"] else 0)
    own = media_file(SOUND_DIR, [data.get("v")])
    if own and _base_url:
        data["snd"] = f"{_base_url}/sounds/{urllib.parse.quote(own)}"
    blob = base64.urlsafe_b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode().rstrip("=")
    return {
        "duration": cfg["popup_seconds"],
        "position": POSITIONS.get(cfg["popup_position"], 0),
        "title": "",
        "message": "",
        "backgroundColor": "#FF0D1320",
        "media": {"web": {"uri": f"{_card_url_base}?d={blob}", "width": int(cfg["card_width"]), "height": int(cfg["card_height"])}},
        "_log": f"[{data.get('v')}] {data.get('name') or data.get('league', '')} | {' · '.join(data.get('ev') or [])}",
    }


# --- Pop-up -------------------------------------------------------------------
def player_image(pid, info):
    if info["pos"] == "DEF":
        return TEAM_LOGO.format(team=(info["team"] or pid).lower())
    return HEADSHOT.format(pid=pid)


def build_popup(cfg, pid, info, variant, texts, delta, total, footer, lg=None, extra=None):
    if cfg["animated_cards"] and _card_url_base:
        data = {"v": variant, "name": info["name"], "pos": info["pos"], "team": info["team"],
                "img": player_image(pid, info), "ev": texts, "delta": delta, "total": total}
        if lg is not None:
            data.update(my=lg.my_pts, opp=lg.opp_pts, oppName=lg.opp_name)
        data.update(extra or {})
        return card_payload(cfg, data)
    color, headline = STYLE[CLASSIC.get(variant, "good")]
    if variant == "fire":
        headline = "🔥 ON FIRE!"
    elif variant == "hattrick":
        headline = "🎩 HAT TRICK!"
    line1 = "  ·  ".join(texts)
    if delta is not None and abs(delta) >= 0.05:
        line1 += f"  ·  {'+' if delta > 0 else ''}{fmt(delta)} Pkt"
    line2 = " · ".join(x for x in (info["pos"], info["team"]) if x)
    if total is not None:
        line2 += f"  ·  heute {fmt(total)} Pkt"
    return {
        "duration": cfg["popup_seconds"],
        "position": POSITIONS.get(cfg["popup_position"], 0),
        "title": f"{headline}  {info['name']}",
        "titleColor": color,
        "titleSize": 22,
        "message": "\n".join([line1, line2] + footer),
        "messageColor": "#FFFFFF",
        "messageSize": 15,
        "backgroundColor": "#E6111827",
        "media": {"image": {"uri": player_image(pid, info), "width": 200}},
    }


def build_lead_popup(cfg, lg, leading, multi):
    if cfg["animated_cards"] and _card_url_base:
        return card_payload(cfg, {"v": "lead" if leading else "lost", "league": lg.name if multi else "Matchup",
                                  "my": lg.my_pts, "opp": lg.opp_pts, "oppName": lg.opp_name})
    color = "#4ADE80" if leading else "#F87171"
    title = "🎉 DU FÜHRST!" if leading else f"😬 {lg.opp_name} zieht vorbei"
    return {"duration": cfg["popup_seconds"], "position": POSITIONS.get(cfg["popup_position"], 0),
            "title": title, "titleColor": color, "titleSize": 22, "message": lg.scoreline(multi),
            "messageColor": "#FFFFFF", "messageSize": 15, "backgroundColor": "#E6111827"}


def send_popup(cfg, payload, scorebug=False):
    if not scorebug:
        # dieses Pop-up verdrängt die Score-Leiste – danach wieder einblenden
        _sb["fantasy_until"] = max(_sb.get("fantasy_until", 0.0), time.time() + int(payload.get("duration") or 9) + 1)
        _sb["next_show"] = _sb["fantasy_until"]
    payload = {k: v for k, v in payload.items() if not k.startswith("_")}
    url = f"http://{cfg['firetv_ip']}:7979/notify"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=6).read()
    except Exception as e:
        log(f"  ! Fire TV nicht erreichbar ({e}). Läuft PiPup? Stimmt die IP?")


def notify(cfg, payload):
    desc = payload.get("_log") or f"{payload['title']} | {payload['message'].splitlines()[0] if payload['message'] else ''}"
    log(f"  -> {desc}")
    if not cfg["firetv_ip"]:
        log("  (keine firetv_ip gesetzt – nur Konsole)")
        return
    if cfg["delay_seconds"] > 0:
        threading.Timer(cfg["delay_seconds"], send_popup, args=(cfg, payload)).start()
    else:
        send_popup(cfg, payload)


# --- Live-Score-Leiste (ESPN) -----------------------------------------------------
ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/football/{league}/scoreboard"
SB_DURATION = 900  # Sekunden pro Einblendung; wird automatisch erneuert
_sb = {"hist": collections.deque(maxlen=60), "next_show": 0.0, "shown": False, "post_since": None, "game": None}


def _num(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return 0


def espn_parse(ev):
    comp = (ev.get("competitions") or [{}])[0]
    st = ev.get("status") or comp.get("status") or {}
    typ = st.get("type") or {}
    state = typ.get("state") or "pre"
    sit = comp.get("situation") or {}
    poss = str(sit.get("possession") or "")
    out = {"state": state, "period": _num(st.get("period")), "clock": st.get("displayClock") or "",
           "short": typ.get("shortDetail") or typ.get("detail") or "", "date": ev.get("date") or comp.get("date") or "",
           "down": (sit.get("downDistanceText") or sit.get("shortDownDistanceText") or "") if state == "in" else "",
           "redZone": bool(sit.get("isRedZone")) if state == "in" else False,
           "lastPlay": ((sit.get("lastPlay") or {}).get("text") or "") if state == "in" else "",
           "name": ev.get("shortName") or ev.get("name") or ""}
    for c in comp.get("competitors") or []:
        side = "home" if c.get("homeAway") == "home" else "away"
        t = c.get("team") or {}
        rank = _num((c.get("curatedRank") or {}).get("current"))
        to = sit.get(f"{side}Timeouts")
        out[side] = {"abbr": t.get("abbreviation") or t.get("shortDisplayName") or "?",
                     "name": t.get("shortDisplayName") or t.get("displayName") or "",
                     "score": _num(c.get("score")), "color": t.get("color") or "", "alt": t.get("alternateColor") or "",
                     "logo": t.get("logo") or ((t.get("logos") or [{}])[0].get("href") or ""),
                     "rank": rank if 0 < rank <= 25 else None,
                     "timeouts": _num(to) if (to is not None and state == "in") else None,
                     "pos": state == "in" and poss != "" and poss == str(t.get("id") or "")}
    return out if "home" in out and "away" in out else None


def _team_names(t):
    return [str(t.get(k) or "").lower() for k in ("abbreviation", "shortDisplayName", "location", "displayName", "name")]


def favorite_side(ev, cfg):
    tokens = [t.strip().lower() for t in re.split(r",|/|\bvs\.?\b|\bgegen\b", cfg["scorebug_team"], flags=re.I) if t.strip()]
    best, side = 0, None
    for c in ((ev.get("competitions") or [{}])[0].get("competitors") or []):
        names = _team_names(c.get("team") or {})
        sc = sum(3 if tok in names else (1 if any(tok in n for n in names if n) else 0) for tok in tokens[:1])
        if sc > best:
            best, side = sc, ("home" if c.get("homeAway") == "home" else "away")
    return side


def find_game(cfg):
    league = cfg["scorebug_league"]
    url = ESPN_SCOREBOARD.format(league=league) + ("?groups=80&limit=300" if league == "college-football" else "")
    events = (http_json(url, timeout=15) or {}).get("events") or []
    tokens = [t.strip().lower() for t in re.split(r",|/|\bvs\.?\b|\bgegen\b", cfg["scorebug_team"], flags=re.I) if t.strip()]
    best, best_score = None, 0
    for ev in events:
        comp = (ev.get("competitions") or [{}])[0]
        score = 0
        for tok in tokens:
            hit = 0
            for c in comp.get("competitors") or []:
                t = c.get("team") or {}
                names = [str(t.get(k) or "").lower() for k in ("abbreviation", "shortDisplayName", "location", "displayName", "name")]
                if tok in names:
                    hit = max(hit, 3)
                elif any(tok in n for n in names if n):
                    hit = max(hit, 1)
            score += hit
        state = ((ev.get("status") or {}).get("type") or {}).get("state")
        if score and state == "in":
            score += 1
        if score > best_score:
            best, best_score = ev, score
    return best


# Demo-Spiel zum Testen: scorebug_team = "demo DET" -> alle 25 s wird gepunktet
NFL_COLORS = {"ARI": "97233F", "ATL": "A71930", "BAL": "241773", "BUF": "00338D", "CAR": "0085CA", "CHI": "0B162A", "CIN": "FB4F14",
              "CLE": "311D00", "DAL": "003594", "DEN": "FB4F14", "DET": "0076B6", "GB": "203731", "HOU": "03202F", "IND": "002C5F",
              "JAX": "006778", "KC": "E31837", "LV": "000000", "LAC": "0080C6", "LAR": "003594", "MIA": "008E97", "MIN": "4F2683",
              "NE": "002244", "NO": "D3BC8D", "NYG": "0B2265", "NYJ": "125740", "PHI": "004C54", "PIT": "FFB612", "SF": "AA0000",
              "SEA": "002244", "TB": "D50A0A", "TEN": "0C2340", "WAS": "5A1414", "WSH": "5A1414"}
DEMO_EVENTS = [("home", 7, "Touchdown"), ("away", 3, "Field Goal"), ("home", 7, "Touchdown"), ("away", 7, "Touchdown")]
DEMO_DOWNS = ["1st & 10 at {a} 35", "2nd & 6 at {h} 42", "3rd & 2 at {a} 18", "1st & Goal at {a} 4"]


def demo_game(cfg, started):
    parts = cfg["scorebug_team"].split()
    fav = (parts[1] if len(parts) > 1 else "DET").upper()
    opp = "CHI" if fav == "GB" else "GB"
    step = int((time.time() - started) // 25)
    score = {"home": 0, "away": 0}
    last = ""
    for i in range(step):
        side, pts, what = DEMO_EVENTS[i % len(DEMO_EVENTS)]
        score[side] += pts
        last = f"Demo: {(fav if side == 'home' else opp)} {what}"
    period = min(4, 1 + step // 2)
    secs = max(0, 900 - int((time.time() - started) % 50) * 18)
    down = DEMO_DOWNS[step % len(DEMO_DOWNS)].format(a=opp, h=fav)
    song = media_file(SONG_DIR, [fav])

    def team(ab, side):
        return {"abbr": ab, "name": ab, "score": score[side], "color": NFL_COLORS.get(ab, "334155"), "alt": "ffffff",
                "logo": f"https://a.espncdn.com/i/teamlogos/nfl/500/{ab.lower()}.png", "rank": None, "timeouts": 3,
                "pos": side == "home" and step % 2 == 0}
    return {"state": "in", "period": period, "clock": f"{secs // 60}:{secs % 60:02d}", "short": f"{secs // 60}:{secs % 60:02d} - {period}",
            "date": "", "down": down, "redZone": "18" in down or "Goal" in down, "lastPlay": last or "Demo-Spiel gestartet",
            "name": f"{opp} @ {fav} (Demo)", "home": team(fav, "home"), "away": team(opp, "away"), "fav": "home",
            "song": f"/songs/{urllib.parse.quote(song)}" if song else ""}


def scorebug_current():
    """Neuester Stand – bzw. der Stand von vor scorebug_delay_seconds, passend zum Stream."""
    if not _sb["hist"]:
        return None
    cutoff = time.time() - _sb.get("delay", 0)
    cur = None
    for ts, d in _sb["hist"]:
        if ts <= cutoff:
            cur = d
    return cur or _sb["hist"][0][1]


def scorebug_payload(cfg):
    return {"duration": SB_DURATION, "position": POSITIONS.get(cfg["scorebug_position"], 3), "title": "", "message": "",
            "backgroundColor": "#00000000",
            "media": {"web": {"uri": f"{_base_url}/scorebug", "width": int(cfg["scorebug_width"]), "height": int(cfg["scorebug_height"])}}}


def scorebug_loop(cfg):
    _sb["delay"] = int(cfg["scorebug_delay_seconds"])
    last_fetch = 0.0
    log(f"Score-Leiste: suche Spiel '{cfg['scorebug_team']}' ({cfg['scorebug_league']}) …")
    while True:
        try:
            now = time.time()
            if cfg["scorebug_team"].strip().lower().startswith("demo"):
                if not _sb.get("demo_start"):
                    _sb["demo_start"] = now
                    log("Score-Leiste: DEMO-Modus – alle 25 s wird gepunktet.")
                _sb["hist"].append((now, demo_game(cfg, _sb["demo_start"])))
                _sb["game"] = "demo"
            elif now - last_fetch >= 10:
                last_fetch = now
                ev = find_game(cfg)
                d = espn_parse(ev) if ev else None
                if d:
                    fav = favorite_side(ev, cfg)
                    d["fav"] = fav
                    if fav:
                        t = d[fav]
                        song = media_file(SONG_DIR, [t.get("abbr"), t.get("name"), cfg["scorebug_team"].split(",")[0].strip()])
                        d["song"] = f"/songs/{urllib.parse.quote(song)}" if song else ""
                    if _sb["game"] != d["name"]:
                        _sb["game"] = d["name"]
                        log(f"Score-Leiste: {d['name']} – {d['short']}")
                    _sb["hist"].append((now, d))
                    if d["state"] == "post":
                        _sb["post_since"] = _sb["post_since"] or now
                    else:
                        _sb["post_since"] = None
                elif _sb["game"] is not None:
                    log("Score-Leiste: Spiel nicht mehr im Scoreboard.")
                    _sb["game"] = None
            d = scorebug_current()
            active = False
            if d:
                if d["state"] == "in":
                    active = True
                elif d["state"] == "post":
                    active = (_sb["post_since"] or now) > now - 600   # Endstand noch 10 Min. zeigen
                elif d["state"] == "pre":
                    try:
                        ko = datetime.fromisoformat(d["date"].replace("Z", "+00:00")).timestamp()
                        active = ko - now < 1800                          # ab 30 Min. vor Kickoff
                    except Exception:
                        active = False
            if active and cfg["firetv_ip"] and now >= _sb["next_show"]:
                _sb["shown"] = True
                _sb["next_show"] = now + SB_DURATION - 5
                send_popup(cfg, scorebug_payload(cfg), scorebug=True)
                log("Score-Leiste eingeblendet.")
            if not active:
                _sb["shown"] = False
                _sb["next_show"] = 0.0
        except Exception as e:
            log(f"Score-Leiste: Fehler {e}")
        time.sleep(2)


def start_scorebug(cfg):
    if not cfg["scorebug_team"].strip():
        return
    start_card_server(cfg)
    if not _base_url:
        log("Score-Leiste: Server läuft nicht – Score-Leiste aus.")
        return
    threading.Thread(target=scorebug_loop, args=(cfg,), daemon=True).start()


# --- Feldposition eines Big Plays (ESPN Play-by-Play) -------------------------------
ESPN_NFL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/{what}"
ESPN_TEAM = {"WAS": "WSH"}           # Sleeper -> ESPN, wo die Kürzel abweichen
_espn_events = {"ts": 0.0, "by_team": {}}
NAME_SUFFIX = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}


def espn_event_for_team(team):
    if time.time() - _espn_events["ts"] > 600 or team not in _espn_events["by_team"]:
        by_team = {}
        for ev in (http_json(ESPN_NFL.format(what="scoreboard"), timeout=10) or {}).get("events") or []:
            for c in ((ev.get("competitions") or [{}])[0].get("competitors") or []):
                ab = ((c.get("team") or {}).get("abbreviation") or "").upper()
                if ab:
                    by_team[ab] = ev.get("id")
        _espn_events.update(ts=time.time(), by_team=by_team)
    return _espn_events["by_team"].get(ESPN_TEAM.get(team, team))


def espn_recent_plays(event_id):
    summ = http_json(ESPN_NFL.format(what=f"summary?event={event_id}"), timeout=10) or {}
    drives = summ.get("drives") or {}
    plays, seen = [], set()
    for dr in (drives.get("previous") or []) + ([drives["current"]] if drives.get("current") else []):
        for pl in dr.get("plays") or []:
            key = pl.get("id") or pl.get("sequenceNumber") or id(pl)
            if key not in seen:
                seen.add(key)
                plays.append(pl)
    return plays[-30:]


def _last_name(name):
    toks = [t for t in re.split(r"\s+", (name or "").lower()) if t and t not in NAME_SUFFIX]
    return toks[-1] if toks else ""


def match_play(plays, info, yards):
    """Neuester Spielzug des Spielers mit passendem Raumgewinn -> (start, ende, start_txt, ende_txt)."""
    last, espn_id = _last_name(info.get("name")), info.get("espn") or ""
    for pl in reversed(plays):
        ids = {str((x.get("athlete") or {}).get("id") or "") for x in pl.get("participants") or []}
        text = (pl.get("text") or "").lower()
        if not ((espn_id and espn_id in ids) or (last and re.search(r"\b" + re.escape(last) + r"\b", text))):
            continue
        sy = pl.get("statYardage")
        if yards and sy is not None and abs(_num(sy) - yards) > 5:
            continue
        st, en = pl.get("start") or {}, pl.get("end") or {}
        if st.get("yardsToEndzone") is None:
            continue
        fs = 100 - _num(st.get("yardsToEndzone"))
        gain = _num(sy) if sy is not None else yards
        same_team = str((st.get("team") or {}).get("id") or "") == str((en.get("team") or {}).get("id") or "")
        if en.get("yardsToEndzone") is not None and same_team:
            fe = 100 - _num(en.get("yardsToEndzone"))
        else:
            fe = fs + gain
        if pl.get("scoringPlay") and gain > 0:
            fe = 100
        fe = max(0, min(100, fe))
        st_txt = st.get("possessionText") or ""
        en_txt = "Endzone" if fe >= 100 else (en.get("possessionText") or "")
        return fs, fe, st_txt, en_txt
    return None


def field_position(info, yards):
    """Sucht den Spielzug bei ESPN; ein zweiter Versuch nach 4 s, falls ESPN noch hinterherhängt."""
    team = (info.get("team") or "").upper()
    if not team or info.get("pos") == "DEF":
        return None
    for attempt in range(2):
        try:
            ev_id = espn_event_for_team(team)
            if not ev_id:
                return None
            hit = match_play(espn_recent_plays(ev_id), info, yards)
            if hit:
                return hit
        except Exception as e:
            log(f"  (Feldposition nicht abrufbar: {e})")
            return None
        if attempt == 0:
            time.sleep(4)
    return None


# --- Hauptschleife --------------------------------------------------------------
def tracked_roles(leagues, cfg):
    """{pid: [(league, 'mine'|'opp')]} – welche Spieler überwacht werden."""
    roles = {}
    for lg in leagues:
        mine = lg.my_starters if cfg["only_starters"] else lg.mine
        for p in mine:
            roles.setdefault(p, []).append((lg, "mine"))
        if cfg["notify_opponent_tds"]:
            for p in lg.opp:
                roles.setdefault(p, []).append((lg, "opp"))
    return roles


def process(cfg, players, leagues, prev_stats, cur_stats, prev_pp):
    multi = len(leagues) > 1
    for pid, roles in tracked_roles(leagues, cfg).items():
        info = player_info(players, pid)
        is_mine = any(r == "mine" for _, r in roles)
        rel = [lg for lg, r in roles if r == ("mine" if is_mine else "opp")]
        lg0 = rel[0]
        delta = total = None
        td_total = 0
        if cur_stats is not None and prev_stats is not None:
            p, c = stats_for(prev_stats, pid), stats_for(cur_stats, pid)
            if p == c:
                continue
            ev = detect_events(p, c, info["pos"], cfg)
            td_total = sum(int(c.get(k) or 0) for k in TD_KEYS)
            if lg0.scoring:
                delta = fantasy_points(c, lg0.scoring) - fantasy_points(p, lg0.scoring)
                total = fantasy_points(c, lg0.scoring)
        else:
            # Fallback ohne Live-Stats: Punktesprung aus dem Matchup
            before = prev_pp.get((lg0.id, pid))
            now = lg0.players_points.get(pid)
            if before is None or now is None:
                continue
            delta, total = now - before, now
            if delta < cfg["fallback_min_points_jump"]:
                continue
            ev = [("td", "Touchdown (vermutlich)", {})] if delta >= 5.5 else [("big", "Punkte-Sprung", {})]
        if not ev:
            continue
        extra = {}
        for e in ev:
            extra.update(e[2])
        if not is_mine:
            ev = [e for e in ev if e[0] == "td"]
            if not ev:
                continue
            variant = "opp"
        else:
            variant = next(k for k in VARIANT_PRIORITY if any(e[0] == k for e in ev))
            if variant == "td" and td_total >= 3:
                variant = "hattrick"
            elif variant == "td" and td_total == 2:
                variant = "fire"
        texts = [e[1] for e in ev]
        if is_mine and variant in ("big", "bigxl") and cfg["field_position"]:
            loc = field_position(info, extra.get("yards"))
            if loc:
                fs, fe, st_txt, en_txt = loc
                extra.update(fs=fs, fe=fe)
                route = f"{st_txt} → {en_txt}" if st_txt and en_txt else ""
                if route:
                    texts = [t.replace(" in einem Play", "") for t in texts] + [route]
                log(f"  Feldposition: {st_txt or fs} → {en_txt or fe}")
        footer = [lg.scoreline(multi) for lg in rel]
        notify(cfg, build_popup(cfg, pid, info, variant, texts, delta, total, footer, lg0, extra))


def check_lead_changes(cfg, leagues):
    if not cfg["notify_lead_changes"]:
        return
    multi = len(leagues) > 1
    for lg in leagues:
        if lg.opp_name in ("–", "?") or (lg.my_pts == 0 and lg.opp_pts == 0):
            continue
        diff = lg.my_pts - lg.opp_pts
        sign = (diff > 0) - (diff < 0)
        prev = getattr(lg, "lead_sign", None)
        if sign != 0:
            if prev is not None and prev != 0 and sign != prev:
                notify(cfg, build_lead_popup(cfg, lg, sign > 0, multi))
            lg.lead_sign = sign
        elif prev is None:
            lg.lead_sign = 0


def run(cfg):
    ensure_media_dirs()
    start_card_server(cfg)
    if cfg["test_popup_on_start"]:
        cmd_test(cfg)
    start_scorebug(cfg)
    players = load_players()
    uid = get_user_id(cfg["sleeper_username"])
    season, week, stype = nfl_state()
    leagues = load_leagues(cfg, uid, season)
    for lg in leagues:
        lg.refresh_rosters()
    log(f"Überwache {len(leagues)} Liga(en), Saison {season}, Woche {week} – alle {cfg['poll_seconds']} s. Strg+C beendet.")
    prev_stats, last_slow = None, 0.0
    prev_pp = {}
    while True:
        try:
            if time.time() - last_slow > 600:  # alle 10 Min.: Woche & Roster aktualisieren
                s, w, t = nfl_state()
                if (s, w) != (season, week):
                    log(f"Neue Woche: {w}")
                    if s != season:
                        leagues = load_leagues(cfg, uid, s)
                    season, week, stype, prev_stats = s, w, t, None
                    for lg in leagues:
                        lg.lead_sign = None
                for lg in leagues:
                    lg.refresh_rosters()
                last_slow = time.time()
            for lg in leagues:
                prev_pp.update({(lg.id, p): v for p, v in lg.players_points.items()})
                lg.refresh_matchup(week)
            cur_stats = fetch_stats(season, week, stype)
            if cur_stats is None:
                log("Live-Stats nicht verfügbar – nutze Punkte-Fallback.")
            if prev_stats is not None or cur_stats is None:
                process(cfg, players, leagues, prev_stats, cur_stats, prev_pp)
            check_lead_changes(cfg, leagues)
            if cur_stats is not None:
                prev_stats = cur_stats
        except KeyboardInterrupt:
            raise
        except Exception as e:
            log(f"Fehler: {e} – neuer Versuch gleich.")
        time.sleep(cfg["poll_seconds"])


def cmd_leagues(cfg):
    uid = get_user_id(cfg["sleeper_username"])
    season, week, _ = nfl_state()
    print(f"Ligen von {cfg['sleeper_username']} (Saison {season}, Woche {week}):")
    for l in http_json(f"{API}/user/{uid}/leagues/nfl/{season}") or []:
        print(f"  {l['league_id']}  {l.get('name')}")
    print("\nLeer lassen ('league_ids': []) = alle Ligen überwachen.")


def cmd_check(cfg):
    players = load_players()
    uid = get_user_id(cfg["sleeper_username"])
    season, week, _ = nfl_state()
    for lg in load_leagues(cfg, uid, season):
        lg.refresh_rosters()
        lg.refresh_matchup(week)
        print(f"\n{lg.name} – Woche {week} – {lg.scoreline(False)}")
        print("  Deine Starter: " + ", ".join(player_info(players, p)["name"] for p in sorted(lg.my_starters)))
        if cfg["notify_opponent_tds"]:
            print("  Gegner-Starter: " + ", ".join(player_info(players, p)["name"] for p in sorted(lg.opp)))
    ok = fetch_stats(season, week, nfl_state()[2]) is not None
    print(f"\nLive-Stats-Endpunkt: {'OK' if ok else 'nicht erreichbar (Fallback auf Punkte-Sprünge)'}")


def cmd_test(cfg):
    if not cfg["firetv_ip"]:
        log("Test-Pop-up übersprungen: keine firetv_ip eingetragen.")
        return
    if cfg["animated_cards"] and _card_url_base is None:
        start_card_server(cfg)
    demo = {"name": "Testspieler", "pos": "WR", "team": "KC"}
    payload = build_popup(cfg, "0", demo, "td", ["Receiving-Touchdown"], 8.7, 24.3,
                          ["Matchup: 98,4 : 87,1 vs. Testgegner"])
    if "media" in payload and "web" in payload["media"]:
        payload["media"]["web"]["uri"] = payload["media"]["web"]["uri"].replace("?d=", "?test=1&d=")
    else:
        payload["media"] = {"image": {"uri": TEAM_LOGO.format(team="kc"), "width": 200}}
    log(f"Sende Test-Pop-up an {cfg['firetv_ip']} …")
    send_popup(cfg, payload)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sleeper-Fantasy-Pop-ups auf dem Fire TV")
    ap.add_argument("--leagues", action="store_true", help="Ligen und IDs anzeigen")
    ap.add_argument("--check", action="store_true", help="Überwachte Spieler anzeigen")
    ap.add_argument("--test", action="store_true", help="Test-Pop-up senden")
    a = ap.parse_args()
    conf = load_config()
    try:
        if a.leagues:
            cmd_leagues(conf)
        elif a.check:
            cmd_check(conf)
        elif a.test:
            cmd_test(conf)
            if conf["animated_cards"]:
                log("Warte 15 s, damit der Fire TV die Karte laden kann …")
                time.sleep(15)
        else:
            run(conf)
    except KeyboardInterrupt:
        print("\nBeendet.")
