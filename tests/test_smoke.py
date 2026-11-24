import numpy as np

from postprocessing.components import connected_components
from postprocessing.measurements import measure_components
from visualization.slices import robust_window, slice_figure


def test_synthetic_end_to_end_without_model(synthetic_volume):
    probability = np.zeros(synthetic_volume.data.shape, np.float32)
    probability[4:8, 6:10, 8:12] = 0.9
    labels, count = connected_components(probability >= 0.5, synthetic_volume.spacing)
    lesions = measure_components(labels, synthetic_volume.affine, probability)
    figure = slice_figure(synthetic_volume.data, labels > 0, 2, 9, 150, 500)
    assert count == 1
    assert len(lesions) == 1
    assert len(figure.data) == 2


def test_robust_window_samples_large_arrays_without_changing_bounds():
    data = np.linspace(-1000, 1000, 2_000_000, dtype=np.float32).reshape(200, 100, 100)
    low, high = robust_window(data, max_samples=10_000)
    assert -970 < low < -930
    assert 930 < high < 970
