"""The point data the browser explorer loads: view.json (a description) and view.bin.

view.bin holds, for `shown` points: float32 x y z (relative to `centre`), then uint8 intensity
(scaled over the 1st-99th percentile), then uint8 source (index into `labels`).
"""

import json
import os

import numpy as np

import cloudio

MAX_POINTS = 4_000_000


def spacing(xyz, sample=1_000_000):
    """Typical distance between neighbouring points (m), from how many points share a cell."""
    n = len(xyz)
    if n < 10:
        return 0.05
    if n > sample:
        xyz = xyz[np.random.default_rng(1).choice(n, sample, replace=False)]
    cell = 0.1
    for _ in range(12):
        per_cell = len(xyz) / len(cloudio.thin(xyz, cell))
        if per_cell >= 4:
            # Points on surfaces: per_cell ~ (cell / s)^2. Undo the subsampling at the end.
            return float(cell / np.sqrt(per_cell) * np.sqrt(len(xyz) / n))
        cell *= 2
    return float(cell)


def build(xyz, intensity, source, labels, max_points=MAX_POINTS):
    n = len(xyz)
    if n > max_points:
        idx = np.sort(np.random.default_rng(0).choice(n, max_points, replace=False))
        xyz, intensity, source = xyz[idx], intensity[idx], source[idx]
    lo, hi = xyz.min(0), xyz.max(0)
    centre = np.round((lo + hi) / 2, 1)
    pos = (xyz - centre).astype('<f4')
    has_intensity = bool(intensity is not None and np.any(intensity))
    if has_intensity:
        a, b = np.percentile(intensity, [1, 99])
        inten = np.clip((intensity - a) / max(b - a, 1e-9) * 255, 0, 255).astype(np.uint8)
    else:
        inten = np.zeros(len(xyz), np.uint8)
    header = {
        'total': int(n), 'shown': int(len(xyz)), 'centre': centre.tolist(),
        'min': (lo - centre).tolist(), 'max': (hi - centre).tolist(),
        'labels': list(labels), 'intensity': has_intensity, 'spacing': spacing(xyz),
    }
    return header, pos.tobytes() + inten.tobytes() + source.astype(np.uint8).tobytes()


def write(directory, xyz, intensity, source, labels):
    header, data = build(xyz, intensity, source, labels)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, 'view.bin'), 'wb') as f:
        f.write(data)
    with open(os.path.join(directory, 'view.json'), 'w') as f:
        json.dump(header, f)
    return header
