"""Match history in DuckDB: scales to thousands of demos with fast aggregate queries.

Tables
  matches         one row per demo
  player_matches  per player per match stats
  insights        per player per match insight messages (en + zh)
  deaths          every death with situation + mistake tags (comma separated)
  kills           every kill with place/phase
  shots           per player per match per weapon class shooting summary
  bullets         aimed gun bullets: crosshair offset vs target body, hit, hitgroup, movement state
  bursts          engagements: shots to first hit / kill, counter-strafe stop time, peek type
  movement        jumps per player per match
  positions       every player's position each second of every live round (playbook heatmaps)
  player_rounds   per player per round: role, opening, buy, post-plant spot, rotation, places at 10/20/30 s
  utility         every grenade: throw time and place, landing spot and place
  tracked         starred players + notes
"""
from __future__ import annotations

import json
import sqlite3
import threading
import zipfile
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from . import ANALYSIS_VERSION
from .library import APP_DIR

DB_PATH = APP_DIR / "history.duckdb"
LEGACY_SQLITE = APP_DIR / "history.db"
_LOCK = threading.RLock()

PM_COLS = ["rounds", "rounds_won", "match_result", "kills", "deaths", "assists", "kd", "adr", "kast", "hs_pct",
           "opening_kills", "opening_deaths", "traded_deaths", "untraded_rate", "first_deaths", "rounds_t",
           "rounds_ct", "early_deaths_t", "early_deaths_ct", "avg_death_time", "first_engagement_avg_time",
           "utility_thrown", "utility_timing_score", "flashes_thrown", "enemy_blind_s_per_flash", "team_blind_s",
           "rating", "kpr", "multi_kills_3plus", "aces", "clutches_attempted", "clutches_won", "team_score", "opp_score"]
_PM_TYPES = {"match_result": "VARCHAR"}
_INT = {"rounds", "rounds_won", "kills", "deaths", "assists", "opening_kills", "opening_deaths", "traded_deaths",
        "first_deaths", "rounds_t", "rounds_ct", "early_deaths_t", "early_deaths_ct", "utility_thrown", "flashes_thrown",
        "multi_kills_3plus", "aces", "clutches_attempted", "clutches_won", "team_score", "opp_score"}

DEATH_COLS = ["round", "tick", "t", "phase", "post_plant", "steamid", "name", "side", "place", "x", "y", "killer",
              "killer_steamid", "killer_x", "killer_y", "killer_place", "killer_weapon", "weapon", "headshot", "distance",
              "team_alive", "enemy_alive", "adv", "buy", "traded", "tags", "mate_dist", "after_kill"]
KILL_COLS = ["round", "t", "phase", "steamid", "side", "place", "x", "y", "weapon", "headshot", "victim_steamid"]
BULLET_DB_COLS = ["round", "steamid", "weapon", "wclass", "burst", "idx", "dist", "h_off", "v_off", "hit", "hitgroup",
                  "speed_ratio", "moving", "airborne", "ducking"]
BURST_DB_COLS = ["round", "t", "steamid", "weapon", "wclass", "burst", "target", "dist", "shots", "hits", "first_hit_n",
                 "killed", "shots_to_kill", "hs_kill", "died", "first_speed_ratio", "first_moving", "first_airborne",
                 "spray_moving", "crouch_spray", "stop_ms", "peek", "reversals", "pre_max_ratio", "pre_path",
                 "ttd_ms", "pre_aim_deg", "first_err_deg"]
POS_COLS = ["round", "t", "steamid", "side", "x", "y", "place"]
PR_COLS = ["round", "steamid", "side", "won", "kills", "died", "death_t", "opening", "first_contact", "role", "buy", "planted",
           "pp_place", "pp_dist", "rot_t", "rot_dur", "place_10", "place_20", "place_30"]
UTIL_COLS = ["round", "steamid", "side", "type", "t", "land_t", "throw_place", "throw_x", "throw_y", "x", "y", "place",
             "on_time", "enemies_blinded", "enemy_blind_s", "teammates_blinded", "team_blind_s",
             "flash_assists", "enemy_dmg", "team_dmg", "kills", "duration_s", "wasted"]
IMPACT_COLS = ["round", "t", "killer_steamid", "killer_side", "victim_steamid", "victim_side",
               "t_alive_before", "ct_alive_before", "planted", "p_before", "p_after", "delta_pct",
               "buy_killer", "buy_victim"]
CLUTCH_COLS = ["round", "steamid", "side", "vs", "t", "won", "post_plant"]
SCHEMA_VERSION = "6"
DATA_TABLES = ["matches", "player_matches", "insights", "deaths", "kills", "shots", "bullets", "bursts", "movement",
               "positions", "player_rounds", "utility", "round_impacts", "clutches"]
SHOT_COLS = ["steamid", "wclass", "shots", "first_shots", "first_moving", "first_airborne", "first_hits"]


def _schema() -> str:
    pm = ", ".join(f"{c} {_PM_TYPES.get(c, 'INTEGER' if c in _INT else 'DOUBLE')}" for c in PM_COLS)
    return f"""
    CREATE TABLE IF NOT EXISTS matches (match_id VARCHAR PRIMARY KEY, path VARCHAR, file_name VARCHAR,
        played_at TIMESTAMP, map VARCHAR, source VARCHAR, rounds INTEGER, wins_a INTEGER, wins_b INTEGER,
        analyzer_version VARCHAR, added_at TIMESTAMP, file_size BIGINT);
    CREATE TABLE IF NOT EXISTS player_matches (match_id VARCHAR, steamid VARCHAR, name VARCHAR, {pm});
    CREATE TABLE IF NOT EXISTS insights (match_id VARCHAR, steamid VARCHAR, key VARCHAR, type VARCHAR, severity VARCHAR,
        message VARCHAR, message_zh VARCHAR, rounds VARCHAR);
    CREATE TABLE IF NOT EXISTS deaths (match_id VARCHAR, map VARCHAR, "round" INTEGER, tick INTEGER, t DOUBLE,
        phase VARCHAR, post_plant BOOLEAN, steamid VARCHAR, name VARCHAR, side VARCHAR, place VARCHAR, x DOUBLE, y DOUBLE,
        killer VARCHAR, killer_steamid VARCHAR, killer_x DOUBLE, killer_y DOUBLE, killer_place VARCHAR,
        killer_weapon VARCHAR, weapon VARCHAR, headshot BOOLEAN, distance DOUBLE, team_alive INTEGER,
        enemy_alive INTEGER, adv INTEGER, buy VARCHAR, traded BOOLEAN, tags VARCHAR, mate_dist DOUBLE, after_kill VARCHAR);
    CREATE TABLE IF NOT EXISTS kills (match_id VARCHAR, map VARCHAR, "round" INTEGER, t DOUBLE, phase VARCHAR,
        steamid VARCHAR, side VARCHAR, place VARCHAR, x DOUBLE, y DOUBLE, weapon VARCHAR, headshot BOOLEAN,
        victim_steamid VARCHAR);
    CREATE TABLE IF NOT EXISTS shots (match_id VARCHAR, steamid VARCHAR, wclass VARCHAR, shots INTEGER,
        first_shots INTEGER, first_moving INTEGER, first_airborne INTEGER, first_hits INTEGER);
    CREATE TABLE IF NOT EXISTS bullets (match_id VARCHAR, map VARCHAR, "round" INTEGER, steamid VARCHAR, weapon VARCHAR,
        wclass VARCHAR, burst INTEGER, idx INTEGER, dist DOUBLE, h_off DOUBLE, v_off DOUBLE, hit BOOLEAN, hitgroup VARCHAR,
        speed_ratio DOUBLE, moving BOOLEAN, airborne BOOLEAN, ducking BOOLEAN);
    CREATE TABLE IF NOT EXISTS bursts (match_id VARCHAR, map VARCHAR, "round" INTEGER, t DOUBLE, steamid VARCHAR,
        weapon VARCHAR, wclass VARCHAR, burst INTEGER, target VARCHAR, dist DOUBLE, shots INTEGER, hits INTEGER,
        first_hit_n INTEGER, killed BOOLEAN, shots_to_kill INTEGER, hs_kill BOOLEAN, died BOOLEAN, first_speed_ratio DOUBLE,
        first_moving BOOLEAN, first_airborne BOOLEAN, spray_moving DOUBLE, crouch_spray BOOLEAN, stop_ms DOUBLE,
        peek VARCHAR, reversals INTEGER, pre_max_ratio DOUBLE, pre_path DOUBLE,
        ttd_ms DOUBLE, pre_aim_deg DOUBLE, first_err_deg DOUBLE);
    CREATE TABLE IF NOT EXISTS movement (match_id VARCHAR, steamid VARCHAR, footsteps INTEGER, jumps INTEGER);
    CREATE TABLE IF NOT EXISTS positions (match_id VARCHAR, map VARCHAR, "round" INTEGER, t INTEGER, steamid VARCHAR,
        side VARCHAR, x REAL, y REAL, place VARCHAR);
    CREATE TABLE IF NOT EXISTS player_rounds (match_id VARCHAR, map VARCHAR, "round" INTEGER, steamid VARCHAR, side VARCHAR,
        won BOOLEAN, kills INTEGER, died BOOLEAN, death_t DOUBLE, opening VARCHAR, first_contact BOOLEAN, role VARCHAR,
        buy VARCHAR, planted BOOLEAN, pp_place VARCHAR, pp_dist DOUBLE, rot_t DOUBLE, rot_dur DOUBLE,
        place_10 VARCHAR, place_20 VARCHAR, place_30 VARCHAR);
    CREATE TABLE IF NOT EXISTS utility (match_id VARCHAR, map VARCHAR, "round" INTEGER, steamid VARCHAR, side VARCHAR,
        type VARCHAR, t DOUBLE, land_t DOUBLE, throw_place VARCHAR, throw_x DOUBLE, throw_y DOUBLE,
        x DOUBLE, y DOUBLE, place VARCHAR,
        on_time BOOLEAN, enemies_blinded INTEGER, enemy_blind_s DOUBLE, teammates_blinded INTEGER, team_blind_s DOUBLE,
        flash_assists INTEGER, enemy_dmg INTEGER, team_dmg INTEGER, kills INTEGER, duration_s DOUBLE, wasted BOOLEAN);
    CREATE TABLE IF NOT EXISTS round_impacts (match_id VARCHAR, map VARCHAR, "round" INTEGER, t DOUBLE,
        killer_steamid VARCHAR, killer_side VARCHAR, victim_steamid VARCHAR, victim_side VARCHAR,
        t_alive_before INTEGER, ct_alive_before INTEGER, planted BOOLEAN, p_before DOUBLE, p_after DOUBLE,
        delta_pct DOUBLE, buy_killer VARCHAR, buy_victim VARCHAR);
    CREATE TABLE IF NOT EXISTS clutches (match_id VARCHAR, map VARCHAR, "round" INTEGER, steamid VARCHAR,
        side VARCHAR, vs INTEGER, t DOUBLE, won BOOLEAN, post_plant BOOLEAN);
    CREATE TABLE IF NOT EXISTS meta (k VARCHAR PRIMARY KEY, v VARCHAR);
    CREATE TABLE IF NOT EXISTS tracked (steamid VARCHAR PRIMARY KEY, label VARCHAR, note VARCHAR, added_at TIMESTAMP);
    CREATE TABLE IF NOT EXISTS missions (id VARCHAR PRIMARY KEY, steamid VARCHAR, metric_key VARCHAR,
        title VARCHAR, title_zh VARCHAR, baseline_val DOUBLE, target_val DOUBLE, direction VARCHAR,
        unit VARCHAR, target_matches INTEGER, status VARCHAR, created_at TIMESTAMP);
    """


class DB:
    """Thread-safe wrapper (FastAPI handlers + background importer share one DuckDB file)."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(str(self.path))
        self.version = 0
        self.con.execute("CREATE TABLE IF NOT EXISTS meta (k VARCHAR PRIMARY KEY, v VARCHAR)")
        cur = self.con.execute("SELECT v FROM meta WHERE k = 'schema'").fetchall()
        if not cur or cur[0][0] != SCHEMA_VERSION:
            # data tables are a cache of the demos: rebuild them (tracked players + notes are kept)
            for t in DATA_TABLES:
                self.con.execute(f"DROP TABLE IF EXISTS {t}")
            self.con.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", [SCHEMA_VERSION])
        self.con.execute(_schema())
        self._add_columns()
        self._migrate_tracked()

    # Columns added after a release: added in place (no history rebuild); matches stored without them are
    # marked for a quick re-analysis (parsed demos are reused, nothing is imported again).
    _ADDED_COLUMNS = [("deaths", "after_kill", "VARCHAR")]

    def _add_columns(self):
        for table, col, typ in self._ADDED_COLUMNS:
            have = {r[0] for r in self.con.execute(f"DESCRIBE {table}").fetchall()}
            if col not in have:
                self.con.execute(f'ALTER TABLE {table} ADD COLUMN "{col}" {typ}')
                self.con.execute("UPDATE matches SET analyzer_version = 'needs-update'")

    def _migrate_tracked(self):
        legacy = self.path.parent / LEGACY_SQLITE.name
        if not legacy.exists() or self.q("SELECT COUNT(*) n FROM tracked")["n"][0] > 0:
            return
        try:
            with sqlite3.connect(str(legacy)) as old:
                rows = old.execute("SELECT steamid, label, note, added_at FROM tracked").fetchall()
            for r in rows:
                self.x("INSERT OR IGNORE INTO tracked VALUES (?, ?, ?, ?)", list(r))
        except Exception:
            pass

    def q(self, sql: str, params=None) -> pd.DataFrame:
        with _LOCK:
            return self.con.execute(sql, params or []).df()

    def x(self, sql: str, params=None):
        with _LOCK:
            self.con.execute(sql, params or [])
            self.version += 1

    def insert_df(self, table: str, df: pd.DataFrame, cols: list[str]):
        if df is None or df.empty:
            return
        with _LOCK:
            self.con.register("_tmp", df[cols])
            quoted = ", ".join(f'"{c}"' for c in cols)
            self.con.execute(f"INSERT INTO {table} ({quoted}) SELECT {quoted} FROM _tmp")
            self.con.unregister("_tmp")
            self.version += 1


def connect(path=None) -> DB:
    return DB(path)


def match_id_for(path) -> str:
    return Path(path).stem


def played_at(path) -> str:
    p = Path(path)
    ts = datetime.fromtimestamp(p.stat().st_mtime)
    if p.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(p) as zf:
                info = max((i for i in zf.infolist() if i.filename.lower().endswith(".dem")), key=lambda i: i.file_size)
                ts = datetime(*info.date_time)
        except Exception:
            pass
    return ts.isoformat(timespec="minutes")


def has_match(db: DB, match_id: str) -> bool:
    r = db.q("SELECT analyzer_version FROM matches WHERE match_id = ?", [match_id])
    return len(r) > 0 and r["analyzer_version"][0] == ANALYSIS_VERSION


def known_match_sizes(db: DB) -> dict[str, int]:
    r = db.q("SELECT match_id, file_size FROM matches WHERE analyzer_version = ?", [ANALYSIS_VERSION])
    return {m: int(s or 0) for m, s in zip(r["match_id"], r["file_size"])}


def known_match_ids(db: DB) -> set:
    return set(known_match_sizes(db))


def analyze_match(path, data, prepared=None) -> dict:
    """Analyze every player of a parsed demo. Pure computation (no database), so it can run in a worker
    process; store_match() writes the result."""
    from .aim import match_aim
    from .analysis import clutches, death_context, kill_context, player_stats, prepare, shooting_summary, team_scores
    from .economy import round_impacts
    from .insights import generate_insights
    from .library import save_report_cache
    from .report import build_base_report
    from .utility import enrich_utility_throws

    p_path = Path(path)
    mid = match_id_for(p_path)
    fsize = p_path.stat().st_size if p_path.exists() else 0
    p = prepared or prepare(data)
    stats = player_stats(p)
    ts = team_scores(p)
    dc, kc, sh = death_context(p), kill_context(p), shooting_summary(p)
    try:
        aim_cache = match_aim(p)
        bl, bu, mv = aim_cache
    except Exception:
        aim_cache = None
        bl = bu = mv = pd.DataFrame()
    try:
        from .playbook import player_rounds, positions, utility_throws
        pos = positions(p)
        prs = player_rounds(p, pos)
    except Exception as e:
        pos = prs = pd.DataFrame()
        data.warnings.append(f"playbook data unavailable ({e})")
    try:
        from .playbook import utility_throws
        ut = enrich_utility_throws(p, utility_throws(p))
    except Exception as e:
        ut = pd.DataFrame()
        data.warnings.append(f"utility data unavailable ({e})")
    try:
        imp = round_impacts(p)
    except Exception:
        imp = pd.DataFrame()
    try:
        cl_df = clutches(p)
        if len(cl_df):
            pl_t = dict(zip(p.plants["round"].astype(int), p.plants["t"])) if len(p.plants) else {}
            cl_df = cl_df.copy()
            cl_df["post_plant"] = [bool(int(r.round) in pl_t and float(r.t) >= float(pl_t[int(r.round)])) for r in cl_df.itertuples(index=False)]
        else:
            cl_df = pd.DataFrame(columns=CLUTCH_COLS)
    except Exception:
        cl_df = pd.DataFrame()

    insights_by_sid = {sid: generate_insights(p, sid, raw_places=True) for sid in stats["steamid"]} if not stats.empty else {}
    ins_rows = [{"match_id": mid, "steamid": sid, "key": ins.get("key", ins["type"]), "type": ins["type"],
                 "severity": ins["severity"], "message": ins["message"], "message_zh": ins.get("message_zh"),
                 "rounds": json.dumps(ins["rounds"])} for sid, lst in insights_by_sid.items() for ins in lst]
    try:
        base = build_base_report(p, stats=stats, aim_cache=aim_cache, ut_df=ut, impacts_df=imp,
                                 insights_by_sid=insights_by_sid)
        save_report_cache(mid, base)
    except Exception:
        pass
    return {"mid": mid, "path": str(path), "file_name": p_path.name, "played_at": played_at(path),
            "map": data.map_name, "source": data.source, "n_rounds": int(len(p.rounds)), "ts": {"A": ts["A"], "B": ts["B"]},
            "fsize": fsize, "stats": stats, "ins_rows": ins_rows, "dc": dc, "kc": kc, "sh": sh, "bl": bl, "bu": bu,
            "mv": mv, "pos": pos, "prs": prs, "ut": ut, "imp": imp, "cl_df": cl_df}


def store_match(db: DB, R: dict) -> str:
    """Write one analyzed match (from analyze_match) into the history, replacing its old rows."""
    mid, path, map_name = R["mid"], R["path"], R["map"]
    stats, dc, kc, sh, bl, bu, mv = R["stats"], R["dc"], R["kc"], R["sh"], R["bl"], R["bu"], R["mv"]
    pos, prs, ut, imp, cl_df = R["pos"], R["prs"], R["ut"], R["imp"], R["cl_df"]
    with _LOCK:
        for t in DATA_TABLES:
            db.x(f"DELETE FROM {t} WHERE match_id = ?", [mid])
        db.x("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
            mid, path, R["file_name"], R["played_at"], map_name, R["source"], R["n_rounds"],
            int(R["ts"]["A"]), int(R["ts"]["B"]), ANALYSIS_VERSION,
            datetime.now().isoformat(timespec="seconds"), R["fsize"]])
        if not stats.empty:
            st = stats.copy()
            st.insert(0, "match_id", mid)
            for c in PM_COLS:
                if c not in st:
                    st[c] = None
            db.insert_df("player_matches", st, ["match_id", "steamid", "name"] + PM_COLS)
            db.insert_df("insights", pd.DataFrame(R["ins_rows"]), ["match_id", "steamid", "key", "type", "severity", "message",
                                                           "message_zh", "rounds"])
        if not dc.empty:
            dc = dc.copy()
            dc["tags"] = dc["tags"].map(lambda t: ",".join(t))
            dc.insert(0, "map", map_name)
            dc.insert(0, "match_id", mid)
            for c in ("x", "y", "killer_x", "killer_y", "distance", "mate_dist"):
                dc[c] = pd.to_numeric(dc[c], errors="coerce")
            for c in ("team_alive", "enemy_alive", "adv"):
                dc[c] = pd.to_numeric(dc[c], errors="coerce").astype("Int64")
            db.insert_df("deaths", dc, ["match_id", "map"] + DEATH_COLS)
        if not kc.empty:
            kc = kc.copy()
            kc.insert(0, "map", map_name)
            kc.insert(0, "match_id", mid)
            db.insert_df("kills", kc, ["match_id", "map"] + KILL_COLS)
        if not sh.empty:
            sh = sh.copy()
            sh.insert(0, "match_id", mid)
            db.insert_df("shots", sh, ["match_id"] + SHOT_COLS)
        for name, df, cols in (("bullets", bl, BULLET_DB_COLS), ("bursts", bu, BURST_DB_COLS)):
            if len(df):
                df = df.copy()
                df.insert(0, "map", map_name)
                df.insert(0, "match_id", mid)
                for c in ("first_hit_n", "shots_to_kill", "reversals"):
                    if c in df:
                        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
                for c in ("ttd_ms", "pre_aim_deg", "first_err_deg"):
                    if c in df:
                        df[c] = pd.to_numeric(df[c], errors="coerce")
                db.insert_df(name, df, ["match_id", "map"] + cols)
        if len(ut):
            ut = ut.copy()
            for c in ("enemies_blinded", "teammates_blinded", "flash_assists", "enemy_dmg", "team_dmg", "kills"):
                if c in ut:
                    ut[c] = pd.to_numeric(ut[c], errors="coerce").fillna(0).astype("Int64")
            for c in ("duration_s", "throw_x", "throw_y"):
                if c in ut:
                    ut[c] = pd.to_numeric(ut[c], errors="coerce")
            for c in ("on_time", "wasted"):
                if c in ut:
                    ut[c] = ut[c].fillna(False).astype(bool)
        for name, df, cols in (("positions", pos, POS_COLS), ("player_rounds", prs, PR_COLS),
                               ("utility", ut, UTIL_COLS), ("round_impacts", imp, IMPACT_COLS),
                               ("clutches", cl_df, CLUTCH_COLS)):
            if len(df):
                df = df.copy()
                df.insert(0, "map", map_name)
                df.insert(0, "match_id", mid)
                db.insert_df(name, df, ["match_id", "map"] + cols)
        if len(mv):
            mv = mv.copy()
            mv.insert(0, "match_id", mid)
            db.insert_df("movement", mv, ["match_id", "steamid", "footsteps", "jumps"])
    return mid


def save_match(db: DB, path, data, prepared=None) -> str:
    """Analyze every player of a parsed demo and store results + contexts."""
    return store_match(db, analyze_match(path, data, prepared))


# ------------------------------------------------------------------ queries
def players(db: DB) -> pd.DataFrame:
    return db.q("""
        WITH last AS (
            SELECT pm.steamid, arg_max(pm.name, m.played_at) AS name, COUNT(*) AS matches, MAX(m.played_at) AS last_seen
            FROM player_matches pm JOIN matches m USING (match_id) GROUP BY pm.steamid)
        SELECT last.*, (t.steamid IS NOT NULL) AS tracked, t.label, t.note
        FROM last LEFT JOIN tracked t USING (steamid)
        ORDER BY tracked DESC, matches DESC, last_seen DESC""")


def find_steamid(db: DB, name: str):
    if not name:
        return None
    r = db.q("""SELECT steamid FROM player_matches WHERE lower(name) = lower(?) OR steamid = ?
                GROUP BY steamid ORDER BY COUNT(*) DESC LIMIT 1""", [name, name])
    if len(r):
        return r["steamid"][0]
    r = db.q("""SELECT steamid FROM player_matches WHERE contains(lower(name), lower(?))
                GROUP BY steamid ORDER BY COUNT(*) DESC LIMIT 1""", [name])
    return r["steamid"][0] if len(r) else None


def player_history(db: DB, steamid: str) -> pd.DataFrame:
    df = db.q("""SELECT m.played_at, m.map, m.match_id, m.file_name, m.path, pm.* EXCLUDE (match_id)
                 FROM player_matches pm JOIN matches m USING (match_id)
                 WHERE pm.steamid = ? ORDER BY m.played_at""", [steamid])
    if df.empty:
        return df
    att = df["opening_kills"] + df["opening_deaths"]
    df["opening_win_pct"] = (100 * df["opening_kills"] / att.where(att > 0)).round(1)
    df["early_death_pct_t"] = (100 * df["early_deaths_t"] / df["rounds_t"].where(df["rounds_t"] > 0)).round(1)
    df["early_death_pct_ct"] = (100 * df["early_deaths_ct"] / df["rounds_ct"].where(df["rounds_ct"] > 0)).round(1)
    df["first_death_pct"] = (100 * df["first_deaths"] / df["rounds"]).round(1)
    return df


def recurring_insights(db: DB, steamid: str, match_ids=None) -> pd.DataFrame:
    from .callouts import render_text

    df = db.q("""SELECT i.key, i.type, i.severity, i.message, COALESCE(i.message_zh, i.message) AS message_zh,
                        m.played_at, m.map, i.match_id
                 FROM insights i JOIN matches m USING (match_id) WHERE i.steamid = ? ORDER BY m.played_at DESC""", [steamid])
    if match_ids is not None:
        df = df[df["match_id"].isin(set(match_ids))]
    total = len(set(match_ids)) if match_ids is not None else int(
        db.q("SELECT COUNT(*) n FROM player_matches WHERE steamid = ?", [steamid])["n"][0])
    if df.empty:
        return df
    g = df.groupby("key").agg(
        type=("type", "first"), matches=("match_id", "nunique"), high=("severity", lambda s: int((s == "high").sum())),
        latest_message=("message", "first"), latest_message_zh=("message_zh", "first"), latest_map=("map", "first"),
        last_seen=("played_at", "first"), positive=("severity", lambda s: bool((s == "positive").all()))).reset_index()
    g["latest_message"] = [render_text(mp, msg, "en") for mp, msg in zip(g["latest_map"], g["latest_message"])]
    g["latest_message_zh"] = [render_text(mp, msg, "zh") for mp, msg in zip(g["latest_map"], g["latest_message_zh"])]
    g["share"] = (g["matches"] / max(total, 1)).round(2)
    g["total_matches"] = total
    return g.sort_values(["positive", "matches", "high"], ascending=[True, False, False]).reset_index(drop=True)


def set_tracked(db: DB, steamid: str, tracked: bool, label: str | None = None, note: str | None = None):
    if tracked:
        db.x("""INSERT INTO tracked VALUES (?, ?, ?, ?) ON CONFLICT (steamid) DO UPDATE SET
                label = COALESCE(excluded.label, tracked.label), note = COALESCE(excluded.note, tracked.note)""",
             [steamid, label, note, datetime.now().isoformat(timespec="seconds")])
    else:
        db.x("DELETE FROM tracked WHERE steamid = ?", [steamid])


def baseline(db: DB, steamid: str, exclude_match: str | None = None, last_n: int = 10) -> dict:
    df = player_history(db, steamid)
    if exclude_match:
        df = df[df["match_id"] != exclude_match]
    df = df.tail(last_n)
    if df.empty:
        return {}
    cols = ["rating", "adr", "kast", "hs_pct", "kd", "avg_death_time", "first_engagement_avg_time", "utility_timing_score",
            "opening_win_pct", "first_death_pct"]
    return {"matches": len(df), **{c: (round(float(df[c].mean()), 2) if df[c].notna().any() else None) for c in cols}}


def list_missions(db: DB, steamid: str) -> list[dict]:
    df = db.q("""SELECT * FROM missions WHERE steamid = ? AND status IN ('active', 'graduated')
                 ORDER BY (status = 'active') DESC, created_at DESC""", [steamid])
    if df.empty:
        return []
    df = df.copy()
    df["created_at"] = df["created_at"].astype(str)
    return df.to_dict("records")


def create_mission(db: DB, steamid: str, metric_key: str, title: str, title_zh: str,
                   baseline_val: float, target_val: float, direction: str = "lower",
                   unit: str = "%", target_matches: int = 5) -> str:
    mid = f"{steamid}_{metric_key}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    with _LOCK:
        # Keep 1 primary active mission cleanly (archive older active missions for same player)
        db.x("UPDATE missions SET status = 'dismissed' WHERE steamid = ? AND status = 'active'", [steamid])
        db.x("""INSERT INTO missions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)""",
             [mid, steamid, metric_key, title, title_zh, float(baseline_val), float(target_val),
              direction, unit, int(target_matches), datetime.now().isoformat(timespec="seconds")])
    return mid


def update_mission_status(db: DB, mission_id: str, status: str) -> None:
    if status not in ("active", "graduated", "dismissed"):
        raise ValueError(f"invalid mission status: {status}")
    with _LOCK:
        db.x("UPDATE missions SET status = ? WHERE id = ?", [status, mission_id])
