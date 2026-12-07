from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import yaml


RESENC_UNET_MODEL_ID = "resencunet"
RESENC_UNET_MODEL_IDS = frozenset({RESENC_UNET_MODEL_ID, "nnunet", "resenc_unet"})


DISCLAIMER = (
    "Results only support the detection of suspicious intracranial aneurysm regions "
    "and do not replace a physician's diagnosis."
)


@dataclass(frozen=True)
class ModelConfig:
    name: str
    models_dir: Path
    model_id: str
    dataset: str
    configuration: str = "3d_fullres"
    trainer: str = "nnUNetTrainer"
    plans: str = "nnUNetPlans"
    folds: tuple[int | str, ...] = (0,)
    checkpoint: str = "checkpoint_final.safetensors"
    threshold: float = 0.5
    min_component_mm3: float = 0.0
    min_component_voxels: int = 1
    closing_kernel: tuple[int, int, int] = (1, 1, 1)
    use_mirroring: bool = False
    nnunet_version: str | None = None
    save_probability: bool = True

    @property
    def model_path(self) -> Path:
        return self.models_dir / f"final_{self.model_id}.pt"

    def missing_artifacts(self) -> list[str]:
        return [] if self.model_path.is_file() else [str(self.model_path)]


def load_model_config(path: str | Path | None = None, model_id: str | None = None) -> ModelConfig:
    config_path = Path(path or os.getenv("AI_STROKE_CONFIG", "config/model.yaml"))
    with config_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    base = config_path.parent
    models_dir = Path(os.getenv("AI_STROKE_MODELS_DIR", data.get("models_dir", "../models")))
    if not models_dir.is_absolute():
        models_dir = (base / models_dir).resolve()
    selected_model = str(model_id or data.get("default_model", RESENC_UNET_MODEL_ID)).strip().lower()
    if selected_model in RESENC_UNET_MODEL_IDS:
        selected_model = RESENC_UNET_MODEL_ID
    if not selected_model or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for char in selected_model):
        raise ValueError(f"Invalid model_id: {selected_model!r}")
    folds = tuple(
        str(value) if str(value).lower() == "all" else int(value)
        for value in data.get("folds", [0])
    )
    return ModelConfig(
        name=str(data.get("name", "AI Stroke 3D segmentation")),
        models_dir=models_dir,
        model_id=selected_model,
        dataset=str(data.get("dataset", "DatasetXXX_Aneurysm")),
        configuration=str(data.get("configuration", "3d_fullres")),
        trainer=str(data.get("trainer", "nnUNetTrainer")),
        plans=str(data.get("plans", "nnUNetPlans")),
        folds=folds,
        checkpoint=f"final_{selected_model}.pt",
        threshold=float(data.get("threshold", 0.5)),
        min_component_mm3=float(data.get("min_component_mm3", 0.0)),
        min_component_voxels=max(1, int(data.get("min_component_voxels", 1))),
        closing_kernel=tuple(int(v) for v in data.get("closing_kernel", [1, 1, 1])),
        use_mirroring=bool(data.get("use_mirroring", False)),
        nnunet_version=str(data["nnunet_version"]) if data.get("nnunet_version") else None,
        save_probability=bool(data.get("save_probability", True)),
    )
