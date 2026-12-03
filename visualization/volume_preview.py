from __future__ import annotations

from gzip import GzipFile
from io import BytesIO
from math import prod

import numpy as np

from core.nifti_io import NiftiVolume
from visualization.slices import window_image


MAX_PREVIEW_EDGE = 384
MAX_PREVIEW_VOXELS = 32 * 1024**2
_MASK_SLAB_VOXELS = 4 * 1024**2


def _preview_shape(source_shape: tuple[int, int, int]) -> tuple[int, int, int]:
    scale = min(1.0, MAX_PREVIEW_EDGE / max(source_shape),
                (MAX_PREVIEW_VOXELS / prod(source_shape)) ** (1 / 3))
    return tuple(max(1, int(size * scale)) for size in source_shape)


def pack_volume_preview(
    volume: NiftiVolume, level: float, width: float,
) -> tuple[bytes, tuple[int, int, int], np.ndarray]:
    """Pack little-endian 16-bit intensities in x-fastest order, preserving physical bounds."""
    source = volume.data
    shape = _preview_shape(source.shape)
    scale = np.asarray(source.shape) / shape
    source_from_preview = np.eye(4)
    source_from_preview[:3, :3] = np.diag(scale)
    source_from_preview[:3, 3] = (scale - 1) / 2
    affine = volume.affine @ source_from_preview

    centers = [((2 * np.arange(size) + 1) * original) // (2 * size)
               for size, original in zip(shape, source.shape)]
    depth = max(1, 2**20 // (shape[0] * shape[1]))
    buffer = BytesIO()
    with GzipFile(fileobj=buffer, mode="wb", compresslevel=1, mtime=0) as stream:
        for start in range(0, shape[2], depth):
            slab = source[np.ix_(centers[0], centers[1], centers[2][start:start + depth])]
            pixels = window_image(slab, level, width)
            np.nan_to_num(pixels, copy=False)
            pixels *= 65535
            np.rint(pixels, out=pixels)
            stream.write(pixels.astype("<u2").tobytes(order="F"))
    return buffer.getvalue(), shape, affine


def pack_mask_preview(labels: np.ndarray, shape: tuple[int, int, int]) -> bytes:
    """Keep a preview cell occupied if any source voxel centered in it has a label."""
    if len(shape) != labels.ndim or any(not 1 <= size <= original
                                        for size, original in zip(shape, labels.shape)):
        raise ValueError("The mask does not match the CTA preview grid.")

    # ceil(index * original / size - 0.5) assigns voxel centers to the shared cell bounds.
    starts_x, starts_y, starts_z = [
        ((2 * np.arange(size + 1) * original + size - 1) // (2 * size))
        for size, original in zip(shape, labels.shape)
    ]
    depth = max(1, _MASK_SLAB_VOXELS // (labels.shape[0] * labels.shape[1] *
                                        int(np.diff(starts_z).max())))
    plane_size = shape[0] * shape[1]
    empty_slab = memoryview(bytes(plane_size * min(depth, shape[2])))
    buffer = BytesIO()
    with GzipFile(fileobj=buffer, mode="wb", compresslevel=1, mtime=0) as stream:
        for start in range(0, shape[2], depth):
            stop = min(start + depth, shape[2])
            slab_start = starts_z[start]
            slab = labels[:, :, slab_start:starts_z[stop]] > 0
            if not slab.any():
                stream.write(empty_slab[:plane_size * (stop - start)])
                continue
            cells = np.logical_or.reduceat(slab, starts_x[:-1], axis=0)
            cells = np.logical_or.reduceat(cells, starts_y[:-1], axis=1)
            cells = np.logical_or.reduceat(cells, starts_z[start:stop] - slab_start, axis=2)
            stream.write((cells.astype(np.uint8) * 255).tobytes(order="F"))
    return buffer.getvalue()
