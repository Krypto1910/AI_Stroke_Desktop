from __future__ import annotations

import sys

import nibabel
import monai
import streamlit
import torch
import webview
from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor


def main() -> int:
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError(f"Expected Python 3.12, found {sys.version.split()[0]}.")
    device = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
    print(f"AI Stroke runtime: Python {sys.version.split()[0]}, PyTorch {torch.__version__}")
    print(f"Inference device: {device}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
