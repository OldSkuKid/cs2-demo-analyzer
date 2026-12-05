"""Local web app: FastAPI JSON API + the prebuilt React front end (cs2analyzer/web)."""
from __future__ import annotations

import json
import math
import threading
import webbrowser
from collections import OrderedDict
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, history, maps
from .analysis import prepare
from .importer import Importer
from .library import default_demo_dir, list_demos, load_cached, load_settings, save_settings
from .loader import load_demo
from .overview import player_overview
from .report import analyze

WEB_DIR = Path(__file__).with_name("web")
ICONS = json.loads((Path(__file__).with_name("assets") / "game_icons.json").read_text(encoding="utf-8"))

app = FastAPI(title="CS2 Demo Analyzer", version=__version__)
db = history.connect()
importer = Importer(db)
_cache: OrderedDict = OrderedDict()
_cache_lock = threading.Lock()


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if math.isnan(o) or math.isinf(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (pd.Timestamp,)):
        return o.isoformat()
    if o is pd.NA or o is pd.NaT:
        return None
    return o


def J(o):
    return JSONResponse(_clean(o))


def settings():
    s = load_settings()
    s.setdefault("demo_dir", default_demo_dir())
    s.setdefault("my_name", "")
    s.setdefault("lang", "zh")
    return s


def _match_row(match_id: str):
    r = db.q("SELECT * FROM matches WHERE match_id = ?", [match_id])
    if r.empty:
        raise HTTPException(404, "match not found")
    return r.iloc[0]


def _prepared(path: str):
    with _cache_lock:
        if path in _cache:
            _cache.move_to_end(path)
            return _cache[path]
    data = load_cached(path, load_demo)
    p = prepare(data)
    with _cache_lock:
        _cache[path] = (data, p)
        while len(_cache) > 4:
            _cache.popitem(last=False)
    return data, p


# ------------------------------------------------------------------ settings / status
class SettingsIn(BaseModel):
    demo_dir: str | None = None
    my_name: str | None = None
    lang: str | None = None


@app.get("/api/state")
def state():
    s = settings()
    me = history.find_steamid(db, s["my_name"])
    n = int(db.q("SELECT COUNT(*) n FROM matches")["n"][0])
    return J({"version": __version__, "settings": s, "me": me, "matches": n, "import": importer.status(),
              "assets": maps.asset_status()})


@app.post("/api/settings")
def set_settings(body: SettingsIn):
    save_settings(**{k: v for k, v in body.model_dump().items() if v is not None})
    if body.demo_dir:
        importer.start(body.demo_dir)
    return state()


@app.post("/api/import")
def start_import():
    started = importer.start(settings()["demo_dir"])
    return J({"started": started, **importer.status()})


@app.get("/api/import")
def import_status():
    return J(importer.status())


# ------------------------------------------------------------------ players / overview
@app.get("/api/players")
def players():
    return J(history.players(db).to_dict("records"))


class TrackIn(BaseModel):
    tracked: bool
    note: str | None = None


@app.post("/api/players/{steamid}/track")
def track(steamid: str, body: TrackIn):
    history.set_tracked(db, steamid, body.tracked, note=body.note)
    return J({"ok": True})


@app.get("/api/overview/{steamid}")
def overview(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    ms = [m for m in (maps_ or "").split(",") if m] or None
    return J(player_overview(db, steamid, ms, last))


def _ms(maps_):
    return [m for m in (maps_ or "").split(",") if m] or None


@app.get("/api/habits/{steamid}")
def habits_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    from . import habits
    return J({"maps": habits.map_report(db, steamid, _ms(maps_), last)["maps"],
              "engagements": habits.engagements(db, steamid, _ms(maps_), last),
              "progress": habits.progress(db, steamid, _ms(maps_))})


@app.get("/api/playbook/{steamid}")
def playbook_ep(steamid: str, map: str, side: str = "T", last: int | None = None):
    from . import habits
    return J(habits.playbook(db, steamid, map, side, last))


@app.get("/api/history/{steamid}")
def player_hist(steamid: str):
    h = history.player_history(db, steamid)
    h["played_at"] = h["played_at"].astype(str)
    return J(h.to_dict("records"))


# ------------------------------------------------------------------ matches
@app.get("/api/matches")
def matches(steamid: str | None = None):
    if steamid:
        df = db.q("""SELECT m.*, pm.rating, pm.kills, pm.deaths, pm.assists, pm.adr, pm.match_result, pm.rounds_won
                     FROM matches m JOIN player_matches pm USING (match_id) WHERE pm.steamid = ?
                     ORDER BY m.played_at DESC""", [steamid])
    else:
        df = db.q("SELECT * FROM matches ORDER BY played_at DESC")
    df["played_at"] = df["played_at"].astype(str)
    df["added_at"] = df["added_at"].astype(str)
    return J(df.to_dict("records"))


@app.get("/api/demos")
def demos():
    known = history.known_match_ids(db)
    out = []
    for d in list_demos(settings()["demo_dir"]):
        mid = history.match_id_for(d["path"])
        out.append({**d, "modified": d["modified"].isoformat(), "match_id": mid, "imported": mid in known})
    return J(out)


_reports: OrderedDict = OrderedDict()


@app.get("/api/match/{match_id}")
def match(match_id: str, player: str | None = None):
    # a match report only changes when the history does (its baseline compares with your other matches)
    key = (match_id, player, int(db.q("SELECT count(*) AS n FROM matches")["n"].iloc[0]))
    with _cache_lock:
        body = _reports.get(key)
        if body is not None:
            _reports.move_to_end(key)
    if body is None:
        body = _match_report(match_id, player).body
        with _cache_lock:
            _reports[key] = body
            while len(_reports) > 8:
                _reports.popitem(last=False)
    return Response(body, media_type="application/json")


def _match_report(match_id: str, player: str | None):
    row = _match_row(match_id)
    data, p = _prepared(row["path"])
    rep = analyze(data, player=player, prepared=p) if player else analyze(data, prepared=p)
    if player and rep.get("player_focus_steamid"):
        rep["baseline"] = history.baseline(db, rep["player_focus_steamid"], exclude_match=match_id)
    rep["match_id"] = match_id
    rep["played_at"] = str(row["played_at"])
    if rep.get("player_focus_steamid"):
        from .aim import player_summary
        try:
            rep["aim"] = player_summary(p, rep["player_focus_steamid"])
        except Exception as e:
            rep["aim"] = {"error": str(e)}
    if rep.get("player_focus_steamid"):
        from .habits import coach
        rep["coach"] = coach(rep)
    first = p.teams[p.teams["round"] == p.teams["round"].min()]
    rep["start_side"] = dict(zip(first["steamid"], first["side"]))
    return J(rep)


@app.get("/api/match/{match_id}/replay/{rnd}")
def replay(match_id: str, rnd: int):
    row = _match_row(match_id)
    data, p = _prepared(row["path"])
    fr = data.get_frames()
    r = p.rounds[p.rounds["round"] == rnd]
    if fr is None or r.empty:
        raise HTTPException(404, "no replay data for this round")
    r = r.iloc[0]
    tr = data.tickrate
    t0 = int(r["freeze_end_tick"] - 3 * tr)
    t1 = int(min(r["window_end_tick"], r["end_tick"] + 4 * tr))
    sub = fr[(fr["tick"] >= t0) & (fr["tick"] <= t1)]
    ticks = sorted(sub["tick"].unique())
    team = p.teams[p.teams["round"] == rnd]
    plist = [{"steamid": s, "name": n, "side": sd} for s, n, sd in zip(team["steamid"], team["name"], team["side"])]
    idx = {t: i for i, t in enumerate(ticks)}
    tracks = {}
    for sid, g in sub.groupby("steamid"):
        arr = [[None] * 6 for _ in ticks]
        for t, x, y, yaw, hp, alive, w in zip(g["tick"], g["X"], g["Y"], g["yaw"], g["health"], g["is_alive"], g["weapon"]):
            arr[idx[t]] = [round(float(x), 1), round(float(y), 1), round(float(yaw)), int(hp), bool(alive), str(w)]
        tracks[sid] = arr
    fe = int(r["freeze_end_tick"])

    def tsec(t):
        return round((t - fe) / tr, 2)
    dd = p.deaths[p.deaths["round"] == rnd]
    kills = [{"t": tsec(k["tick"]), "tick": int(k["tick"]), "killer": k["attacker_name"], "killer_steamid": k["attacker_steamid"],
              "victim": k["user_name"], "victim_steamid": k["user_steamid"], "weapon": k["weapon"],
              "headshot": bool(k["headshot"]) if pd.notna(k["headshot"]) else False,
              "x": k.get("user_X"), "y": k.get("user_Y"), "kx": k.get("attacker_X"), "ky": k.get("attacker_Y"),
              "killer_side": k["attacker_side"], "victim_side": k["user_side"]} for _, k in dd.iterrows()]
    nades = []
    dur = {"smoke": 18, "molotov": 7, "flash": 0.6, "he": 0.6, "decoy": 3}
    from .rounds import assign_rounds
    for ev, typ in (("smokegrenade_detonate", "smoke"), ("inferno_startburn", "molotov"), ("flashbang_detonate", "flash"),
                    ("hegrenade_detonate", "he")):
        e = data.event(ev)
        if e is None or e.empty or "x" not in e.columns:
            continue
        e = e[(e["tick"] >= t0) & (e["tick"] <= t1)]
        for _, g in e.iterrows():
            nades.append({"type": typ, "t": tsec(g["tick"]), "tick": int(g["tick"]), "x": float(g["x"]), "y": float(g["y"]),
                          "until": tsec(g["tick"] + dur[typ] * tr), "thrower": g.get("user_name")})
    pl = p.plants[p.plants["round"] == rnd]
    bomb = None
    if len(pl):
        b = pl.iloc[0]
        bomb = {"t": round(float(b["t"]), 2), "x": b.get("user_X"), "y": b.get("user_Y"), "site": b.get("user_last_place_name")}
    return J({"round": rnd, "map": data.map_name, "meta": maps.meta(data.map_name), "tickrate": tr, "frame_ticks": [int(t) for t in ticks],
              "t": [tsec(t) for t in ticks], "players": plist, "tracks": tracks, "kills": kills, "nades": nades, "bomb": bomb,
              "winner": r["winner"], "reason": r["reason"]})


@app.get("/api/match/{match_id}/footprint")
def footprint(match_id: str):
    row = _match_row(match_id)
    data, _ = _prepared(row["path"])
    fr = data.get_frames()
    if fr is None:
        raise HTTPException(404)
    return J(maps.footprint(fr[fr["is_alive"].astype(bool)], maps.meta(data.map_name)))


@app.get("/api/maps/{map_name}")
def map_meta(map_name: str):
    return J(maps.meta(map_name))


@app.get("/api/maps/{map_name}/places")
def map_places(map_name: str):
    """Readable callouts for the map's place names, plus sample positions of each place for a mini-map."""
    from .callouts import table
    pts = db.q("""SELECT place, x, y FROM (
                    SELECT place, CAST(x / 96 AS INT) gx, CAST(y / 96 AS INT) gy, any_value(x) x, any_value(y) y
                    FROM positions WHERE map = ? AND place IS NOT NULL GROUP BY ALL)""", [map_name])
    by = {pl: [[float(a), float(b)] for a, b in zip(g["x"], g["y"])] for pl, g in pts.groupby("place")} if len(pts) else {}
    return J({"map": map_name, "callouts": table(map_name), "points": by})


@app.get("/api/callouts")
def callout_maps():
    """Maps that have callouts or were played, for the callout editor."""
    from .callouts import CALLOUTS
    played = set(db.q("SELECT DISTINCT map FROM matches")["map"].dropna())
    return J({"maps": sorted(played | set(CALLOUTS)), "played": sorted(played)})


class PlaceName(BaseModel):
    zh: str | None = None


@app.post("/api/maps/{map_name}/places/{place}")
def rename_place(map_name: str, place: str, body: PlaceName):
    from .callouts import set_name
    set_name(map_name, place, body.zh)
    with _cache_lock:
        _reports.clear()
    return map_places(map_name)


@app.get("/api/maps/{map_name}/radar.png")
def radar(map_name: str, lower: bool = False):
    f = maps.radar_file(map_name, lower)
    if not f:
        raise HTTPException(404, "radar not downloaded")
    return FileResponse(f, media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/maps/{map_name}/footprint")
def map_footprint(map_name: str):
    """Silhouette from the newest imported demo on this map (fallback when no radar image)."""
    r = db.q("SELECT match_id FROM matches WHERE map = ? ORDER BY played_at DESC LIMIT 1", [map_name])
    if r.empty:
        raise HTTPException(404)
    return footprint(r["match_id"][0])


@app.get("/api/icons")
def icons():
    return Response(json.dumps(ICONS["icons"]), media_type="application/json",
                    headers={"Cache-Control": "max-age=86400"})


# ------------------------------------------------------------------ front end
if WEB_DIR.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = WEB_DIR / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(WEB_DIR / "index.html")


@app.on_event("startup")
def _startup():
    maps.ensure_assets_async()
    importer.start(settings()["demo_dir"])


def main(host="127.0.0.1", port=8765, open_browser=True):
    import uvicorn
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    print(f"CS2 Demo Analyzer v{__version__}  http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
