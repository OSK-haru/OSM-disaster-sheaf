"""Write a small synthetic dataset for trying the UI without downloading real data.

THIS IS NOT REAL HITACHINAKA DATA. The roads, hazards and shelters are invented; the app shows a
banner saying so. Usage: python build/make_demo.py  (writes web/data-demo/)
"""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from graph_build import FLAG_CROSSING_UNSIGNALED, FLAG_FOOTWAY, FLAG_MAJOR_NO_SIDEWALK, FLAG_MAJOR_ROAD, FLAG_STAIRS  # noqa: E402
from writer import write_graph  # noqa: E402

APP = Path(__file__).resolve().parent.parent
LON0, LAT0 = 140.50, 36.37
W, H, STEP = 60, 50, 90.0
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110950.0


def main(out=APP / "web" / "data-demo"):
    rnd = random.Random(7)
    xs, ys = [], []
    for j in range(H):
        for i in range(W):
            xs.append(i * STEP + rnd.uniform(-15, 15))
            ys.append(j * STEP + rnd.uniform(-15, 15))
    nid = lambda i, j: j * W + i  # noqa: E731
    U, V, L, G, F, WAY, TS, FL, LS = [], [], [], [], [], [], [], [], []

    def elev(x, y):  # a terrace rising inland (west) with a steep scarp at x ~ 1800 m
        return 3 + 25 / (1 + math.exp((x - 1800) / 60)) + 0.002 * y

    for j in range(H):
        for i in range(W):
            for di, dj in ((1, 0), (0, 1)):
                a, b = nid(i, j), (nid(i + di, j + dj) if i + di < W and j + dj < H else None)
                if b is None or rnd.random() < 0.06:
                    continue
                x1, y1, x2, y2 = xs[a], ys[a], xs[b], ys[b]
                d = math.hypot(x2 - x1, y2 - y1)
                grade = abs(elev(x2, y2) - elev(x1, y1)) / d
                f = 0
                mx = (x1 + x2) / 2
                if 1700 < mx < 1900 and di == 1 and j % 4 != 0:
                    f |= FLAG_STAIRS | FLAG_FOOTWAY  # stairs up the scarp; every 4th row has a sloped road
                if j == 25:
                    f |= FLAG_MAJOR_ROAD | (FLAG_MAJOR_NO_SIDEWALK if i % 3 else 0)
                if j == 25 and di == 0 and i % 6 == 0:
                    f |= FLAG_CROSSING_UNSIGNALED
                U.append(a); V.append(b); L.append(d); G.append(min(255, round(grade * 1000)))
                F.append(f); WAY.append(10000 + j * 2 + di if di else 20000 + i)
                # tsunami: low coastal strip in the east; flood: a river band in the south
                depth_t = max(0.0, (mx - 3600) / 400)
                TS.append(0 if depth_t <= 0 else (1 if depth_t < 0.5 else 2 if depth_t < 3 else 3))
                my = (y1 + y2) / 2
                FL.append(2 if abs(my - 600) < 180 and mx > 1900 else (1 if abs(my - 600) < 300 and mx > 1900 else 0))
                LS.append(1 if 1650 < mx < 1950 else 0)
    E, N = len(U), W * H
    meta = {
        "version": 1, "city": "デモ市（架空）", "cityCode": "00000", "demo": True, "builtAt": "demo",
        "osmBase": None, "nodeCount": N, "edgeCount": E, "origin": [LON0, LAT0], "scale": 1e7,
        "bbox": [LON0, LAT0, LON0 + W * STEP / KX, LAT0 + H * STEP / KY],
        "boundary": None, "hazardLayers": {}, "unknownSlopeEdges": 0,
        "sources": [{"name": "デモ用の架空データ", "source": "make_demo.py", "license": "-", "url": ""}],
    }
    lon = lambda x: LON0 + x / KX  # noqa: E731
    lat = lambda y: LAT0 + y / KY  # noqa: E731
    arrays = {
        "nodeX": np.array([round((lon(x) - LON0) * 1e7) for x in xs], np.int32),
        "nodeY": np.array([round((lat(y) - LAT0) * 1e7) for y in ys], np.int32),
        "nodeInCity": np.ones(N, np.uint8),
        "edgeU": np.array(U, np.uint32), "edgeV": np.array(V, np.uint32), "edgeLen": np.array(L, np.float32),
        "edgeGrade": np.array(G, np.uint8), "edgeFlags": np.array(F, np.uint16), "edgeWay": np.array(WAY, np.uint32),
        "hz_tsunami": np.array(TS, np.uint8), "hz_flood": np.array(FL, np.uint8),
        "hz_takashio": np.zeros(E, np.uint8), "hz_landslide": np.array(LS, np.uint8),
        "geomOff": np.zeros(E + 1, np.uint32), "geomX": np.zeros(0, np.int32), "geomY": np.zeros(0, np.int32),
    }
    write_graph(out, meta, arrays)
    every = {"tsunami": True, "flood": True, "takashio": True, "landslide": True, "earthquake": True}
    spots = [(8, 10, "第一小学校（架空）", every), (10, 40, "台地公園（架空）", every),
             (30, 30, "中央体育館（架空）", {**every, "tsunami": False}), (45, 12, "東中学校（架空）", {**every, "tsunami": False}),
             (52, 44, "海浜センター（架空）", {"earthquake": True}), (25, 6, "南公民館（架空）", {**every, "flood": False})]
    shelters = []
    for k, (i, j, name, types) in enumerate(spots):
        n = nid(i, j)
        shelters.append({"id": f"d{k}", "name": name, "address": "デモ", "lon": round(lon(xs[n]) + 0.0002, 7), "lat": round(lat(ys[n]), 7),
                         "node": n, "snapDist": round(0.0002 * KX, 1), "types": types, "inCity": True,
                         "hazardAt": {"flood": 2 if name.startswith("南") else 0}})
    (out / "shelters.json").write_text(json.dumps(shelters, ensure_ascii=False), encoding="utf-8")
    print(f"demo: {N} nodes, {E} edges -> {out}")


if __name__ == "__main__":
    main()
