# AI Stroke Desktop

AI Stroke Desktop is a Windows app that helps identify suspected intracranial aneurysms on 3D CT angiography (CTA) scans. It processes scans locally and supports review in 2D and 3D. Results are intended for research and do not replace a physician’s diagnosis.

## Demo

[![AI Stroke Desktop showing CTA slices, a 3D view, and detection results](docs/demo-preview.jpg)](docs/demo_app.mp4)

[Watch the demo (MP4 · 1:45)](docs/demo_app.mp4)

## Install and run

**Windows 10 or 11 (64-bit)**

- **With the installer**, run `AI_Stroke_Setup_0.1.1_x64_Online.exe`, then open **AI Stroke** from the Start menu. Setup requires an internet connection.
- **From this repository**, open PowerShell in the project folder. Run the first command once to set up the app, then use `run_app.cmd` to launch it.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\runtime.ps1 -RuntimeRoot "$PWD\.runtime"
.\run_app.cmd
```

## Workflow

1. Open a 3D CTA scan (`.nii` or `.nii.gz`) and select **Run detection**.
2. Review highlighted regions in the slice and 3D views. Select a region to see its location and measurements.
3. Export the segmentation, measurements, or summary report for further review.
