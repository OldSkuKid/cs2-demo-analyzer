"""Readable callouts for the map's built-in place names.

Demos only carry the map's own nav-mesh place names (for example `Ruins`, `LongA`, `PalaceInterior`). Players know
places by community callouts instead, so each place name maps to (English callout, Chinese callout, short hint).

The Chinese names follow what Perfect World (完美世界) players use: the Perfect World CS site's map guides
(csgo.com.cn), 17173's 報點教學 and the lineup site cs2ai.cn. They are written in traditional characters.
Unknown places fall back to the raw name, so new maps still work.

You can rename any place yourself in `~/.cs2analyzer/callouts.json`:

    {"de_ancient": {"Ruins": "B 外圍"}, "de_mirage": {"Stairs": {"zh": "跳台", "en": "Stairs"}}}
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

# place -> (en, zh, zh hint where it is)
COMMON = {
    "TSpawn": ("T Spawn", "匪家", "T 出生點"),
    "CTSpawn": ("CT Spawn", "警家", "CT 出生點"),
    "BombsiteA": ("A Site", "A 包點", ""),
    "BombsiteB": ("B Site", "B 包點", ""),
}

CALLOUTS: dict[str, dict[str, tuple[str, str, str]]] = {
    "de_dust2": {
        "OutsideLong": ("Outside Long", "A 門外", "匪家到 A 門之間"),
        "LongDoors": ("Long Doors", "A 門", "往 A 大的雙門"),
        "LongA": ("Long A", "A 大", "A 大道"),
        "Side": ("Blue / Side", "A 大藍箱", "A 門內側、藍箱一帶"),
        "Pit": ("Pit", "A 坑", "A 大盡頭的坑"),
        "ARamp": ("A Ramp", "A 斜坡", "A 大上 A 包點的坡"),
        "ExtendedA": ("A Cross / CT side", "A 點 CT 側", "A 包點靠警家的一側"),
        "UnderA": ("Under A", "A 點下", "A 包點下方、警家往 A 的通道"),
        "Catwalk": ("Short / Catwalk", "A 小", "中路上 A 的走道"),
        "ShortStairs": ("Short Stairs", "A 小樓梯", "A 小上 A 包點的樓梯"),
        "TopofMid": ("Top Mid", "中遠", "匪家這側的中路"),
        "Middle": ("Mid", "中路", ""),
        "MidDoors": ("Mid Doors", "中門", "中路通警家的門"),
        "LowerTunnel": ("Lower Tunnels", "下洞", "中路通 B 洞的下層通道"),
        "TunnelStairs": ("Tunnel Stairs", "B 洞樓梯", "下洞上 B 洞的樓梯"),
        "UpperTunnel": ("Upper Tunnels", "B 洞", "B 洞內，出口通 B 包點"),
        "OutsideTunnel": ("Outside Tunnels", "B 洞外", "匪家進 B 洞之前"),
        "TRamp": ("T Ramp", "匪家斜坡", "匪家往 B 洞的坡"),
        "BDoors": ("B Doors", "B 門", "警家往 B 包點的門"),
        "Hole": ("B Window", "B 窗", "B 包點後方的窗"),
    },
    "de_mirage": {
        # Perfect World official guide (csgo.com.cn) + 17173 報點教學
        "TRamp": ("A Ramp / A Main", "A1", "匪家往 A 的斜坡（A 門）"),
        "PalaceAlley": ("Palace Alley", "A1 外", "宮殿巷道，匪家往 A1 和 A 二樓"),
        "PalaceInterior": ("Palace", "A 二樓", "宮殿"),
        "Scaffolding": ("Scaffolding", "腳手架", "A 二樓出口下、A 包點旁"),
        "Stairs": ("Stairs", "跳台", "A 包點旁上拱門的樓梯"),
        "Jungle": ("Jungle", "Jungle（長槍位）", "跳台旁、拱門與警亭之間"),
        "Connector": ("Connector", "拱門", "中路與 A 之間的連接"),
        "SnipersNest": ("Window", "VIP", "中路警家側的狙擊窗"),
        "TopofMid": ("Top Mid", "中遠", "匪家這側的中路（草車）"),
        "Middle": ("Mid", "中路", ""),
        "Catwalk": ("Short", "B 小", "中路往 B 的短道"),
        "Ladder": ("Ladder Room", "小黑屋", "中路梯子房"),
        "Underpass": ("Underpass", "下水道", "中路下方通 B 的地道"),
        "SideAlley": ("T Side Alley", "T 後", "匪家旁、通中路的側巷"),
        "House": ("T Apartments", "匪二樓", "匪家往 B 二樓的房子"),
        "BackAlley": ("Back Alley", "B 二樓外", "通 B 二樓的後巷"),
        "Apartments": ("B Apartments", "B 二樓", "B 包點旁的公寓"),
        "Truck": ("Van", "白車", "B 包點的白色廂型車"),
        "Shop": ("Market", "超市", "警家往 B 的商店"),
    },
    "de_nuke": {
        "Outside": ("Outside", "外場", ""),
        "Lobby": ("Lobby", "匪廳", "匪家進內場的大廳"),
        "Squeaky": ("Squeaky", "鐵門", "匪廳通 A 包點的鐵門"),
        "Hut": ("Hut", "黃房", "匪廳通 A 包點的小屋"),
        "HutRoof": ("Hut Roof", "黃房上", "A 包點的黃房屋頂"),
        "Rafters": ("Rafters", "橫樑", "A 包點上方的鐵架"),
        "Heaven": ("Heaven", "天堂", "A 包點上方警家的平台"),
        "Hell": ("Hell", "地獄", "天堂下方的 A 包點角落"),
        "Crane": ("Crane", "吊車", "A 包點的吊車一帶"),
        "Vents": ("Vents", "管道", "A 包點通 B 包點的管道"),
        "Ramp": ("Ramp", "B 斜坡", "匪廳往 B 包點的坡"),
        "Control": ("Control Room", "控制室", "B 斜坡旁"),
        "Trophy": ("Trophy Room", "獎盃室", "匪廳旁"),
        "Vending": ("Vending", "販賣機", "匪廳通 B 斜坡的轉角"),
        "Decon": ("Decon", "消毒室", "B 包點旁"),
        "Secret": ("Secret", "密道", "外場通 B 包點的路"),
        "Silo": ("Silo", "水塔", "外場匪家側的筒倉"),
        "Roof": ("Roof", "屋頂", "外場上方的屋頂"),
        "Garage": ("Garage", "大倉", "外場警家側的車庫"),
        "Mini": ("Mini / Main", "正門", "外場通往 A 包點的捲門"),
        "Tunnels": ("Tunnels", "地道", "外場旁的地道"),
        "Admin": ("Admin", "管理室", "警家往 B 斜坡的房間"),
        "Catwalk": ("Catwalk", "走道", "A 包點上方警家側"),
        "Observation": ("Observation", "觀察室", "警家側、A 包點附近"),
        "LockerRoom": ("Locker Room", "更衣室", "警家往 A 包點的房間"),
    },
    "de_ancient": {
        # names from cs2ai.cn's Ancient lineups (匪家 / 甜甜圈 / A 廳 / B 長 / B 斜 / 黑屋). 遺跡 is the small house
        # beside A site (checked with a Perfect World player); the map's own "Ruins" is the T-side area towards B.
        "Ruins": ("Outside B", "B 外", "匪家往 B 的外圍，接 B 長"),
        "TSideLower": ("B Lane", "B 長", "B 外往 B 斜的長道"),
        "Ramp": ("B Ramp", "B 斜", "B 長上 B 包點的斜坡"),
        "SideEntrance": ("Cave", "黑屋", "中路通 B 包點的暗房（B 包黑屋口）"),
        "Alley": ("B Doors (CT)", "B 門", "警家往 B 包點"),
        "Middle": ("Mid", "中路", ""),
        "TSideUpper": ("T Mid", "匪中", "匪家往中路的上層"),
        "TopofMid": ("CT Mid", "警中", "警家這側的中路"),
        "SideHall": ("Donut", "甜甜圈", "中路通 A 包點的側廳"),
        "MainHall": ("A Main", "A 廳", "匪家往 A 包點的主道"),
        "Outside": ("Outside A Main", "A 廳外", "匪家到 A 廳之間"),
        "House": ("House", "遺跡", "A 包點旁的小屋，從警家往 A 走的右手邊"),
        "Water": ("Water", "水區", "匪家旁的水道"),
        "Tunnel": ("T Tunnel", "匪口", "匪家出口的地道"),
    },
    "de_anubis": {
        # Chinese callouts from 急速電競's Anubis guide (sohu, 2022-12), matched to the map's place names by where
        # players stand in real demos (T spawn south, CT spawn north, A east, B west)
        "Ruins": ("Ruins", "遺跡", "匪家左側、B 通上方的平台"),
        "OutsideLong": ("B Main", "B 通", "匪家往 B 的長道（B 外 / B 長）"),
        "BackofB": ("Back of B", "B 平台", "B 包點後方（死點）"),
        "Connector": ("B Connector to Water", "小黑屋", "B 包點通往水下"),
        "Bricks": ("B Connector to CT Mid", "B 連接", "B 包點通往警中"),
        "Alley": ("Alley", "巷道", "B 包點往警家的巷子"),
        "SnipersNest": ("Sniper's Nest", "狙位", "巷道旁的狙擊位"),
        "LowerTunnel": ("Tunnel", "隧道", "巷道通往警家"),
        "CTSideUpper": ("CT Upper", "警家上", "警家靠 B 的一側"),
        "Water": ("CT Water", "警家水道", "警家後方的水道"),
        "Bridge": ("T Mid", "匪中", "出匪口左側、出遺跡右手的中路"),
        "Street": ("T Exit", "匪口", "匪家右側的出口"),
        "TStairs": ("T Stairs", "側梯", "匪口右側的樓梯，通往水下"),
        "Canal": ("Canal", "水下", "地圖中間的運河，T 的關鍵控制區"),
        "TSideUpper": ("A Jump / Boat", "A 跳台", "匪口一直往右，通往船和 A 大"),
        "Main": ("A Main", "A 大", "通往 A 包點（A 外）"),
        "Fountain": ("Fountain", "噴泉", "A 包點旁的噴泉"),
        "Heaven": ("Heaven", "三樓", "A 包點上方的高台"),
        "TunnelStairs": ("Spiral Stairs", "旋梯", "警家通往三樓的樓梯"),
        "Tunnel": ("CT to A", "旋梯下", "警家往旋梯 / A 的通道"),
        "Walkway": ("A Connector", "A 連接", "警中通往 A 包點"),
        "MidDoors": ("Mid Doors", "中門", "中路通往警中的門"),
        "Middle": ("Mid", "中路", "地圖中間"),
        "PalaceInterior": ("CT Mid", "警中", "警家這側的中路"),
    },
    "de_inferno": {
        # names from the Perfect World CS site's Inferno callout guide (csgo.com.cn, 炼狱小镇报点一览)
        "Banana": ("Banana", "香蕉道", "匪家往 B 的長道"),
        "Construction": ("Construction", "石板", "香蕉道上方的工地"),
        "Bridge": ("Bridge", "橋", "中路的橋"),
        "Apartments": ("Apartments", "A 二樓", "匪家往 A 的二樓公寓"),
        "Balcony": ("Balcony", "A 陽台", "A 包點旁的陽台"),
        "BackAlley": ("Back Alley", "後花園", "A 二樓下方的巷子"),
        "Library": ("Library", "圖書館", "A 包點警家側"),
        "Pit": ("Pit", "大坑", "A 包點旁的坑"),
        "Graveyard": ("Graveyard", "墓地", "A 包點旁的墓地"),
        "Quad": ("Quad", "三箱", "A 包點的箱子"),
        "Arch": ("Arch", "拱門", "警家往 A / 中路的拱門"),
        "Middle": ("Mid", "中路", ""),
        "TopofMid": ("Top Mid", "匪口", "匪家這側的中路"),
        "SecondMid": ("Second Mid", "中路二道", ""),
        "Boiler": ("Boiler", "鍋爐房", "匪家往 A 二樓旁的房間"),
        "Church": ("Church", "教堂", "B 包點旁"),
        "Fountain": ("Fountain", "噴泉", "B 包點的噴泉"),
        "Coffins": ("Coffins", "棺材", "B 包點的棺材"),
        "Ruins": ("Ruins", "遺跡", "B 包點旁，CT 守 B 必查的位置"),
        "Well": ("Well", "水井", "警家往 B 的水井"),
        "Kitchen": ("Kitchen", "廚房", "匪家往 A 二樓旁"),
        "CTSpawn": ("CT Spawn", "警家", "CT 出生點"),
    },
}

_overrides: dict | None = None


def _user_overrides() -> dict:
    """~/.cs2analyzer/callouts.json, read once. A value is a Chinese name or {"zh": ..., "en": ..., "hint": ...}."""
    global _overrides
    if _overrides is None:
        f = Path(os.environ.get("CS2A_HOME", Path.home() / ".cs2analyzer")) / "callouts.json"
        try:
            _overrides = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        except (OSError, ValueError):
            _overrides = {}
    return _overrides


def _entry(map_name: str | None, place: str) -> dict | None:
    base = CALLOUTS.get(map_name or "", {}).get(place) or COMMON.get(place)
    e = {"en": base[0], "zh": base[1], "hint": base[2]} if base else None
    o = (_user_overrides().get(map_name or "") or {}).get(place)
    if o:
        e = dict(e or {"en": place, "zh": place, "hint": ""})
        e.update({"zh": o} if isinstance(o, str) else {k: v for k, v in o.items() if k in ("zh", "en", "hint")})
    return e


def name(map_name: str | None, place: str | None, lang: str = "zh") -> str | None:
    """Readable callout for a place, in zh or en. Unknown places come back unchanged."""
    if not place:
        return place
    e = _entry(map_name, place)
    return (e["zh"] if lang == "zh" else e["en"]) if e else place


_PLACE_RE = re.compile(r"\[\[place:([^\]]+)\]\]")


def render_text(map_name: str | None, text: str | None, lang: str = "zh") -> str | None:
    """Resolve `[[place:RAW]]` tokens in stored insight text using current callouts."""
    if not text or "[[place:" not in text:
        return text
    return _PLACE_RE.sub(lambda m: name(map_name, m.group(1), lang) or m.group(1), text)


def set_name(map_name: str, place: str, zh: str | None) -> None:
    """Rename a place in ~/.cs2analyzer/callouts.json (an empty name removes your rename)."""
    f = Path(os.environ.get("CS2A_HOME", Path.home() / ".cs2analyzer")) / "callouts.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        data = {}
    m = data.setdefault(map_name, {})
    zh = (zh or "").strip()
    if zh:
        m[place] = zh
    else:
        m.pop(place, None)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    global _overrides
    _overrides = None


def table(map_name: str, places=()) -> dict:
    keys = set(COMMON) | set(CALLOUTS.get(map_name, {})) | set((_user_overrides().get(map_name) or {})) | set(places)
    return {p: e for p in keys if (e := _entry(map_name, p))}


MAP_LABELS = {
    "mirage": ("Mirage", "荒漠迷城"), "dust2": ("Dust II", "炙熱沙城 II"), "inferno": ("Inferno", "煉獄小鎮"),
    "nuke": ("Nuke", "核子危機"), "ancient": ("Ancient", "遠古遺跡"), "anubis": ("Anubis", "阿努比斯"),
    "overpass": ("Overpass", "死亡遊樂園"), "vertigo": ("Vertigo", "殞命大廈"), "train": ("Train", "列車停放站"),
    "cache": ("Cache", "死城之謎"), "italy": ("Italy", "義大利小鎮"), "office": ("Office", "辦公室"),
}


def map_label(map_name, lang: str = "en") -> str:
    """Display name of a map (never the raw de_ id in the Chinese UI)."""
    k = str(map_name or "").replace("de_", "").replace("cs_", "")
    lab = MAP_LABELS.get(k)
    return (lab[1] if lang == "zh" else lab[0]) if lab else k


WEAPON_LABELS = {
    "ak47": "AK-47", "m4a1_silencer": "M4A1-S", "m4a1": "M4A4", "m4a4": "M4A4", "awp": "AWP", "ssg08": "SSG 08",
    "galilar": "Galil AR", "famas": "FAMAS", "aug": "AUG", "sg556": "SG 553", "glock": "Glock-18", "usp_silencer": "USP-S",
    "hkp2000": "P2000", "deagle": "Desert Eagle", "tec9": "Tec-9", "fiveseven": "Five-SeveN", "p250": "P250", "cz75a": "CZ75",
    "elite": "Dual Berettas", "mp9": "MP9", "mac10": "MAC-10", "mp7": "MP7", "mp5sd": "MP5-SD", "ump45": "UMP-45", "p90": "P90",
    "bizon": "PP-Bizon", "nova": "Nova", "xm1014": "XM1014", "mag7": "MAG-7", "sawedoff": "Sawed-Off", "negev": "Negev",
    "m249": "M249", "revolver": "R8", "scar20": "SCAR-20", "g3sg1": "G3SG1",
}


def weapon_label(w) -> str:
    k = str(w or "").replace("weapon_", "")
    return WEAPON_LABELS.get(k, k)
