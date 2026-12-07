import numpy as np
from scipy import ndimage

from postprocessing.components import connected_components, postprocess_mask
from postprocessing.measurements import measure_components
from postprocessing.restore_geometry import resample_to_reference, assert_original_geometry


def test_components_filter_and_physical_volume(synthetic_volume):
    mask = np.zeros(synthetic_volume.data.shape, bool)
    mask[1, 1, 1] = True
    mask[5:7, 5:7, 5:7] = True
    labels, count = connected_components(mask, synthetic_volume.spacing, min_volume_mm3=1.0)
    assert count == 1
    table = measure_components(labels, synthetic_volume.affine)
    assert table.iloc[0].voxel_count == 8
    assert np.isclose(table.iloc[0].volume_mm3, 8 * 0.5 * 0.6)


def test_volume_filter_includes_both_bounds_and_relabels_components():
    mask = np.zeros((8, 8, 8), dtype=bool)
    mask[0, 0, :1] = True
    mask[2, 0, :2] = True
    mask[4, 0, :3] = True
    mask[6, 0, :4] = True

    labels, count = postprocess_mask(mask, spacing=(0.5, 0.5, 2.0),
                                    min_volume_mm3=1.0, max_volume_mm3=1.5)

    assert count == 2
    np.testing.assert_array_equal(np.bincount(labels.ravel())[1:], [2, 3])
    np.testing.assert_array_equal(labels[:, 0, 0], [0, 0, 1, 0, 2, 0, 0, 0])


def test_resampling_uses_affines_and_matches_geometry(synthetic_volume):
    source = np.zeros((8, 9, 10), dtype=np.uint8)
    source[2:4, 3:5, 4:6] = 1
    source_affine = synthetic_volume.affine.copy()
    source_affine[:3, :3] *= 2
    restored = resample_to_reference(source, source_affine, synthetic_volume.data.shape,
                                     synthetic_volume.affine, is_label=True)
    assert restored.shape == synthetic_volume.data.shape
    assert set(np.unique(restored)) <= {0, 1}
    assert_original_geometry(restored, synthetic_volume.affine, synthetic_volume)


def test_evaluation_postprocessing_closes_and_removes_ten_voxels():
    mask = np.zeros((20, 20, 20), dtype=bool)
    mask[3:6, 3:6, 3:6] = True
    mask[4, 4, 4] = False
    mask[15, 15, 10:20] = True  # exactly 10 voxels: must be removed
    labels, count = postprocess_mask(mask, closing_kernel=(3, 3, 3), min_voxels=11)
    assert count == 1
    assert labels[4, 4, 4] == 1
    assert not labels[15, 15, 15]


def test_evaluation_closing_preserves_component_at_image_boundary():
    mask = np.zeros((12, 12, 12), dtype=bool)
    mask[:4, :4, :4] = True
    labels, count = postprocess_mask(mask, closing_kernel=(7, 7, 7), min_voxels=11)
    assert count == 1
    assert labels[0, 0, 0] == 1


def test_sparse_closing_matches_dense_on_tile_seams_and_edges():
    mask = np.zeros((131, 75, 72), dtype=bool)
    mask[:4, :4, :4] = True
    mask[59:63, 61:67, 62:68] = True
    mask[65:71, 61:67, 62:68] = True
    mask[-5:, -4:, -3:] = True
    for kernel in ((7, 7, 7), (4, 9, 2)):
        dilated = ndimage.maximum_filter(mask, size=kernel, mode="constant", cval=0)
        closed = ndimage.minimum_filter(dilated, size=kernel, mode="constant", cval=1)
        expected, count = connected_components(closed)
        actual, actual_count = postprocess_mask(mask, closing_kernel=kernel)
        assert actual_count == count
        np.testing.assert_array_equal(actual, expected)
