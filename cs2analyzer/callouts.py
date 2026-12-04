"""Readable callouts for the map's built-in place names.

Demos only carry the map's own nav-mesh place names (for example `Ruins`, `LongA`, `PalaceInterior`). Players know
places by community callouts instead, so each place name maps to (English callout, Chinese callout, short hint).

The Chinese names follow what Perfect World (完美世界) players use: the Perfect World CS site's map guides
(csgo.com.cn), 17173's 報點教學 and the lineup site cs2ai.cn. They are written in traditional characters.
Unknown places fall back to the raw name, so new maps still work.

You can rename any place yourself in `~/.cs2analyzer/callouts.json`:

    {"de_ancient": {"House": "A 區房子"}, "de_mirage": {"Stairs": {"zh": "跳台", "en": "Stairs"}}}
"""
from __future__ import annotations

import json
import os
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
        "Jungle": ("Jungle", "Jungle", "跳台旁、警亭一帶"),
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
        "Mini": ("Mini", "Mini", "外場警家側的小角落"),
        "Tunnels": ("Tunnels", "地道", "外場旁的地道"),
        "Admin": ("Admin", "管理室", "警家往 B 斜坡的房間"),
        "Catwalk": ("Catwalk", "走道", "A 包點上方警家側"),
        "Observation": ("Observation", "觀察室", "警家側、A 包點附近"),
        "LockerRoom": ("Locker Room", "更衣室", "警家往 A 包點的房間"),
    },
    "de_ancient": {
        # names from cs2ai.cn's Ancient lineups (匪家 / 遺跡 / 甜甜圈 / A 廳 / B 長 / B 斜 / 黑屋)
        "Ruins": ("Ruins", "遺跡", "匪家右側、往 B 長的廢墟"),
        "TSideLower": ("B Lane", "B 長", "遺跡往 B 斜的長道"),
        "Ramp": ("B Ramp", "B 斜", "B 長上 B 包點的斜坡"),
        "SideEntrance": ("Cave", "黑屋", "中路通 B 包點的暗房（B 包黑屋口）"),
        "Alley": ("B Doors (CT)", "B 門", "警家往 B 包點"),
        "Middle": ("Mid", "中路", ""),
        "TSideUpper": ("T Mid", "匪中", "匪家往中路的上層"),
        "TopofMid": ("CT Mid", "警中", "警家這側的中路"),
        "SideHall": ("Donut", "甜甜圈", "中路通 A 包點的側廳"),
        "MainHall": ("A Main", "A 廳", "匪家往 A 包點的主道"),
        "Outside": ("Outside A Main", "A 廳外", "匪家到 A 廳之間"),
        "House": ("House", "A 區房子", "警家旁、A 包點附近的屋子"),
        "Water": ("Water", "水區", "匪家旁的水道"),
        "Tunnel": ("T Tunnel", "匪口", "匪家出口的地道"),
    },
    "de_inferno": {
        "Banana": ("Banana", "香蕉道", "匪家往 B 的長道"),
        "Construction": ("Construction", "石板", "香蕉道上方的工地"),
        "Bridge": ("Bridge", "橋", "中路的橋"),
        "Apartments": ("Apartments", "A 二樓", "匪家往 A 的二樓公寓"),
        "Balcony": ("Balcony", "陽台", "A 二樓出口的陽台"),
        "BackAlley": ("Back Alley", "後花園", "A 二樓下方的巷子"),
        "Library": ("Library", "書房", "A 包點警家側"),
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


def table(map_name: str, places=()) -> dict:
    keys = set(COMMON) | set(CALLOUTS.get(map_name, {})) | set((_user_overrides().get(map_name) or {})) | set(places)
    return {p: e for p in keys if (e := _entry(map_name, p))}
