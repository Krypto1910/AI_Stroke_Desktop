from __future__ import annotations

from itertools import product

import numpy as np
from scipy import ndimage


def connected_components(mask, spacing=(1.0, 1.0, 1.0), min_volume_mm3=0.0,
                         min_voxels=1, connectivity=3, *, max_volume_mm3=None):
    binary = np.asarray(mask, dtype=bool)
    structure = ndimage.generate_binary_structure(3, connectivity)
    labels, count = ndimage.label(binary, structure=structure)
    voxel_volume = float(np.prod(spacing))
    by_volume = int(np.ceil(float(min_volume_mm3) / voxel_volume)) if min_volume_mm3 else 1
    minimum_voxels = max(int(min_voxels), by_volume, 1)
    flat = labels.reshape(-1)
    block_size = 1_000_000
    counts = np.zeros(count + 1, dtype=np.int64)
    for start in range(0, flat.size, block_size):
        counts += np.bincount(flat[start:start + block_size], minlength=count + 1)
    keep = counts >= minimum_voxels
    if max_volume_mm3 is not None:
        keep &= counts * voxel_volume <= max_volume_mm3
    keep[0] = False
    mapping = np.cumsum(keep, dtype=np.int32)
    mapping[~keep] = 0
    for start in range(0, flat.size, block_size):
        flat[start:start + block_size] = mapping[flat[start:start + block_size]]
    return labels, int(keep.sum())


def postprocess_mask(mask, spacing=(1.0, 1.0, 1.0), closing_kernel=(1, 1, 1),
                     min_volume_mm3=0.0, min_voxels=1, connectivity=3, *, max_volume_mm3=None):
    """Apply evaluation-time 3D closing, then filter connected components."""
    kernel = tuple(int(value) for value in closing_kernel)
    if len(kernel) != 3 or any(value < 1 for value in kernel):
        raise ValueError("closing_kernel must contain three positive integers.")
    binary = np.asarray(mask, dtype=bool)
    if binary.ndim != 3:
        raise ValueError("Postprocessing requires a 3D mask.")
    foreground = np.count_nonzero(binary)
    if not foreground:
        return np.zeros(binary.shape, dtype=np.int32), 0
    if kernel != (1, 1, 1):
        if binary.size >= 64**3 and foreground < binary.size // 32:
            binary = _close_sparse(binary, kernel)
        else:
            binary = _close(binary, kernel)
    return connected_components(
        binary, spacing, min_volume_mm3=min_volume_mm3, min_voxels=min_voxels,
        connectivity=connectivity, max_volume_mm3=max_volume_mm3,
    )


def _close(binary, kernel):
    # Dilation uses zero padding. Erosion ignores values outside the image.
    expanded = ndimage.maximum_filter(binary, size=kernel, mode="constant", cval=0)
    return ndimage.minimum_filter(expanded, size=kernel, mode="constant", cval=1)


def _close_sparse(binary, kernel):
    result = np.zeros(binary.shape, dtype=bool)
    tile_size = 64
    # The two filters can each read floor(kernel / 2) voxels outside a tile.
    halo = tuple(2 * (size // 2) for size in kernel)
    for starts in product(*(range(0, size, tile_size) for size in binary.shape)):
        ends = tuple(min(start + tile_size, size) for start, size in zip(starts, binary.shape))
        outer_starts = tuple(max(start - margin, 0) for start, margin in zip(starts, halo))
        outer_ends = tuple(min(end + margin, size) for end, margin, size in zip(ends, halo, binary.shape))
        outer = tuple(slice(lo, hi) for lo, hi in zip(outer_starts, outer_ends))
        neighborhood = binary[outer]
        rows = np.flatnonzero(neighborhood.any(axis=(1, 2)))
        if not rows.size:
            continue
        occupied = (rows, np.flatnonzero(neighborhood.any(axis=(0, 2))),
                    np.flatnonzero(neighborhood.any(axis=(0, 1))))
        # Trim background outside the dependency radius of either filter.
        lo = tuple(max(origin, origin + int(indices[0]) - margin)
                   for origin, indices, margin in zip(outer_starts, occupied, halo))
        hi = tuple(min(end, origin + int(indices[-1]) + margin + 1)
                   for end, origin, indices, margin in zip(outer_ends, outer_starts, occupied, halo))
        begins = tuple(max(start, low) for start, low in zip(starts, lo))
        stops = tuple(min(end, high) for end, high in zip(ends, hi))
        if any(begin >= stop for begin, stop in zip(begins, stops)):
            continue
        cropped = tuple(slice(low, high) for low, high in zip(lo, hi))
        inner = tuple(slice(begin - low, stop - low)
                      for begin, stop, low in zip(begins, stops, lo))
        tile = tuple(slice(begin, stop) for begin, stop in zip(begins, stops))
        result[tile] = _close(binary[cropped], kernel)[inner]
    return result
