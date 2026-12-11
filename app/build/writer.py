"""Write the graph as graph.bin (typed arrays, 8-byte aligned) + meta.json (manifest)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

DTYPE_NAMES = {np.int32: "int32", np.uint32: "uint32", np.float32: "float32", np.uint16: "uint16", np.uint8: "uint8"}


def write_graph(out_dir: Path, meta: dict, arrays: dict[str, np.ndarray], prefix: str = "graph"):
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
    meta = {**meta, "arrays": manifest, "bytes": len(buf)}
    (out_dir / f"{prefix}.bin").write_bytes(bytes(buf))
    (out_dir / f"{prefix}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return meta
