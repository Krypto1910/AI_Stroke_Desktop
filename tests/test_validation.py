import numpy as np

from core.nifti_io import NiftiVolume
from core.validation import validate_cta


def test_valid_3d_cta(synthetic_volume):
    assert validate_cta(synthetic_volume).valid


def test_rejects_4d(synthetic_volume):
    volume = NiftiVolume(np.zeros((2, 2, 2, 2)), np.eye(4), synthetic_volume.header)
    result = validate_cta(volume)
    assert not result.valid
    assert "3D" in result.errors[0]
