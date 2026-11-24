from __future__ import annotations

from datetime import datetime, timezone
import html
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import pandas as pd
import numpy as np

from core.config import DISCLAIMER
from core.nifti_io import NiftiVolume, save_nifti


def publish_results(job, output_dir, reference, analysis):
    output = Path(output_dir).expanduser()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / f"analysis-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
    job.report(0.05, "Writing and compressing results")
    with TemporaryDirectory(prefix=".ai_stroke_export_", dir=output) as work:
        staging = Path(work) / "results"
        mask = np.empty(analysis.labels.shape, dtype=np.uint8)
        np.not_equal(analysis.labels, 0, out=mask)
        paths = export_results(
            staging, reference, mask, analysis.lesions, analysis.prediction.metadata,
            analysis.prediction.probability if analysis.save_probability else None,
        )
        staging.rename(destination)
    return destination, {key: destination / path.name for key, path in paths.items()}


def export_results(output_dir, reference: NiftiVolume, mask, lesions: pd.DataFrame,
                   metadata: dict, probability=None) -> dict[str, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "mask": save_nifti(output / "segmentation.nii.gz", np.asarray(mask, dtype=np.uint8), reference),
        "lesions": output / "lesions.csv",
        "metadata": output / "metadata.json",
        "report": output / "report.html",
    }
    lesions.to_csv(paths["lesions"], index=False)
    payload = dict(metadata)
    payload.update({
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_shape": list(reference.data.shape), "spacing_mm": list(reference.spacing),
        "orientation": list(reference.orientation or ()), "disclaimer": DISCLAIMER,
    })
    paths["metadata"].write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    if probability is not None:
        paths["probability"] = save_nifti(
            output / "probability.nii.gz", np.asarray(probability, dtype=np.float32), reference
        )
    rows = lesions.to_html(index=False, border=0, classes="results")
    paths["report"].write_text(
        "<!doctype html><meta charset='utf-8'><title>AI Stroke - Report</title>"
        "<style>body{font:14px Arial;max-width:1200px;margin:40px auto;color:#17212b}"
        "table{border-collapse:collapse;width:100%}th,td{padding:8px;border:1px solid #ccd5df}"
        ".notice{background:#fff5d6;padding:14px;border-left:4px solid #c58b00}</style>"
        f"<h1>AI Stroke — Detection Support Results</h1><p class='notice'>{html.escape(DISCLAIMER)}</p>"
        f"<p>Suspicious regions: {len(lesions)}</p>{rows}", encoding="utf-8"
    )
    return paths
