import numpy as np
import pytest

from core.nifti_io import NiftiVolume


class DummyHeader:
    def copy(self):
        return self

    def set_data_dtype(self, dtype):
        self.dtype = dtype


@pytest.fixture
def synthetic_volume():
    data = np.zeros((16, 18, 20), dtype=np.int16)
    data[4:8, 6:10, 8:12] = 300
    affine = np.array([[0.5, 0, 0, -10], [0, 0.6, 0, -20], [0, 0, 1.0, -30], [0, 0, 0, 1.]])
    return NiftiVolume(data, affine, DummyHeader(), orientation=("R", "A", "S"))
