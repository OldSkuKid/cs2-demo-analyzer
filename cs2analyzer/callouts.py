"""Readable callouts for the map's built-in place names.

Demos only carry the map's own nav-mesh place names (for example `Ruins`, `LongA`, `UnderA`). Players know places by
community callouts instead, so each place name maps to (English callout, Chinese callout, short Chinese hint).
Unknown places fall back to the raw name, so new maps still work.
"""
from __future__ import annotations

# place -> (en, zh, zh hint where it is)
COMMON = {
    "TSpawn": ("T Spawn", "T 出生點", ""),
    "CTSpawn": ("CT Spawn", "CT 出生點", ""),
    "BombsiteA": ("A Site", "A 點", ""),
    "BombsiteB": ("B Site", "B 點", ""),
}

CALLOUTS: dict[str, dict[str, tuple[str, str, str]]] = {
    "de_dust2": {
        "LongDoors": ("Long Doors", "A 大門", "T 往 A 大的雙門"),
        "OutsideLong": ("Outside Long", "A 大門外", "T 方到 A 大門之前的一段"),
        "LongA": ("Long A", "A 大", "A 大道"),
        "Pit": ("Pit", "A 大坑", "A 大盡頭的坑"),
        "Side": ("Side Pit", "A 大坑側", "A 大門內、坑旁的一側"),
        "ARamp": ("A Ramp", "A 坡", "A 大上 A 點的坡"),
        "ExtendedA": ("A Cross / CT side", "A 點 CT 側", "A 點靠 CT 出生的一側"),
        "UnderA": ("Under A", "A 點下方", "A 點下方、CT 往 A 的通道"),
        "ShortStairs": ("Short Stairs", "A 小樓梯", "A 小上 A 點的樓梯"),
        "Catwalk": ("Short / Catwalk", "A 小", "中路上 A 小的走道"),
        "Middle": ("Mid", "中路", ""),
        "TopofMid": ("Top Mid", "T 中", "T 方中路入口"),
        "MidDoors": ("Mid Doors", "中門", "中路通 CT 的門"),
        "LowerTunnel": ("Lower Tunnels", "下洞", "中路通 B 洞的下層"),
        "UpperTunnel": ("Upper Tunnels", "B 洞（上洞）", "B 洞內，出口通 B 點"),
        "TunnelStairs": ("Tunnel Stairs", "洞內樓梯", "上洞和下洞之間的樓梯"),
        "OutsideTunnel": ("Outside Tunnels", "B 洞外", "T 方進 B 洞之前"),
        "TRamp": ("T Ramp", "T 坡", "T 出生往 B 洞的坡"),
        "BDoors": ("B Doors", "B 門", "CT 往 B 點的門"),
        "Hole": ("B Window", "B 窗", "B 點後方的窗"),
    },
    "de_mirage": {
        "TopofMid": ("Top Mid", "T 中", "T 方中路入口"),
        "Middle": ("Mid", "中路", ""),
        "Catwalk": ("Short", "B 小", "中路上往 B 的短道（Short）"),
        "Ladder": ("Ladder Room", "梯子房", "中路梯子房"),
        "Underpass": ("Underpass", "下水道", "中路下方通 B 的地道"),
        "Connector": ("Connector", "連接", "中路與 A 點之間的連接道"),
        "SnipersNest": ("Window", "狙擊窗", "中路 CT 方的窗"),
        "Jungle": ("Jungle", "叢林", "A 點旁 CT 側"),
        "Stairs": ("Stairs", "A 樓梯", "連接到 A 點的樓梯"),
        "TRamp": ("A Ramp", "A 大坡", "T 往 A 點的坡"),
        "PalaceInterior": ("Palace", "宮殿", "T 往 A 的二樓"),
        "PalaceAlley": ("Palace Alley", "宮殿外巷", "T 出生到宮殿之間"),
        "Scaffolding": ("Scaffolding", "A 點鷹架", "宮殿出口下的鷹架"),
        "SideAlley": ("B Alley", "B 巷", "T 出生往 B 公寓的巷子"),
        "House": ("T Apartments", "T 公寓", "T 方往 B 公寓的房子"),
        "BackAlley": ("Back Alley", "後巷", "T 方通 B 公寓的後巷"),
        "Apartments": ("B Apartments", "B 公寓", "B 點旁的二樓公寓"),
        "Truck": ("Van / B Site corner", "B 點車位", "B 點的廂型車一帶"),
        "Shop": ("Market", "B 商店", "CT 往 B 的商店"),
    },
    "de_nuke": {
        "Outside": ("Outside", "外場", "地圖外面的空地"),
        "Lobby": ("Lobby", "大廳", "T 方進內場的大廳"),
        "Squeaky": ("Squeaky", "吱吱門", "大廳通 A 點的鐵門"),
        "Hut": ("Hut", "小屋", "大廳通 A 點的小屋"),
        "HutRoof": ("Hut Roof", "小屋頂", "A 點的小屋屋頂"),
        "Heaven": ("Heaven", "天堂", "A 點上方 CT 的平台"),
        "Hell": ("Hell", "地獄", "天堂下方 A 點角落"),
        "Rafters": ("Rafters", "鐵架", "A 點上方鐵架"),
        "Crane": ("Crane", "吊車", "A 點的吊車一帶"),
        "Trophy": ("Trophy Room", "獎盃室", "大廳旁"),
        "Vending": ("Vending", "販賣機", "大廳通 Ramp 的轉角"),
        "Ramp": ("Ramp", "Ramp 坡", "大廳往 B 點的坡"),
        "Control": ("Control Room", "控制室", "Ramp 坡底旁"),
        "Admin": ("Admin", "管理室", "CT 往 Ramp 的房間"),
        "Decon": ("Decon", "消毒室", "B 點旁"),
        "Vents": ("Vents", "通風管", "A 點通 B 點的管道"),
        "Secret": ("Secret", "密道", "外場通 B 點的路"),
        "Silo": ("Silo", "筒倉", "外場 T 方的筒倉"),
        "Roof": ("Roof", "屋頂", "外場上方的屋頂"),
        "Mini": ("Mini", "Mini", "外場 CT 側的小角落"),
        "Garage": ("Garage", "車庫", "外場 CT 側"),
        "Tunnels": ("Tunnels", "地道", "外場旁的地道"),
        "Catwalk": ("Catwalk", "走道", "A 點上方 CT 側的走道"),
        "Observation": ("Observation", "觀察室", "CT 方、A 點附近"),
        "LockerRoom": ("Locker Room", "更衣室", "CT 出生往 A 點的房間"),
    },
    "de_ancient": {
        "Ruins": ("T Ruins (to B Ramp)", "T 方廢墟", "T 出生右側，往 B 坡的路上"),
        "Water": ("Water", "水區", "T 出生旁的水區"),
        "Tunnel": ("T Tunnel", "T 方地道", "T 出生旁的地道"),
        "TSideLower": ("T Lower", "T 方下層", "往 B 坡的下層"),
        "TSideUpper": ("T Upper", "T 方上層", "往中路的上層"),
        "Ramp": ("B Ramp", "B 坡", "T 往 B 點的坡"),
        "SideEntrance": ("B Side Entrance", "B 側入口", "中路通 B 點的側入口"),
        "Alley": ("B Alley (CT)", "B 點 CT 巷", "CT 往 B 點的巷子"),
        "Middle": ("Mid", "中路", ""),
        "TopofMid": ("Top Mid (CT)", "CT 中", "CT 方中路"),
        "House": ("House", "房子", "CT 方 A 點旁的屋子"),
        "Outside": ("A Main outside", "A 大外", "T 往 A 大道的室外段"),
        "MainHall": ("A Main", "A 大道", "T 往 A 點的主道"),
        "SideHall": ("Donut", "甜甜圈", "中路通 A 點的側廳"),
    },
}


def name(map_name: str | None, place: str | None, lang: str = "zh") -> str | None:
    """Readable callout for a place, in zh or en. Unknown places come back unchanged."""
    if not place:
        return place
    c = CALLOUTS.get(map_name or "", {}).get(place) or COMMON.get(place)
    if not c:
        return place
    return c[1] if lang == "zh" else c[0]


def table(map_name: str) -> dict:
    out = {}
    for place, (en, zh, hint) in {**COMMON, **CALLOUTS.get(map_name, {})}.items():
        out[place] = {"en": en, "zh": zh, "hint": hint}
    return out
