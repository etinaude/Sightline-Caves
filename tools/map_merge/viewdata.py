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


def scale_intensity(values, reference):
    """values as uint8, 0-255 over the 1st-99th percentile of reference (all zeros if none)."""
    if values is None or reference is None or not np.any(reference):
        return np.zeros(0 if values is None else len(values), np.uint8)
    a, b = np.percentile(reference, [1, 99])
    return np.clip((values - a) / max(b - a, 1e-9) * 255, 0, 255).astype(np.uint8)


def build(xyz, intensity, source, labels, max_points=MAX_POINTS, centre=None):
    """centre: keep an earlier view's, so the camera stays put when the map is trimmed."""
    n = len(xyz)
    if intensity is None:
        intensity = np.zeros(n, np.float32)
    if source is None:
        source = np.zeros(n, np.uint8)
    if n > max_points:
        idx = np.sort(np.random.default_rng(0).choice(n, max_points, replace=False))
        xyz, intensity, source = xyz[idx], intensity[idx], source[idx]
    lo, hi = xyz.min(0), xyz.max(0)
    centre = np.round((lo + hi) / 2, 1) if centre is None else np.asarray(centre, np.float64)
    pos = (xyz - centre).astype('<f4')
    has_intensity = bool(np.any(intensity))
    inten = scale_intensity(intensity, intensity)
    header = {
        'total': int(n), 'shown': int(len(xyz)), 'centre': centre.tolist(),
        'min': (lo - centre).tolist(), 'max': (hi - centre).tolist(),
        'labels': list(labels), 'intensity': has_intensity, 'spacing': spacing(xyz),
    }
    return header, pos.tobytes() + inten.tobytes() + source.astype(np.uint8).tobytes()


def write(directory, xyz, intensity, source, labels, centre=None):
    header, data = build(xyz, intensity, source, labels, centre=centre)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, 'view.bin'), 'wb') as f:
        f.write(data)
    with open(os.path.join(directory, 'view.json'), 'w') as f:
        json.dump(header, f)
    return header
