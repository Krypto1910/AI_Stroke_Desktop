from __future__ import annotations

from dataclasses import dataclass
from math import prod
from pathlib import Path
import numpy as np


@dataclass
class NiftiVolume:
    data: np.ndarray
    affine: np.ndarray
    header: object
    path: Path | None = None
    orientation: tuple[str, str, str] | None = None

    @property
    def spacing(self) -> tuple[float, float, float]:
        from core.coordinates import spacing_from_affine
        return spacing_from_affine(self.affine)


def _nib():
    try:
        import nibabel as nib
    except ImportError as exc:
        raise RuntimeError("NiBabel is missing. Install dependencies with: pip install -e .") from exc
    return nib


def load_nifti(path: str | Path, *, max_decoded_bytes: int | None = None) -> NiftiVolume:
    file_path = Path(path)
    lower = file_path.name.lower()
    if not (lower.endswith(".nii") or lower.endswith(".nii.gz")):
        raise ValueError("Only .nii and .nii.gz files are supported.")
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    nib = _nib()
    image = nib.load(str(file_path), mmap="r", keep_file_open=False)
    if len(image.shape) != 3 or any(size < 2 for size in image.shape):
        raise ValueError(f"CTA must have a valid 3D shape, received {image.shape}.")
    if not np.isfinite(image.affine).all():
        raise ValueError("Invalid affine matrix.")
    proxy = image.dataobj
    dtype = image.get_data_dtype()
    if not np.issubdtype(dtype, np.number) or np.issubdtype(dtype, np.complexfloating):
        raise ValueError(f"CTA must contain real numeric voxels, received {dtype}.")
    from core.coordinates import spacing_from_affine
    spacing_from_affine(image.affine)
    bytes_per_voxel = dtype.itemsize
    if (proxy.slope, proxy.inter) != (1, 0):
        bytes_per_voxel += np.result_type(dtype, np.float64).itemsize
    if max_decoded_bytes is not None and prod(image.shape) * bytes_per_voxel > max_decoded_bytes:
        raise ValueError("The decoded CTA exceeds the available memory budget.")
    data = np.asanyarray(proxy)
    orientation = tuple(str(v) for v in nib.aff2axcodes(image.affine))
    return NiftiVolume(data, image.affine.copy(), image.header.copy(), file_path, orientation)


def save_nifti(path: str | Path, data: np.ndarray, reference: NiftiVolume, dtype=None) -> Path:
    nib = _nib()
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    array = np.asarray(data, dtype=dtype)
    if array.shape != reference.data.shape:
        raise ValueError(f"Output shape {array.shape} differs from the source CTA {reference.data.shape}.")
    header = reference.header.copy()
    header.set_data_dtype(array.dtype)
    image = nib.Nifti1Image(array, reference.affine.copy(), header=header)
    nib.save(image, str(output))
    return output
