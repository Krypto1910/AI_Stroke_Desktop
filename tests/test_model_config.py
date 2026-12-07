from core.config import load_model_config


def test_production_model_artifacts_are_present():
    config = load_model_config()
    assert config.dataset == "Dataset101_LargeIA"
    assert config.model_id == "resencunet"
    assert config.checkpoint == "final_resencunet.pt"
    assert config.model_path.name == "final_resencunet.pt"
    assert config.closing_kernel == (7, 7, 7)
    assert config.min_component_voxels == 11
    assert config.missing_artifacts() == []


def test_model_checkpoint_name_follows_convention():
    config = load_model_config(model_id="unet")
    assert config.checkpoint == "final_unet.pt"
    assert config.model_path.name == "final_unet.pt"
