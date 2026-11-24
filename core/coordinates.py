from __future__ import annotations

import numpy as np


def voxel_to_world(voxel_ijk, affine) -> np.ndarray:
    voxel = np.asarray(voxel_ijk, dtype=float)
    matrix = np.asarray(affine, dtype=float)
    if voxel.shape[-1] != 3 or matrix.shape != (4, 4):
        raise ValueError("Voxel must have three coordinates and affine must be a 4x4 matrix.")
    return (matrix @ np.append(voxel, 1.0))[:3]


def world_to_voxel(world_xyz, affine) -> np.ndarray:
    world = np.asarray(world_xyz, dtype=float)
    matrix = np.asarray(affine, dtype=float)
    if world.shape[-1] != 3 or matrix.shape != (4, 4):
        raise ValueError("World coordinate must have three values and affine must be a 4x4 matrix.")
    return (np.linalg.inv(matrix) @ np.append(world, 1.0))[:3]


def spacing_from_affine(affine) -> tuple[float, float, float]:
    matrix = np.asarray(affine, dtype=float)
    spacing = np.linalg.norm(matrix[:3, :3], axis=0)
    if np.any(spacing <= 0) or not np.all(np.isfinite(spacing)):
        raise ValueError("Affine contains invalid voxel spacing.")
    return tuple(float(value) for value in spacing)


def geometry_matches(shape_a, affine_a, shape_b, affine_b, atol=1e-5) -> bool:
    return tuple(shape_a) == tuple(shape_b) and np.allclose(affine_a, affine_b, atol=atol)
