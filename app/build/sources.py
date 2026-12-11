"""Data sources, legends and fixed settings for the Hitachinaka build.

Check the URLs and legend colours here against the providers' current documentation before a
release: tile set names and legends occasionally change.
"""

CITY_NAME = "ひたちなか市"
CITY_CODE = "08221"  # 全国地方公共団体コード
BUFFER_M = 1500      # network and shelters are taken from the city plus this margin

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "disaster-sheaf-build/0.1 (+https://github.com/OSK-haru/OSM-disaster-sheaf)"

# 国土地理院 標高タイル (PNG). Tried in order; the first value that is not "no data" is used.
DEM_TILES = [
    ("dem5a", 15, "https://cyberjapandata.gsi.go.jp/xyz/dem5a_png/{z}/{x}/{y}.png"),
    ("dem5b", 15, "https://cyberjapandata.gsi.go.jp/xyz/dem5b_png/{z}/{x}/{y}.png"),
    ("dem10b", 14, "https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png"),
]

# ハザードマップポータルサイト (重ねるハザードマップ) open data raster tiles.
HAZARD_ZOOM = 15
HAZARD_TILES = {
    "flood": ["https://disaportaldata.gsi.go.jp/raster/01_flood_l2_shinsuishin_data/{z}/{x}/{y}.png"],
    "takashio": ["https://disaportaldata.gsi.go.jp/raster/03_hightide_l2_shinsuishin_data/{z}/{x}/{y}.png"],
    "tsunami": ["https://disaportaldata.gsi.go.jp/raster/04_tsunami_newlegend_data/{z}/{x}/{y}.png"],
    "landslide": [
        "https://disaportaldata.gsi.go.jp/raster/05_dosekiryukeikaikuiki/{z}/{x}/{y}.png",
        "https://disaportaldata.gsi.go.jp/raster/05_kyukeishakeikaikuiki/{z}/{x}/{y}.png",
        "https://disaportaldata.gsi.go.jp/raster/05_jisuberikeikaikuiki/{z}/{x}/{y}.png",
    ],
}

# Inundation-depth legend (new legend, shared by flood / storm surge / tsunami tiles) mapped to
# the app's depth classes: 1 <0.5m, 2 0.5-3m, 3 3-5m, 4 5-10m, 5 10-20m, 6 >=20m.
# Colours that match nothing within WATER_TOLERANCE become class 7 (present, depth unknown).
WATER_LEGEND = [
    ((255, 255, 179), 1),  # 0.3m未満 (tsunami)
    ((247, 245, 169), 1),  # 0.5m未満 / 0.3-0.5m
    ((248, 225, 166), 2),  # 0.5-1.0m (tsunami)
    ((255, 216, 192), 2),  # 0.5-3.0m / 1.0-3.0m
    ((255, 183, 183), 3),  # 3.0-5.0m
    ((255, 145, 145), 4),  # 5.0-10.0m
    ((242, 133, 201), 5),  # 10.0-20.0m
    ((220, 122, 220), 6),  # 20.0m以上
]
WATER_TOLERANCE = 30

# 指定緊急避難場所 (国土地理院 vector tiles, GeoJSON), one tile set per hazard designation.
SHELTER_ZOOM = 10
SHELTER_TILES = {
    "flood": "https://cyberjapandata.gsi.go.jp/xyz/skhb01/{z}/{x}/{y}.geojson",
    "landslide": "https://cyberjapandata.gsi.go.jp/xyz/skhb02/{z}/{x}/{y}.geojson",
    "takashio": "https://cyberjapandata.gsi.go.jp/xyz/skhb03/{z}/{x}/{y}.geojson",
    "earthquake": "https://cyberjapandata.gsi.go.jp/xyz/skhb04/{z}/{x}/{y}.geojson",
    "tsunami": "https://cyberjapandata.gsi.go.jp/xyz/skhb05/{z}/{x}/{y}.geojson",
}

# Column names in the 指定緊急避難場所 CSV (国土地理院 / 市のオープンデータ) for --shelters-csv.
CSV_COLUMNS = {
    "name": ["施設・場所名", "名称", "name"],
    "address": ["住所", "所在地", "address"],
    "lat": ["緯度", "lat", "latitude"],
    "lon": ["経度", "lon", "lng", "longitude"],
    "flood": ["洪水"],
    "landslide": ["崖崩れ、土石流及び地滑り", "土砂災害"],
    "takashio": ["高潮"],
    "earthquake": ["地震"],
    "tsunami": ["津波"],
}

ATTRIBUTION = [
    {"name": "道路・歩行者ネットワーク", "source": "© OpenStreetMap contributors", "license": "ODbL 1.0",
     "url": "https://www.openstreetmap.org/copyright"},
    {"name": "標高（勾配の計算）", "source": "国土地理院 標高タイル", "license": "国土地理院コンテンツ利用規約（出典の明示）",
     "url": "https://maps.gsi.go.jp/development/ichiran.html"},
    {"name": "浸水想定・土砂災害警戒区域", "source": "ハザードマップポータルサイト（国土交通省）重ねるハザードマップ オープンデータ",
     "license": "各データの利用規約に従う", "url": "https://disaportal.gsi.go.jp/hazardmapportal/hazardmap/copyright/opendata.html"},
    {"name": "指定緊急避難場所", "source": "国土地理院 指定緊急避難場所データ（市町村の公表情報に基づく）",
     "license": "国土地理院コンテンツ利用規約（出典の明示）", "url": "https://hinanmap.gsi.go.jp/"},
]
