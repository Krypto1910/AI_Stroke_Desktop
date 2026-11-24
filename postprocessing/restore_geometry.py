from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from scipy.ndimage import affine_transform


@dataclass(frozen=True)
class GeometryTransform:
    source_affine: np.ndarray
    target_affine: np.ndarray
    target_shape: tuple[int, int, int]


def resample_to_reference(data, source_affine, target_shape, target_affine, *, is_label=False):
    """Resample by physical coordinates; never resize arrays by shape alone."""
    source_affine = np.asarray(source_affine, dtype=float)
    target_affine = np.asarray(target_affine, dtype=float)
    mapping = np.linalg.inv(source_affine) @ target_affine
    result = affine_transform(
        np.asarray(data),
        matrix=mapping[:3, :3],
        offset=mapping[:3, 3],
        output_shape=tuple(int(v) for v in target_shape),
        order=0 if is_label else 1,
        mode="constant",
        cval=0.0,
        prefilter=not is_label,
    )
    if is_label:
        result = result.astype(np.asarray(data).dtype, copy=False)
    return result


def restore_crop(cropped, original_shape, slices, fill=0):
    restored = np.full(original_shape, fill, dtype=np.asarray(cropped).dtype)
    restored[tuple(slices)] = cropped
    return restored


def assert_original_geometry(data, affine, reference, atol=1e-5):
    if tuple(np.asarray(data).shape) != tuple(reference.data.shape):
        raise ValueError("Mask shape does not match the source CTA.")
    if not np.allclose(affine, reference.affine, atol=atol):
        raise ValueError("Mask affine does not match the source CTA.")
