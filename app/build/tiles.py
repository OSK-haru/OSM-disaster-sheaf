"""Web-mercator tile helpers, a polite cached tile fetcher, and raster decoders."""
from __future__ import annotations

import io
import math
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image

from sources import USER_AGENT, WATER_LEGEND, WATER_TOLERANCE


def lonlat_to_pixel(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n * 256
    lat_r = math.radians(lat)
    y = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n * 256
    return x, y


def tiles_for_bbox(w: float, s: float, e: float, n: float, z: int):
    x0, y0 = lonlat_to_pixel(w, n, z)
    x1, y1 = lonlat_to_pixel(e, s, z)
    for tx in range(int(x0 // 256), int(x1 // 256) + 1):
        for ty in range(int(y0 // 256), int(y1 // 256) + 1):
            yield tx, ty


def decode_dem_png(rgb: np.ndarray) -> np.ndarray:
    """国土地理院 標高PNG: x = R*2^16 + G*2^8 + B; h = 0.01x (x < 2^23), 0.01(x - 2^24) (x > 2^23), NaN at 2^23."""
    r = rgb[..., 0].astype(np.int64)
    g = rgb[..., 1].astype(np.int64)
    b = rgb[..., 2].astype(np.int64)
    x = (r << 16) + (g << 8) + b
    h = np.where(x < 2 ** 23, x * 0.01, (x - 2 ** 24) * 0.01).astype(np.float32)
    h[x == 2 ** 23] = np.nan
    return h


_LEGEND_RGB = np.array([c for c, _ in WATER_LEGEND], dtype=np.int32)
_LEGEND_CLS = np.array([k for _, k in WATER_LEGEND], dtype=np.uint8)


def classify_water(rgba: np.ndarray) -> np.ndarray:
    """Map inundation-depth tile pixels to depth classes (0 none, 1-6 depth bins, 7 unknown colour)."""
    rgb = rgba[..., :3].astype(np.int32)
    alpha = rgba[..., 3] if rgba.shape[-1] == 4 else np.full(rgba.shape[:2], 255)
    d = np.linalg.norm(rgb[..., None, :] - _LEGEND_RGB[None, None, :, :], axis=-1)
    idx = d.argmin(axis=-1)
    cls = np.where(d.min(axis=-1) <= WATER_TOLERANCE, _LEGEND_CLS[idx], 7).astype(np.uint8)
    cls[alpha < 128] = 0
    return cls


def classify_landslide(rgba: np.ndarray) -> np.ndarray:
    """1 = 警戒区域 (any opaque colour), 2 = 特別警戒区域 (red-dominant)."""
    r, g, b = (rgba[..., i].astype(np.int32) for i in range(3))
    alpha = rgba[..., 3] if rgba.shape[-1] == 4 else np.full(rgba.shape[:2], 255)
    cls = np.where(alpha >= 128, 1, 0).astype(np.uint8)
    red = (r > 180) & (g < 120) & (b < 120)
    cls[(alpha >= 128) & red] = 2
    return cls


class TileFetcher:
    """Fetch tiles once, keep them on disk, and pause between network requests."""

    def __init__(self, cache_dir: Path, delay: float = 0.05, offline: bool = False):
        self.cache_dir = cache_dir
        self.offline = offline
        self.delay = delay
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.stats = {"fetched": 0, "cached": 0, "missing": 0}

    def get(self, url: str) -> bytes | None:
        key = url.split("://", 1)[1].replace("/", "_")
        path = self.cache_dir / key
        miss = path.with_suffix(path.suffix + ".404")
        if path.exists():
            self.stats["cached"] += 1
            return path.read_bytes()
        if miss.exists() or self.offline:
            self.stats["missing"] += 1
            return None
        for attempt in range(4):
            try:
                r = self.session.get(url, timeout=60)
            except requests.RequestException:
                time.sleep(2 ** attempt)
                continue
            time.sleep(self.delay)
            if r.status_code == 404:
                miss.parent.mkdir(parents=True, exist_ok=True)
                miss.touch()
                self.stats["missing"] += 1
                return None
            if r.status_code == 200:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(r.content)
                self.stats["fetched"] += 1
                return r.content
            time.sleep(2 ** attempt)
        raise RuntimeError(f"failed to fetch {url}")


class RasterLayer:
    """Sample a tiled raster (decoded per tile) at lon/lat points."""

    def __init__(self, fetcher: TileFetcher, url_template: str, z: int, decode):
        self.fetcher, self.url, self.z, self.decode = fetcher, url_template, z, decode
        self.tiles: dict[tuple[int, int], np.ndarray | None] = {}
        self.nonempty = 0

    def tile(self, tx: int, ty: int):
        k = (tx, ty)
        if k not in self.tiles:
            data = self.fetcher.get(self.url.format(z=self.z, x=tx, y=ty))
            arr = None
            if data is not None:
                img = Image.open(io.BytesIO(data)).convert("RGBA")
                arr = self.decode(np.asarray(img))
                self.nonempty += 1
            self.tiles[k] = arr
        return self.tiles[k]

    def sample(self, lon: float, lat: float):
        px, py = lonlat_to_pixel(lon, lat, self.z)
        t = self.tile(int(px // 256), int(py // 256))
        if t is None:
            return None
        return t[min(255, int(py % 256)), min(255, int(px % 256))]


def dem_decode(rgba: np.ndarray) -> np.ndarray:
    return decode_dem_png(rgba[..., :3])
