"""Local web app: FastAPI JSON API + the prebuilt React front end (cs2analyzer/web)."""
from __future__ import annotations

import json
import math
import os
import threading
import webbrowser
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.gzip import GZipMiddleware

from . import __version__, history, maps
from .analysis import prepare
from .importer import Importer
from .library import (default_demo_dir, list_demos, load_cached, load_report_cache, load_settings,
                      prune_old_cache, save_report_cache, save_settings)
from .loader import load_demo
from .overview import player_overview
from .report import analyze, build_base_report, materialize_report

WEB_DIR = Path(__file__).with_name("web")
ICONS = json.loads((Path(__file__).with_name("assets") / "game_icons.json").read_text(encoding="utf-8"))

db = history.connect()
importer = Importer(db)
_cache: OrderedDict = OrderedDict()
_cache_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    prune_old_cache()
    maps.ensure_assets_async()
    importer.on_finish.append(_warm_async)
    if not importer.start(settings()["demo_dir"]):
        _warm_async()
    yield


app = FastAPI(title="CS2 Demo Analyzer", version=__version__, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)

_api_cache: OrderedDict = OrderedDict()
_api_cache_lock = threading.Lock()
_inflight_locks: dict[tuple, threading.Lock] = {}


def _cached(key: tuple, fn):
    full = (id(db), getattr(db, "version", 0), *key)
    with _api_cache_lock:
        if full in _api_cache:
            _api_cache.move_to_end(full)
            return _api_cache[full]
        lock = _inflight_locks.get(full)
        if lock is None:
            lock = threading.Lock()
            _inflight_locks[full] = lock
    with lock:
        with _api_cache_lock:
            if full in _api_cache:
                _api_cache.move_to_end(full)
                return _api_cache[full]
        try:
            val = fn()
        except Exception:
            with _api_cache_lock:
                _inflight_locks.pop(full, None)
            raise
        with _api_cache_lock:
            _api_cache[full] = val
            _api_cache.move_to_end(full)
            while len(_api_cache) > 128:
                _api_cache.popitem(last=False)
            _inflight_locks.pop(full, None)
        return val


def _me():
    s = settings()
    return (s.get("my_steamid") or "").strip() or history.find_steamid(db, s["my_name"])


def _warm():
    """Work out your own overview, ratings and coach page in the background, so the first page opens at once."""
    try:
        me = _me()
        if not me:
            return
        _cached(("overview", me, (), None), lambda: player_overview(db, me, None, None))
        _get_coach(me, None, None)
    except Exception:
        pass


def _warm_async():
    threading.Thread(target=_warm, daemon=True).start()


def _get_ratings(steamid: str, ms, last: int | None):
    from . import ratings
    return _cached(("ratings", steamid, tuple(ms or ()), last), lambda: ratings.player_ratings(db, steamid, ms, last))


def _get_coach(steamid: str, ms, last: int | None):
    from . import coach
    rat = _get_ratings(steamid, ms, last)
    return _cached(("coach", steamid, tuple(ms or ()), last),
                   lambda: coach.coach_hub(db, steamid, ms, last, precomputed_ratings=rat))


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
    s.setdefault("my_steamid", "")
    s.setdefault("lang", "zh")
    s.setdefault("ai_provider", "off")
    s.setdefault("ai_base_url", "http://127.0.0.1:11434")
    s.setdefault("ai_model", "qwen2.5:7b")
    s.setdefault("ai_api_key", "")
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
    my_steamid: str | None = None
    lang: str | None = None
    ai_provider: str | None = None
    ai_base_url: str | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None
    clear_ai_key: bool = False


@app.get("/api/state")
def state():
    s = settings()
    pub = dict(s)
    has_key = bool((pub.pop("ai_api_key", "") or "").strip())
    pub["ai_has_key"] = has_key
    me = _me()
    me_name = None
    if me:
        r = db.q("""SELECT arg_max(pm.name, m.played_at) AS name FROM player_matches pm
                    JOIN matches m USING (match_id) WHERE pm.steamid = ?""", [me])
        if len(r) and pd.notna(r["name"][0]):
            me_name = str(r["name"][0])
    n = int(db.q("SELECT COUNT(*) n FROM matches")["n"][0])
    # Perfect World deletes old demos; their analysis stays in the history, so the history can hold
    # more matches than the folder has demos. Say how many, so the two counts don't look inconsistent.
    paths = db.q("SELECT path FROM matches")["path"]
    gone = int(sum(1 for x in paths if not x or not os.path.exists(str(x))))
    return J({"version": __version__, "settings": pub, "me": me, "me_name": me_name, "matches": n, "matches_without_file": gone,
              "import": importer.status(), "assets": maps.asset_status()})


@app.post("/api/settings")
def set_settings(body: SettingsIn):
    upd = {k: v for k, v in body.model_dump(exclude={"clear_ai_key"}).items() if v is not None}
    if "ai_api_key" in upd and upd["ai_api_key"] == "" and not body.clear_ai_key:
        upd.pop("ai_api_key")
    if body.clear_ai_key:
        upd["ai_api_key"] = ""
    save_settings(**upd)
    if not (body.demo_dir and importer.start(body.demo_dir)):
        _warm_async()      # your account may have changed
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
    return J(_cached(("players",), lambda: history.players(db).to_dict("records")))


class TrackIn(BaseModel):
    tracked: bool
    note: str | None = None


@app.post("/api/players/{steamid}/track")
def track(steamid: str, body: TrackIn):
    history.set_tracked(db, steamid, body.tracked, note=body.note)
    return J({"ok": True})


@app.get("/api/overview/{steamid}")
def overview(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    ms = _ms(maps_)
    return J(_cached(("overview", steamid, tuple(ms or ()), last), lambda: player_overview(db, steamid, ms, last)))


def _ms(maps_):
    return [m for m in (maps_ or "").split(",") if m] or None


@app.get("/api/habits/{steamid}")
def habits_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    from . import habits
    ms = _ms(maps_)
    return J(_cached(("habits", steamid, tuple(ms or ()), last), lambda: {
        "maps": habits.map_report(db, steamid, ms, last)["maps"],
        "engagements": habits.engagements(db, steamid, ms, last),
        "progress": habits.progress(db, steamid, ms),
    }))


@app.get("/api/playbook/{steamid}")
def playbook_ep(steamid: str, map: str, side: str = "T", last: int | None = None):
    from . import habits
    return J(_cached(("playbook", steamid, map, side, last), lambda: habits.playbook(db, steamid, map, side, last)))


@app.get("/api/utility/{steamid}")
def utility_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    from . import utility
    ms = _ms(maps_)
    return J(_cached(("utility", steamid, tuple(ms or ()), last), lambda: utility.utility_summary(db, steamid, ms, last)))


@app.get("/api/synergy/{steamid}")
def synergy_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    from . import synergy
    ms = _ms(maps_)
    return J(_cached(("synergy", steamid, tuple(ms or ()), last), lambda: synergy.synergy_report(db, steamid, ms, last)))


@app.get("/api/economy/{steamid}")
def economy_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    from . import economy
    ms = _ms(maps_)
    return J(_cached(("economy", steamid, tuple(ms or ()), last), lambda: economy.economy_report(db, steamid, ms, last)))


@app.get("/api/ratings/{steamid}")
def ratings_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    return J(_get_ratings(steamid, _ms(maps_), last))


@app.get("/api/coach/{steamid}")
def coach_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None):
    return J(_get_coach(steamid, _ms(maps_), last))


@app.get("/api/coach/{steamid}/map/{map_name}")
def cheat_sheet_ep(steamid: str, map_name: str, last: int | None = None):
    from . import coach
    return J(_cached(("cheat", steamid, map_name, last), lambda: coach.map_cheat_sheet(db, steamid, map_name, last)))


@app.get("/api/coach/{steamid}/dossier")
def dossier_ep(steamid: str, maps_: str | None = Query(None, alias="maps"), last: int | None = None, lang: str = "zh"):
    from . import coach
    ms = _ms(maps_)
    hub = _get_coach(steamid, ms, last)
    return J(_cached(("dossier", steamid, tuple(ms or ()), last, lang),
                     lambda: {"markdown": coach.build_dossier_markdown(db, steamid, ms, last, lang, hub=hub)}))


class AskCoachIn(BaseModel):
    question: str
    maps: str | None = None
    last: int | None = None
    lang: str | None = None


@app.post("/api/coach/{steamid}/ask")
def ask_coach_ep(steamid: str, body: AskCoachIn):
    from . import coach
    s = settings()
    lang = body.lang or s.get("lang", "zh")
    ms = _ms(body.maps)
    hub = _get_coach(steamid, ms, body.last)
    dossier = _cached(("dossier", steamid, tuple(ms or ()), body.last, lang),
                      lambda: {"markdown": coach.build_dossier_markdown(db, steamid, ms, body.last, lang, hub=hub)})["markdown"]
    try:
        answer = coach.ask_ai_coach(dossier, body.question, s, lang)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    return J({"answer": answer, "dossier": dossier})


class MissionIn(BaseModel):
    metric_key: str
    title: str
    title_zh: str
    baseline_val: float
    target_val: float
    direction: str = "lower"
    unit: str = "%"
    target_matches: int = 5


class MissionPatch(BaseModel):
    status: str


@app.post("/api/missions/{steamid}")
def create_mission_ep(steamid: str, body: MissionIn):
    from . import coach
    mid = history.create_mission(db, steamid, body.metric_key, body.title, body.title_zh,
                                 body.baseline_val, body.target_val, body.direction, body.unit, body.target_matches)
    return J({"id": mid, "missions": coach.evaluate_missions(db, steamid)})


@app.patch("/api/missions/{mission_id}")
def patch_mission_ep(mission_id: str, body: MissionPatch):
    try:
        history.update_mission_status(db, mission_id, body.status)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return J({"ok": True})


@app.get("/api/history/{steamid}")
def player_hist(steamid: str):
    h = history.player_history(db, steamid)
    h["played_at"] = h["played_at"].astype(str)
    return J(h.to_dict("records"))


# ------------------------------------------------------------------ matches
@app.get("/api/matches")
def matches(steamid: str | None = None):
    def _load():
        if steamid:
            df = db.q("""SELECT m.*, pm.rating, pm.kills, pm.deaths, pm.assists, pm.adr, pm.match_result, pm.rounds_won,
                                pm.team_score, pm.opp_score
                         FROM matches m JOIN player_matches pm USING (match_id) WHERE pm.steamid = ?
                         ORDER BY m.played_at DESC""", [steamid])
        else:
            df = db.q("SELECT * FROM matches ORDER BY played_at DESC")
        df["played_at"] = df["played_at"].astype(str)
        df["added_at"] = df["added_at"].astype(str)
        return df.to_dict("records")
    return J(_cached(("matches", steamid), _load))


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
    # a match report only changes when the history does (including re-imported partial matches)
    st = db.q("SELECT count(*) AS n, MAX(added_at) AS ts FROM matches").iloc[0]
    key = (match_id, player, int(st["n"]), str(st["ts"]))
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
    base = load_report_cache(match_id)
    if base is None:
        data, p = _prepared(row["path"])
        from .aim import match_aim
        from .economy import round_impacts
        from .playbook import utility_throws
        from .utility import enrich_utility_throws
        try:
            aim_cache = match_aim(p)
        except Exception:
            aim_cache = None
        try:
            ut = enrich_utility_throws(p, utility_throws(p))
        except Exception:
            ut = None
        try:
            imp = round_impacts(p)
        except Exception:
            imp = None
        base = build_base_report(p, aim_cache=aim_cache, ut_df=ut, impacts_df=imp)
        save_report_cache(match_id, base)
    try:
        rep = materialize_report(base, player=player)
    except ValueError:
        rep = materialize_report(base, player=None)
    if player and rep.get("player_focus_steamid"):
        rep["baseline"] = history.baseline(db, rep["player_focus_steamid"], exclude_match=match_id)
    rep["match_id"] = match_id
    rep["played_at"] = str(row["played_at"])
    if rep.get("player_focus_steamid"):
        from .habits import coach
        rep["coach"] = coach(rep)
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
    has_hud = "armor" in sub.columns
    has_fl = "flash_duration" in sub.columns
    has_util = "util" in sub.columns
    has_z = "Z" in sub.columns
    for sid, g in sub.groupby("steamid"):
        g = g.sort_values("tick")
        arr = [None] * len(ticks)
        arm_s = g["armor"] if has_hud else [0] * len(g)
        hlm_s = g["helmet"] if has_hud else [False] * len(g)
        def_s = g["defuser"] if has_hud else [False] * len(g)
        bal_s = g["balance"] if has_hud else [0] * len(g)
        fl_s = g["flash_duration"] if has_fl else [0.0] * len(g)
        ut_s = g["util"] if has_util else [""] * len(g)
        z_s = g["Z"] if has_z else [0.0] * len(g)
        px_prev = py_prev = pt_prev = None
        for t, x, y, z, yaw, hp, alive, w, arm, hlm, dfu, bal, fls, utl in zip(
            g["tick"], g["X"], g["Y"], z_s, g["yaw"], g["health"], g["is_alive"], g["weapon"],
            arm_s, hlm_s, def_s, bal_s, fl_s, ut_s,
        ):
            if pd.isna(x) or pd.isna(y):
                continue
            xf, yf = float(x), float(y)
            alive_b = False if pd.isna(alive) else bool(alive)
            spd = 0.0
            if alive_b and px_prev is not None and pt_prev is not None and t > pt_prev:
                dt_s = (int(t) - int(pt_prev)) / max(1.0, float(tr))
                dxy = math.hypot(xf - px_prev, yf - py_prev)
                if 0 < dt_s <= 0.5 and dxy < 300:
                    spd = round(dxy / dt_s, 0)
            px_prev, py_prev, pt_prev = (xf, yf, int(t)) if alive_b else (None, None, None)
            arr[idx[t]] = [
                round(xf, 1), round(yf, 1), 0 if pd.isna(yaw) else round(float(yaw)),
                0 if pd.isna(hp) else int(hp), alive_b, "" if pd.isna(w) else str(w),
                0 if pd.isna(arm) else int(arm), False if pd.isna(hlm) else bool(hlm), False if pd.isna(dfu) else bool(dfu), 0 if pd.isna(bal) else int(bal),
                0.0 if pd.isna(fls) else round(float(fls), 2), "" if pd.isna(utl) else str(utl),
                0.0 if pd.isna(z) else round(float(z), 0), spd,
            ]
        tracks[sid] = arr
    fe = int(r["freeze_end_tick"])

    def tsec(t):
        return round((t - fe) / tr, 2)
    dd = p.deaths[p.deaths["round"] == rnd]
    kills = [{"t": tsec(k["tick"]), "tick": int(k["tick"]), "killer": k["attacker_name"], "killer_steamid": k["attacker_steamid"],
              "victim": k["user_name"], "victim_steamid": k["user_steamid"], "weapon": k["weapon"],
              "headshot": bool(k["headshot"]) if pd.notna(k["headshot"]) else False,
              "x": k.get("user_X"), "y": k.get("user_Y"), "kx": k.get("attacker_X"), "ky": k.get("attacker_Y"),
              "killer_side": k["attacker_side"], "victim_side": k["user_side"],
              "killer_place": k.get("attacker_last_place_name"), "victim_place": k.get("user_last_place_name")}
             for _, k in dd.iterrows()]
    nades = []
    dur = {"smoke": 18, "molotov": 7, "flash": 0.6, "he": 0.6, "decoy": 3}
    exp_maps = {}
    for ev_exp, typ in (("smokegrenade_expired", "smoke"), ("inferno_expire", "molotov")):
        ee = data.event(ev_exp)
        if ee is not None and len(ee) and "entityid" in ee.columns:
            ee = ee[(ee["tick"] >= t0) & (ee["tick"] <= r["window_end_tick"] + int(20 * tr))]
            exp_maps[typ] = {int(re_["entityid"]): int(re_["tick"])
                             for _, re_ in ee.iterrows() if pd.notna(re_.get("entityid"))}
    for ev, typ in (("smokegrenade_detonate", "smoke"), ("inferno_startburn", "molotov"), ("flashbang_detonate", "flash"),
                    ("hegrenade_detonate", "he")):
        e = data.event(ev)
        if e is None or e.empty or "x" not in e.columns:
            continue
        e = e[(e["tick"] >= t0) & (e["tick"] <= t1)]
        for _, g in e.iterrows():
            ent = g.get("entityid")
            exp_tk = exp_maps.get(typ, {}).get(int(ent)) if ent is not None and pd.notna(ent) else None
            until = tsec(exp_tk) if (exp_tk is not None and exp_tk >= g["tick"]) else tsec(g["tick"] + dur[typ] * tr)
            nades.append({"type": typ, "t": tsec(g["tick"]), "tick": int(g["tick"]), "x": float(g["x"]), "y": float(g["y"]),
                          "until": until, "thrower": g.get("user_name")})
    pl = p.plants[p.plants["round"] == rnd]
    bomb = None
    if len(pl):
        b = pl.iloc[0]
        bomb = {"t": round(float(b["t"]), 2), "x": b.get("user_X"), "y": b.get("user_Y"), "site": b.get("user_last_place_name")}
    return J({"round": rnd, "map": data.map_name,
              "meta": {**maps.meta(data.map_name), "has_lower": bool(maps.radar_file(data.map_name, lower=True))},
              "tickrate": tr, "frame_ticks": [int(t) for t in ticks],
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
    with _api_cache_lock:
        _api_cache.clear()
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


@app.get("/api/digest/{steamid}")
def digest_ep(steamid: str):
    """Latest match companion digest + active mission pass/fail status."""
    def _build():
        from . import coach
        h = history.player_history(db, steamid)
        if h.empty:
            return {"match": None, "mission": None}
        last_row = h.sort_values("played_at").iloc[-1]
        mid = str(last_row["match_id"])
        ts_ = last_row.get("team_score")
        os_ = last_row.get("opp_score")
        rat_1 = _get_ratings(steamid, None, 1)
        ms = coach.evaluate_missions(db, steamid)
        act = next((m for m in ms if m.get("status") == "active"), None)
        m_digest = None
        if act:
            chk = next((c for c in act.get("checks", []) if c["match_id"] == mid), None)
            m_digest = {
                "id": act["id"], "title": act["title"], "title_zh": act["title_zh"],
                "passed_count": act["passed_count"], "checked_count": act["checked_count"],
                "passed_latest": chk["passed"] if chk else None,
                "latest_val": chk["val"] if chk else None, "unit": act["unit"],
            }
        return {
            "match": {
                "match_id": mid, "map": last_row["map"], "played_at": str(last_row["played_at"])[:16],
                "team_score": None if pd.isna(ts_) else int(ts_), "opp_score": None if pd.isna(os_) else int(os_),
                "match_result": last_row["match_result"],
                "kills": int(last_row["kills"]), "deaths": int(last_row["deaths"]),
                "adr": round(float(last_row["adr"]), 1), "rating": round(float(last_row["rating"]), 2) if pd.notna(last_row["rating"]) else None,
                "rating_3": rat_1.get("rating_3"), "leetify": rat_1.get("leetify"), "rws": rat_1.get("rws"),
            },
            "mission": m_digest,
        }
    return J(_cached(("digest", steamid), _build))


# ------------------------------------------------------------------ front end
if WEB_DIR.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = WEB_DIR / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(WEB_DIR / "index.html")


def main(host="127.0.0.1", port=8765, open_browser=True):
    import uvicorn
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    print(f"CS2 Demo Analyzer v{__version__}  http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
