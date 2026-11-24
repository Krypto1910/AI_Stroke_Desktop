from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from core.nifti_io import NiftiVolume


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


def validate_cta(volume: NiftiVolume) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    data = volume.data
    if data.ndim != 3:
        errors.append(f"CTA must be 3D; received {data.ndim}D with shape {data.shape}.")
    if any(size < 2 for size in data.shape):
        errors.append(f"Invalid shape: {data.shape}.")
    if not np.issubdtype(data.dtype, np.number):
        errors.append(f"Data type is not numeric: {data.dtype}.")
    if not np.all(np.isfinite(volume.affine)) or volume.affine.shape != (4, 4):
        errors.append("Invalid affine matrix.")
    else:
        try:
            spacing = volume.spacing
            if any(value > 10 for value in spacing):
                warnings.append(f"Unusual voxel spacing: {spacing} mm.")
        except ValueError as exc:
            errors.append(str(exc))
    if np.issubdtype(data.dtype, np.floating):
        blocks = np.nditer(data, flags=["external_loop", "buffered", "zerosize_ok"],
                           op_flags=["readonly"], buffersize=1_000_000)
        if any(not np.isfinite(block).all() for block in blocks):
            errors.append("Image contains NaN or infinity values.")
    return ValidationResult(not errors, tuple(errors), tuple(warnings))
