"""Write the graph as graph.bin (typed arrays, 8-byte aligned) + meta.json (manifest)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

DTYPE_NAMES = {np.int32: "int32", np.uint32: "uint32", np.float32: "float32", np.uint16: "uint16", np.uint8: "uint8"}


def write_graph(out_dir: Path, meta: dict, arrays: dict[str, np.ndarray], prefix: str = "graph",
                extra_hash: bytes = b""):
    """`extra_hash` (shelters.json の中身) も dataVersion に混ぜる。

    dataVersion はデータの内容そのものから決まるので、データが変われば必ず変わり、
    変わらなければ同じになる。画面側はこれを `?v=` に付けて読み込み、Service Worker は
    バージョン付きURLを恒久キャッシュとして扱う。これでキャッシュ名を手で上げなくても
    新しいデータが行き渡る（app/web/sw.js と app/web/ui/data.js を参照）。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    buf = bytearray()
    for name, arr in arrays.items():
        arr = np.ascontiguousarray(arr)
        dt = next((v for k, v in DTYPE_NAMES.items() if arr.dtype == np.dtype(k)), None)
        if dt is None:
            raise TypeError(f"{name}: unsupported dtype {arr.dtype}")
        while len(buf) % 8:
            buf.append(0)
        manifest[name] = {"dtype": dt, "offset": len(buf), "length": int(arr.size)}
        buf += arr.astype(arr.dtype.newbyteorder("<"), copy=False).tobytes()
    version = hashlib.sha256(bytes(buf) + extra_hash).hexdigest()[:12]
    meta = {**meta, "dataVersion": version, "arrays": manifest, "bytes": len(buf)}
    (out_dir / f"{prefix}.bin").write_bytes(bytes(buf))
    (out_dir / f"{prefix}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return meta
