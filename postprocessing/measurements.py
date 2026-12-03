from __future__ import annotations

import math
import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.spatial.distance import pdist

from core.coordinates import voxel_to_world


LESION_COLUMNS = [
    "lesion_id", "center_i", "center_j", "center_k", "center_x_mm", "center_y_mm",
    "center_z_mm", "bbox_i", "bbox_j", "bbox_k", "voxel_count", "volume_mm3",
    "equivalent_diameter_mm", "max_diameter_mm", "mean_diameter_mm", "mean_confidence", "max_confidence",
]


def measure_components(labels, affine, probability=None) -> pd.DataFrame:
    labels = np.asarray(labels)
    spacing = np.linalg.norm(np.asarray(affine)[:3, :3], axis=0)
    voxel_volume = float(np.prod(spacing))
    records: list[dict] = []
    for lesion_id, region in enumerate(ndimage.find_objects(labels), start=1):
        if region is None:
            continue
        component = labels[region] == lesion_id
        coords = np.argwhere(component)
        coords += np.array([part.start for part in region])
        if coords.size == 0:
            continue
        center = coords.mean(axis=0)
        world = voxel_to_world(center, affine)
        low, high = coords.min(axis=0), coords.max(axis=0)
        volume = len(coords) * voxel_volume
        equivalent = 2.0 * ((3.0 * volume) / (4.0 * math.pi)) ** (1.0 / 3.0)
        max_diameter = _max_diameter(coords, affine)
        mean_diameter = ((high - low) * spacing).mean()
        confidence = np.asarray(probability)[region][component] if probability is not None else None
        records.append({
            "lesion_id": lesion_id,
            "center_i": float(center[0]), "center_j": float(center[1]), "center_k": float(center[2]),
            "center_x_mm": float(world[0]), "center_y_mm": float(world[1]), "center_z_mm": float(world[2]),
            "bbox_i": f"{low[0]}:{high[0]}", "bbox_j": f"{low[1]}:{high[1]}",
            "bbox_k": f"{low[2]}:{high[2]}", "voxel_count": int(len(coords)),
            "volume_mm3": float(volume), "equivalent_diameter_mm": float(equivalent),
            "max_diameter_mm": float(max_diameter), "mean_diameter_mm": float(mean_diameter),
            "mean_confidence": float(confidence.mean()) if confidence is not None else np.nan,
            "max_confidence": float(confidence.max()) if confidence is not None else np.nan,
        })
    return pd.DataFrame.from_records(records, columns=LESION_COLUMNS)


def lesion_bounds(lesion):
    return [tuple(map(int, interval.split(":"))) for interval in (lesion.bbox_i, lesion.bbox_j, lesion.bbox_k)]


def lesion_focus_voxel(labels, affine, lesion):
    """Find a voxel belonging to the lesion near its measured center."""
    center = np.array([lesion.center_i, lesion.center_j, lesion.center_k])
    nearest = tuple(np.rint(center).astype(int).tolist())
    if labels[nearest] == lesion.lesion_id:
        return nearest

    bounds = lesion_bounds(lesion)
    region = tuple(slice(low, high + 1) for low, high in bounds)
    coords = np.argwhere(labels[region] == lesion.lesion_id)
    if not coords.size:
        return None
    coords += [low for low, _ in bounds]
    world_offsets = (coords - center) @ np.asarray(affine)[:3, :3].T
    index = np.argmin(np.einsum("ij,ij->i", world_offsets, world_offsets))
    return tuple(coords[index].tolist())


def _max_diameter(coords, affine) -> float:
    if len(coords) <= 1:
        return 0.0
    # Exact pairwise distance is bounded for UI responsiveness; extreme bbox points remain useful.
    sample = coords if len(coords) <= 2000 else coords[np.linspace(0, len(coords) - 1, 2000, dtype=int)]
    homogeneous = np.column_stack((sample, np.ones(len(sample))))
    world = (np.asarray(affine) @ homogeneous.T).T[:, :3]
    return float(pdist(world).max())
