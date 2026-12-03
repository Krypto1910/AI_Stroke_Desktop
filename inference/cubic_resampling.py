import numpy as np
from scipy.ndimage import spline_filter1d
from scipy.sparse import csr_matrix


def resize_cta_cubic(image: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    """Resize with the cubic, voxel-centered, edge-padded convention used by nnU-Net."""
    if image.shape == shape:
        return image
    lower, upper = image.min(), image.max()
    for axis, target_size in enumerate(shape):
        source_size = image.shape[axis]
        if source_size == target_size:
            continue

        # SciPy's nearest-edge cubic prefilter pads each dimension by 12 samples.
        pad = 12
        position = (np.arange(target_size) + 0.5) * (source_size / target_size) - 0.5 + pad
        base = np.floor(position).astype(int)
        t = position - base
        weights = np.stack(((1 - t) ** 3, 4 - 6 * t**2 + 3 * t**3,
                            1 + 3 * t + 3 * t**2 - 3 * t**3, t**3), axis=-1) / 6
        indices = base[:, None] + np.arange(-1, 3)
        interpolate = csr_matrix(
            (weights.ravel(), indices.ravel(), np.arange(0, 4 * (target_size + 1), 4)),
            shape=(target_size, source_size + 2 * pad),
        )

        planes = np.moveaxis(image, axis, 0)
        resized = np.empty((target_size, *planes.shape[1:]), dtype=np.float32)
        # Keep the temporary float64 spline coefficients in narrow strips.
        strip = max(1, 2**20 // (max(source_size + 2 * pad, target_size) * planes.shape[2]))
        for start in range(0, planes.shape[1], strip):
            stop = min(start + strip, planes.shape[1])
            samples = np.pad(planes[:, start:stop], ((pad, pad), (0, 0), (0, 0)), mode="edge")
            coefficients = spline_filter1d(samples, order=3, axis=0, mode="nearest")
            resized[:, start:stop] = (interpolate @ coefficients.reshape(coefficients.shape[0], -1)).reshape(
                target_size, stop - start, planes.shape[2],
            )
        image = np.moveaxis(resized, 0, axis)

    # scikit-image clamps the interpolated volume to the source intensity range.
    return np.clip(image, lower, upper, out=image)
