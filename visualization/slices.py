from __future__ import annotations

from base64 import b64encode
from gzip import GzipFile
from io import BytesIO
import numpy as np
from PIL import Image


MASK_RGB = (255, 35, 35)
# The browser shares one display byte per voxel across all three slicers.
# Larger studies use bounded native-resolution slice batches.
MAX_PACKED_VIEWER_VOXELS = 512 * 1024**2


def robust_window(data, max_samples=1_000_000):
    """Estimate display bounds without copying the complete CTA volume."""
    array = np.asarray(data)
    step = max(1, int(np.ceil(array.size / max(int(max_samples), 1))))
    # flat slicing gathers only the requested samples, even for strided arrays.
    sample = array.flat[::step]
    sample = sample[np.isfinite(sample)]
    if sample.size == 0:
        return 0.0, 1.0
    low, high = np.percentile(sample, [2, 98])
    if not np.isfinite(low) or not np.isfinite(high) or high <= low:
        low = float(np.min(sample))
        high = float(np.max(sample))
    if high <= low:
        high = low + 1.0
    return float(low), float(high)


def window_image(image, level, width):
    width = max(float(width), 1e-6)
    low, high = float(level) - width / 2, float(level) + width / 2
    return np.clip((np.asarray(image, dtype=np.float32) - low) / (high - low), 0, 1)


def extract_slice(data, axis, index):
    selection = [slice(None)] * np.ndim(data)
    selection[int(axis)] = int(index)
    return np.asarray(data)[tuple(selection)].T


def pack_viewer_volume(data, level=None, width=None):
    """Pack display intensities, or a binary mask when no window is supplied."""
    if data.size > MAX_PACKED_VIEWER_VOXELS:
        return None

    # Groups of eight planes keep consecutive mask chunks byte-aligned.
    stride = max(1, 2**20 // (data.shape[0] * data.shape[1]))
    if level is None:
        stride = max(8, stride // 8 * 8)
    try:
        buffer = BytesIO()
        with GzipFile(fileobj=buffer, mode="wb", compresslevel=1, mtime=0) as stream:
            for start in range(0, data.shape[2], stride):
                slab = data[:, :, start:start + stride]
                if level is None:
                    values = np.packbits((slab > 0).ravel(order="F"), bitorder="little")
                else:
                    values = window_image(slab, level, width)
                    values *= 255
                    np.rint(values, out=values)
                    values = values.astype(np.uint8)
                stream.write(values.tobytes(order="F"))
        return buffer.getvalue()
    except MemoryError:
        return None


def slice_rasters(cta, labels, axis, index, level, width):
    """Encode display-only rasters, in the same bottom-up order as the heatmap."""
    image = window_image(extract_slice(cta, axis, index)[::-1], level, width)
    gray = Image.fromarray(np.rint(image * 255).astype(np.uint8))
    overlay = None
    if labels is not None:
        mask = extract_slice(labels, axis, index)[::-1] > 0
        if mask.any():
            # Palette + transparency avoids storing four channels per pixel.
            overlay = Image.fromarray(mask.astype(np.uint8))
            overlay.putpalette([0, 0, 0, *MASK_RGB])
            overlay.info["transparency"] = 0
    return _png(gray), _png(overlay) if overlay is not None else None


def slice_batch_indices(index, size, pixels, direction):
    """Fetch the requested slice first, plus a bounded window of native-resolution neighbors."""
    count = min(8, max(1, 4 * 1024**2 // pixels), size)
    before = count // 2 if direction == 0 else count - 1 if direction == -1 else 0
    start = min(max(index - before, 0), size - count)
    return (index, *(i for i in range(start, start + count) if i != index))


def _png(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    return "data:image/png;base64," + b64encode(buffer.getvalue()).decode("ascii")


def slice_figure(cta, mask, axis, index, level, width, opacity=0.45, show_mask=True):
    import plotly.graph_objects as go

    image = window_image(extract_slice(cta, axis, index), level, width)
    figure = go.Figure(go.Heatmap(z=image, colorscale="Gray", zmin=0, zmax=1, showscale=False))
    if show_mask and mask is not None:
        overlay = (extract_slice(mask, axis, index) > 0).astype(np.uint8)
        rgb = ",".join(map(str, MASK_RGB))
        figure.add_trace(go.Heatmap(
            z=overlay, colorscale=[[0, f"rgba({rgb},0)"], [1, f"rgba({rgb},{opacity})"]],
            zmin=0, zmax=1, showscale=False, hoverinfo="skip",
        ))
    figure.update_layout(
        margin=dict(l=0, r=0, t=0, b=0), height=420, paper_bgcolor="#0c1117",
        plot_bgcolor="#0c1117", xaxis=dict(visible=False, scaleanchor="y"), yaxis=dict(visible=False),
    )
    return figure
