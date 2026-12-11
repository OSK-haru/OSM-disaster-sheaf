"""Unit tests for the build pipeline (no network). Run: python -m unittest build/test_build.py"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from graph_build import (FLAG_CROSSING_UNSIGNALED, FLAG_MAJOR_NO_SIDEWALK, FLAG_STAIRS,  # noqa: E402
                         build_edges, largest_component, max_grade, sample_points, walkable, way_flags)
from tiles import classify_landslide, classify_water, decode_dem_png  # noqa: E402
from writer import write_graph  # noqa: E402


def way(wid, nodes, tags):
    return {"id": wid, "nodes": nodes, "geometry": [{"lon": 140.5 + n * 1e-4, "lat": 36.4} for n in nodes], "tags": tags}


class GraphTests(unittest.TestCase):
    def test_split_at_shared_nodes(self):
        ways = [way(1, [1, 2, 3, 4], {"highway": "residential"}), way(2, [3, 5], {"highway": "footway"})]
        edges = build_edges(ways)
        self.assertEqual(sorted((e.u, e.v) for e in edges), [(1, 3), (3, 4), (3, 5)])
        self.assertEqual(len(next(e for e in edges if e.u == 1).coords), 3)  # keeps the bend at node 2

    def test_flags(self):
        self.assertTrue(way_flags({"highway": "steps"}) & FLAG_STAIRS)
        self.assertTrue(way_flags({"highway": "primary", "sidewalk": "no"}) & FLAG_MAJOR_NO_SIDEWALK)
        self.assertFalse(way_flags({"highway": "primary"}) & FLAG_MAJOR_NO_SIDEWALK)
        self.assertTrue(way_flags({"highway": "footway", "footway": "crossing", "crossing": "unmarked"}) & FLAG_CROSSING_UNSIGNALED)
        self.assertFalse(way_flags({"highway": "footway", "footway": "crossing", "crossing": "traffic_signals"}) & FLAG_CROSSING_UNSIGNALED)

    def test_walkable(self):
        self.assertFalse(walkable({"highway": "motorway"}))
        self.assertFalse(walkable({"highway": "service", "access": "private"}))
        self.assertTrue(walkable({"highway": "service", "access": "private", "foot": "yes"}))

    def test_largest_component(self):
        ways = [way(1, [1, 2, 3], {"highway": "residential"}), way(2, [10, 11], {"highway": "residential"})]
        kept = largest_component(build_edges(ways))
        self.assertEqual({e.u for e in kept} | {e.v for e in kept}, {1, 3})  # node 2 is an interior bend

    def test_grade(self):
        pts = sample_points([(140.5, 36.4), (140.5009, 36.4)], 5)  # about 80 m
        d = [p[2] for p in pts]
        h = [x * 0.05 for x in d]  # constant 5 %
        self.assertAlmostEqual(max_grade(d, h), 0.05, places=3)
        self.assertIsNone(max_grade(d, [None] * len(d)))


class TileTests(unittest.TestCase):
    def test_dem_decode(self):
        rgb = np.array([[[0, 1, 0], [255, 255, 255], [128, 0, 0]]], np.uint8)
        h = decode_dem_png(rgb)
        self.assertAlmostEqual(float(h[0, 0]), 2.56, places=4)
        self.assertAlmostEqual(float(h[0, 1]), -0.01, places=4)
        self.assertTrue(np.isnan(h[0, 2]))

    def test_water_legend(self):
        px = np.array([[[255, 216, 192, 255], [255, 145, 145, 255], [0, 0, 0, 0], [10, 200, 10, 255]]], np.uint8)
        self.assertEqual(classify_water(px).tolist(), [[2, 4, 0, 7]])

    def test_landslide(self):
        px = np.array([[[240, 220, 80, 255], [200, 40, 40, 255], [0, 0, 0, 0]]], np.uint8)
        self.assertEqual(classify_landslide(px).tolist(), [[1, 2, 0]])


class WriterTests(unittest.TestCase):
    @staticmethod
    def _minimal(edge_len=89.5):
        return {
            "nodeX": np.array([0, 10000], np.int32), "nodeY": np.array([0, 0], np.int32),
            "nodeInCity": np.array([1, 1], np.uint8),
            "edgeU": np.array([0], np.uint32), "edgeV": np.array([1], np.uint32),
            "edgeLen": np.array([edge_len], np.float32), "edgeGrade": np.array([12], np.uint8),
            "edgeFlags": np.array([1], np.uint16), "edgeWay": np.array([7], np.uint32),
            "hz_tsunami": np.array([3], np.uint8),
            "geomOff": np.array([0, 0], np.uint32), "geomX": np.zeros(0, np.int32), "geomY": np.zeros(0, np.int32),
        }

    def test_data_version_tracks_content(self):
        """dataVersion は中身だけで決まる。

        画面と Service Worker はこの値を `?v=` に使って恒久キャッシュを切り替える
        （app/web/sw.js）。同じなら2.4MBを取り直さず、変わればユーザーの操作なしに
        新しいデータが行き渡る。この対応が崩れるとどちらかが壊れる。
        """
        meta = {"nodeCount": 2, "edgeCount": 1, "origin": [140.5, 36.4], "scale": 1e7}
        with tempfile.TemporaryDirectory() as d:
            same = write_graph(Path(d) / "a", meta, self._minimal())["dataVersion"]
            again = write_graph(Path(d) / "b", meta, self._minimal())["dataVersion"]
            graph_changed = write_graph(Path(d) / "c", meta, self._minimal(edge_len=90.5))["dataVersion"]
            shelters_changed = write_graph(Path(d) / "e", meta, self._minimal(), extra_hash=b"[]")["dataVersion"]
        self.assertEqual(same, again, "同じ内容なら同じ版（無駄な再ダウンロードを防ぐ）")
        self.assertNotEqual(same, graph_changed, "graph.bin が変われば版も変わる")
        self.assertNotEqual(same, shelters_changed, "shelters.json だけ変わっても版が変わる")
        self.assertEqual(len(same), 12)

    def test_js_can_decode(self):
        app = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as d:
            meta = {"nodeCount": 2, "edgeCount": 1, "origin": [140.5, 36.4], "scale": 1e7}
            write_graph(Path(d), meta, {
                "nodeX": np.array([0, 10000], np.int32), "nodeY": np.array([0, 0], np.int32),
                "nodeInCity": np.array([1, 1], np.uint8),
                "edgeU": np.array([0], np.uint32), "edgeV": np.array([1], np.uint32),
                "edgeLen": np.array([89.5], np.float32), "edgeGrade": np.array([12], np.uint8),
                "edgeFlags": np.array([1], np.uint16), "edgeWay": np.array([7], np.uint32),
                "hz_tsunami": np.array([3], np.uint8),
                "geomOff": np.array([0, 0], np.uint32), "geomX": np.zeros(0, np.int32), "geomY": np.zeros(0, np.int32),
            })
            js = (
                "import {readFileSync} from 'fs';import {decodeGraph} from '" + (app / 'web/core/graph.js').as_uri() + "';"
                f"const m=JSON.parse(readFileSync('{d}/graph.meta.json'));const b=readFileSync('{d}/graph.bin');"
                "const ab=b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);const g=decodeGraph(m,ab);"
                "console.log(JSON.stringify([g.N,g.E,g.len[0],g.grade[0],g.flags[0],g.hz.tsunami[0],g.lon[1]]));"
            )
            out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True).stdout
            n, e, length, grade, flags, tsu, lon1 = json.loads(out)
            self.assertEqual((n, e, grade, flags, tsu), (2, 1, 12, 1, 3))
            self.assertAlmostEqual(length, 89.5, places=3)
            self.assertAlmostEqual(lon1, 140.501, places=7)


if __name__ == "__main__":
    unittest.main()


class EndToEndTests(unittest.TestCase):
    """Runs build_data.py offline on a tiny synthetic city with pre-seeded cache files."""

    def test_offline_build(self):
        import io
        from PIL import Image
        from tiles import lonlat_to_pixel
        app = Path(__file__).resolve().parent.parent
        lon0, lat0, step = 140.550, 36.390, 0.001
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cache, out = d / "cache", d / "out"
            (cache / "tiles").mkdir(parents=True)
            sq = [(lon0, lat0), (lon0 + 0.006, lat0), (lon0 + 0.006, lat0 + 0.006), (lon0, lat0 + 0.006), (lon0, lat0)]
            boundary = {"osm3s": {"timestamp_osm_base": "2026-12-01T00:00:00Z"}, "elements": [{
                "type": "relation", "id": 1, "tags": {"admin_level": "7", "name": "ひたちなか市"},
                "members": [{"type": "way", "role": "outer", "geometry": [{"lon": x, "lat": y} for x, y in sq]}]}]}
            (cache / "boundary.json").write_text(json.dumps(boundary), encoding="utf-8")
            els, nid = [], lambda i, j: 1000 + j * 10 + i
            for j in range(6):
                for i in range(6):
                    if i < 5:
                        els.append({"type": "way", "id": 10 * j + i, "nodes": [nid(i, j), nid(i + 1, j)],
                                    "geometry": [{"lon": lon0 + i * step, "lat": lat0 + j * step}, {"lon": lon0 + (i + 1) * step, "lat": lat0 + j * step}],
                                    "tags": {"highway": "steps" if i == 2 and j < 5 else "residential"}})
                    if j < 5:
                        els.append({"type": "way", "id": 500 + 10 * j + i, "nodes": [nid(i, j), nid(i, j + 1)],
                                    "geometry": [{"lon": lon0 + i * step, "lat": lat0 + j * step}, {"lon": lon0 + i * step, "lat": lat0 + (j + 1) * step}],
                                    "tags": {"highway": "footway"}})
            (cache / "ways.json").write_text(json.dumps({"osm3s": {"timestamp_osm_base": "2026-12-01T00:00:00Z"}, "elements": els}))

            def put(url, data):
                key = url.split("://", 1)[1].replace("/", "_")
                (cache / "tiles" / key).write_bytes(data)

            def png(arr):
                b = io.BytesIO(); Image.fromarray(arr).save(b, format="PNG"); return b.getvalue()

            px, py = lonlat_to_pixel(lon0, lat0, 15)
            tx, ty = int(px // 256), int(py // 256)
            # DEM: height rises 1 m per pixel column to the east (about 4 m per 4 m -> steep)
            h = (np.arange(256)[None, :].repeat(256, 0) * 100).astype(np.int64)
            dem = np.stack([(h >> 16) & 255, (h >> 8) & 255, h & 255], -1).astype(np.uint8)
            put(f"https://cyberjapandata.gsi.go.jp/xyz/dem5a_png/15/{tx}/{ty}.png", png(dem))
            tsu = np.zeros((256, 256, 4), np.uint8)
            tsu[:, 128:] = (255, 216, 192, 255)
            put(f"https://disaportaldata.gsi.go.jp/raster/04_tsunami_newlegend_data/15/{tx}/{ty}.png", png(tsu))
            sx, sy = lonlat_to_pixel(lon0, lat0, 10)
            put(f"https://cyberjapandata.gsi.go.jp/xyz/skhb05/10/{int(sx // 256)}/{int(sy // 256)}.geojson", json.dumps(
                {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon0 + 0.0051, lat0 + 0.005]},
                                                            "properties": {"name": "テスト避難所", "address": "テスト"}}]}).encode())
            _ = subprocess.run([sys.executable, str(app / "build" / "build_data.py"), "--offline", "--cache", str(cache), "--out", str(out)],
                           check=False, capture_output=True, text=True)
            proc = _
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            meta = json.loads((out / "graph.meta.json").read_text(encoding="utf-8"))
            shelters = json.loads((out / "shelters.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["nodeCount"], 36)
            self.assertEqual(meta["edgeCount"], 60)
            self.assertEqual(shelters[0]["name"], "テスト避難所")
            self.assertTrue(shelters[0]["types"]["tsunami"])
            self.assertGreaterEqual(shelters[0]["node"], 0)
            self.assertGreater(meta["hazardLayers"]["tsunami"], 0)
            js = (
                "import {readFileSync} from 'fs';import {decodeGraph} from '" + (app / 'web/core/graph.js').as_uri() + "';"
                "import {findRoutes} from '" + (app / 'web/core/route.js').as_uri() + "';"
                f"const m=JSON.parse(readFileSync('{out}/graph.meta.json'));const b=readFileSync('{out}/graph.bin');"
                f"const s=JSON.parse(readFileSync('{out}/shelters.json'));"
                "const g=decodeGraph(m,b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));"
                f"const r=findRoutes(g,s,{{lon:{lon0 + 0.005},lat:{lat0},profile:'wheelchair',disaster:'tsunami'}});"
                "console.log(JSON.stringify({len:r.routes[0].length,stairs:r.routes[0].warnings.stairs,maxGrade:Math.max(...g.grade),"
                "tsu:Object.keys(r.routes[0].warnings.hazard)}));"
            )
            res = json.loads(subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True).stdout)
            self.assertGreater(res["len"], 500)
            self.assertEqual(res["stairs"], 0)
            self.assertGreater(res["maxGrade"], 50)  # the DEM slope came through (> 5%)
            self.assertIn("tsunami", res["tsu"])
