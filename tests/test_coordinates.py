import numpy as np

from core.coordinates import voxel_to_world, world_to_voxel, spacing_from_affine


def test_voxel_world_roundtrip(synthetic_volume):
    voxel = np.array([3.25, 7.5, 11.0])
    world = voxel_to_world(voxel, synthetic_volume.affine)
    assert np.allclose(world_to_voxel(world, synthetic_volume.affine), voxel)
    assert spacing_from_affine(synthetic_volume.affine) == (0.5, 0.6, 1.0)
