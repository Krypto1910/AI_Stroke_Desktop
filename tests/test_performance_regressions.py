import numpy as np
from scipy import ndimage

from postprocessing.components import connected_components
from postprocessing.measurements import lesion_focus_voxel, measure_components
from visualization.slices import robust_window, extract_slice, slice_batch_indices, slice_figure


def test_sampling_matches_c_order_for_all_layouts():
    base = np.arange(24 * 32 * 40).reshape(24, 32, 40)
    for data in (base, np.asfortranarray(base), base[::2, ::-1, ::3]):
        step = int(np.ceil(data.size / 100))
        expected = np.percentile(data.reshape(-1)[::step], [2, 98])
        np.testing.assert_allclose(robust_window(data, 100), expected)
        for axis in range(3):
            np.testing.assert_array_equal(extract_slice(data, axis, 2), np.take(data, 2, axis).T)


def test_native_slice_prefetch_stays_near_the_cursor_and_caps_pixel_count():
    assert slice_batch_indices(50, 200, 1024**2, 1) == (50, 51, 52, 53)
    assert slice_batch_indices(50, 200, 1024**2, -1) == (50, 47, 48, 49)
    assert slice_batch_indices(199, 200, 1024**2, 1) == (199, 196, 197, 198)
    assert slice_batch_indices(0, 3, 512**2, -1) == (0, 1, 2)
    assert slice_batch_indices(50, 200, 4096**2, 1) == (50,)


def test_component_filter_and_roi_measurements_match_reference():
    rng = np.random.default_rng(42)
    mask = rng.random((18, 20, 22)) > .9
    original, count = ndimage.label(mask, ndimage.generate_binary_structure(3, 3))
    expected = np.zeros_like(original)
    next_id = 1
    for label_id in range(1, count + 1):
        component = original == label_id
        if component.sum() >= 3:
            expected[component] = next_id
            next_id += 1
    actual, actual_count = connected_components(mask, min_voxels=3)
    np.testing.assert_array_equal(actual, expected)
    assert actual_count == next_id - 1
    probability = rng.random(mask.shape)
    affine = np.diag([.7, .8, 1.2, 1])
    measured = measure_components(actual, affine, probability)
    for row in measured.itertuples():
        coords = np.argwhere(actual == row.lesion_id)
        np.testing.assert_allclose([row.center_i, row.center_j, row.center_k], coords.mean(0))
        np.testing.assert_allclose(row.mean_diameter_mm, (np.ptp(coords, axis=0) * [.7, .8, 1.2]).mean())
        assert row.voxel_count == len(coords)
        assert row.mean_confidence == probability[actual == row.lesion_id].mean()
    # A tight ROI translated back to the original origin must give identical fields.
    slices = ndimage.find_objects(actual)
    for label_id, region in enumerate(slices, 1):
        cropped = np.where(actual[region] == label_id, 1, 0)
        origin = np.array([s.start for s in region])
        local_affine = affine.copy()
        local_affine[:3, 3] = affine[:3, :3] @ origin
        local = measure_components(cropped, local_affine, probability[region]).iloc[0]
        row = measured.iloc[label_id - 1]
        for key in ("volume_mm3", "max_diameter_mm", "center_x_mm", "center_y_mm", "center_z_mm"):
            np.testing.assert_allclose(row[key], local[key])


def test_overlay_is_compact_and_keeps_visibility():
    data = np.ones((8, 9, 10))
    labels = np.zeros_like(data, dtype=np.int32)
    labels[2:4, 3:6, 5] = 8
    figure = slice_figure(data, labels, 2, 5, 0, 1)
    assert figure.data[1].z.dtype == np.uint8
    np.testing.assert_array_equal(figure.data[1].z, (labels[:, :, 5] > 0).T)


def test_lesion_focus_stays_inside_a_hollow_region():
    labels = np.zeros((9, 9, 9), dtype=np.int32)
    labels[2:7, 2:7, 2:7] = 1
    labels[3:6, 3:6, 3:6] = 0
    labels[4, 4, 4] = 2
    affine = np.diag([0.5, 0.9, 1.4, 1])
    shell, center = measure_components(labels, affine).itertuples()

    target = lesion_focus_voxel(labels, affine, shell)
    assert labels[target] == 1
    assert target in {(2, 4, 4), (6, 4, 4)}
    assert lesion_focus_voxel(labels, affine, center) == (4, 4, 4)


def test_preprocessing_does_not_modify_readonly_float_source(synthetic_volume):
    from inference.nnunet_predictor import _preprocess
    data = synthetic_volume.data.astype(np.float32)
    before = data.copy()
    data.flags.writeable = False
    synthetic_volume.data = data
    config = {"preprocessing": {
        "transpose": [1, 0, 2],
        "spacing": [synthetic_volume.spacing[i] for i in (1, 0, 2)],
        "clip": [0, 100], "mean": 30, "std": 10,
    }}
    _preprocess(synthetic_volume, config)
    np.testing.assert_array_equal(data, before)


def test_swin_preprocessing_matches_reference_crop_and_resampling():
    from core.nifti_io import NiftiVolume
    from inference.nnunet_predictor import _preprocess

    data = np.zeros((23, 20, 17), dtype=np.int16)
    data[2:20, 1:19, 3:16] = np.random.default_rng(8).integers(-200, 800, (18, 18, 13))
    data[7:10, 8:11, 6:9] = 0
    data.flags.writeable = False
    config = {"preprocessing": {
        "transpose": [1, 0, 2], "spacing": [0.6, 0.4, 0.7],
        "clip": [0, 700], "mean": 300, "std": 120,
    }}
    # Cover ordinary cubic resampling and the separate-axis path for thick slices.
    for spacing in ([0.5, 0.48, 0.5], [0.5, 0.48, 2.1]):
        volume = NiftiVolume(data, np.diag([*spacing, 1]), None)
        reference, geometry = _preprocess(volume, config)
        actual, actual_geometry = _preprocess(volume, dict(config, model={"id": "swinunetr"}))
        assert actual_geometry == geometry
        np.testing.assert_allclose(actual, reference, atol=1e-6, rtol=2e-6)
