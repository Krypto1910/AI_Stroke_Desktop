import json
import numpy as np
import pandas as pd
import pytest

nib = pytest.importorskip("nibabel")

from core.nifti_io import load_nifti, save_nifti
from export.results import export_results


@pytest.mark.parametrize("filename", ["sample.nii", "sample.nii.gz"])
def test_read_write_nifti_preserves_geometry(tmp_path, filename, synthetic_volume):
    path = tmp_path / filename
    nib.save(nib.Nifti1Image(synthetic_volume.data, synthetic_volume.affine), path)
    loaded = load_nifti(path)
    output = tmp_path / ("out_" + filename)
    save_nifti(output, np.zeros(loaded.data.shape, np.uint8), loaded)
    exported = nib.load(output)
    assert exported.shape == loaded.data.shape
    assert np.allclose(exported.affine, loaded.affine)


def test_export_bundle(tmp_path, synthetic_volume):
    source = tmp_path / "source.nii.gz"
    nib.save(nib.Nifti1Image(synthetic_volume.data, synthetic_volume.affine), source)
    volume = load_nifti(source)
    paths = export_results(tmp_path / "result", volume, np.zeros(volume.data.shape, np.uint8),
                           pd.DataFrame([{"lesion_id": 1}]), {"device": "cpu"})
    assert all(path.is_file() for path in paths.values())
    assert json.loads(paths["metadata"].read_text(encoding="utf-8"))["device"] == "cpu"
