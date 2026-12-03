from gzip import decompress
from math import prod

import numpy as np

from core.nifti_io import NiftiVolume
from visualization import volume_preview


def test_volume_preview_has_x_fastest_order_and_preserves_physical_bounds(monkeypatch):
    monkeypatch.setattr(volume_preview, "MAX_PREVIEW_EDGE", 5)
    values = np.arange(7 * 5 * 11, dtype=np.int16).reshape((7, 5, 11), order="F")[::-1]
    affine = np.array([[-2, 0.25, 0, -10], [0, 3, 1, -20], [0, 0, 1, -30], [0, 0, 0, 1.]])
    volume = NiftiVolume(values, affine, None)

    payload, shape, preview_affine = volume_preview.pack_volume_preview(volume, 192, 384)

    assert shape == (3, 2, 5)
    x, y, z = ([1, 3, 5], [1, 3], [1, 3, 5, 7, 9])
    expected = np.rint(values[np.ix_(x, y, z)] / 384 * 65535).astype("<u2")
    assert decompress(payload) == expected.tobytes(order="F")
    for corner in np.ndindex((2, 2, 2)):
        source_corner = np.append(np.multiply(corner, values.shape) - 0.5, 1)
        preview_corner = np.append(np.multiply(corner, shape) - 0.5, 1)
        np.testing.assert_allclose(preview_affine @ preview_corner, affine @ source_corner)


def test_mask_preview_keeps_small_lesions_in_the_correct_cells(monkeypatch):
    monkeypatch.setattr(volume_preview, "_MASK_SLAB_VOXELS", 70)
    labels = np.zeros((7, 5, 11), dtype=np.int32)
    source_positions = [(0, 0, 0), (2, 1, 3), (6, 4, 10)]
    for index, position in enumerate(source_positions, start=1):
        labels[position] = index

    shape = (3, 2, 5)
    payload = volume_preview.pack_mask_preview(labels, shape)

    mask = np.frombuffer(decompress(payload), dtype=np.uint8).reshape(shape, order="F")
    assert np.unique(mask).tolist() == [0, 255]
    assert set(map(tuple, np.argwhere(mask))) == {(0, 0, 0), (1, 0, 1), (2, 1, 4)}


def test_volume_preview_caps_dimensions_and_voxel_count():
    shape = volume_preview._preview_shape((512, 512, 665))
    assert max(shape) <= volume_preview.MAX_PREVIEW_EDGE
    assert prod(shape) <= volume_preview.MAX_PREVIEW_VOXELS
