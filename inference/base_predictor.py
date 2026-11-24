from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable
import numpy as np

from core.nifti_io import NiftiVolume


ProgressCallback = Callable[[float, str], None]


@dataclass
class PredictionResult:
    mask: np.ndarray | None
    affine: np.ndarray
    probability: np.ndarray | None = None
    metadata: dict = field(default_factory=dict)


class BasePredictor(ABC):
    @abstractmethod
    def predict(self, volume: NiftiVolume, progress: ProgressCallback | None = None) -> PredictionResult:
        raise NotImplementedError
