# AI Stroke Desktop

A local desktop application that uses nnU-Net v2 to help **detect regions suspicious for intracranial aneurysms** on 3D CTA scans. All data processing stays on the device.

> The results help identify suspicious regions. A physician is responsible for diagnosis.

## Integrated models

The packaged artifacts were checked against the training and evaluation configurations.

- nnU-Net v2.8.1
- `Dataset101_LargeIA`, with one CT/CTA channel and two labels, `background` and `aneurysm`
- Two 3D architectures, `ResidualEncoderUNet` and `PlainConvUNet`, with a patch size of `128×128×128`
- Target spacing of `[0.462890625, 0.4000244140625, 0.462890625]`
- `CTNormalization` with clipping to `[59, 641]`, a mean of `261.7395935`, and a standard deviation of `116.8175049`
- `final_resencunet.pt` and `final_unet.pt`, both at epoch 1000
- Inference step size of `0.5`, Gaussian blending, test-time augmentation disabled, and a threshold of `0.5`
- Evaluation post-processing with `7×7×7` closing and removal of components with `≤10` voxels

The Windows installer also includes the SwinUNETR checkpoint. Each model uses the inference parameters stored in its own checkpoint.

```text
models/
├── final_resencunet.pt
├── final_swinunetr.pt
└── final_unet.pt
```

The app builds the network from the checkpoint metadata, loads `model_state` in strict mode, and runs nnU-Net v2 sliding-window inference. It reads preprocessing, transpose, cropping, normalization, and resampling settings from `checkpoint["config"]`. The metadata and checksums are in `config/model_manifest.json`.

## Development setup

Use Windows 10 or 11 x64 and Python 3.11 x64. Python 3.13 support across the nnU-Net and PyInstaller stack is incomplete.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m streamlit run app/main.py --server.address=127.0.0.1
```

Run the desktop launcher to open the app in its own window.

```powershell
.\run_app.cmd
```

The command uses the isolated Python 3.12 runtime in `.runtime`. To validate the runtime without opening the UI:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_app.ps1 -CheckOnly
```

Set `AI_STROKE_MODELS_DIR` to use checkpoints stored outside the app directory. Provide the checkpoints locally.

## Tests

```powershell
python -m pytest
```

The tests cover NIfTI `.nii` and `.nii.gz` files, validation, voxel-to-world and world-to-voxel conversions, geometric resampling, connected components, physical volume, export, CPU/GPU selection, the launcher lifecycle, and a synthetic smoke test. CUDA tests require a GPU, and NIfTI tests require the corresponding dependency. The test runner skips them when those requirements are missing.

## Windows build and installer

Run `AI_Stroke_Setup_0.1.1_x64_Online.exe` on Windows 10 or 11 x64, then open **AI Stroke** from the Start menu. The installer contains the app and three verified checkpoints. The installer requires internet access to provision a per-user Python environment and install Microsoft Edge WebView2 and the Visual C++ runtime where needed. Setup installs dependencies before extracting the models so the app can open directly when installation finishes.

Setup selects a PyTorch build with a CUDA runtime when the installed NVIDIA driver and GPU support it. It verifies CUDA with a GPU operation and can use the CPU build on systems without compatible CUDA. The CUDA Toolkit is unnecessary for inference. Setup logs are saved to `%LOCALAPPDATA%\AI_Stroke\logs\setup.log`. Subsequent launches reuse the installed environment. [PyTorch Windows builds](https://pytorch.org/get-started/previous-versions/) · [NVIDIA driver compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)

To build the installer, put the three checkpoints listed in the manifest in `models/`. Install Inno Setup 6 and the development dependencies in a 64-bit Python environment. [Inno Setup downloads](https://jrsoftware.org/inno-setup/downloads)

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

The build verifies checkpoint checksums, runs the tests, compiles the native launcher with the Windows .NET Framework compiler, and writes `dist/installer/AI_Stroke_Setup_0.1.1_x64_Online.exe`. Pass `-InnoCompiler` if ISCC is installed outside the default paths.

## Workflow and architecture

- `app/` contains the Streamlit UI, metadata display, independent axial, coronal, and sagittal views, and navigation by region.
- `core/` handles configuration, NIfTI files, validation, device selection, and coordinate geometry.
- `inference/` defines the predictor interface and the nnU-Net v2 implementation, with extension points for U-Net, GLIA-Net, and SwinUNETR.
- `postprocessing/` handles physical-space resampling, connected components, and measurements.
- `visualization/` handles Plotly overlays, zoom, and window level.
- `export/` writes NIfTI masks and probability maps, CSV, JSON metadata, and HTML reports.
- `launcher/` binds the backend to `127.0.0.1` on a dynamic port, opens PyWebView, and cleans up the backend process.
- `installer/` and `scripts/` contain the native launcher, first-run setup, and Inno Setup build tooling.
- `tests/` contains unit, integration, and synthetic smoke tests.

## Current limitations

- Full model inference requires suitable GPU VRAM for practical performance. CPU fallback works but can be very slow on a `512³` CTA volume.
- Anatomical localization would require an atlas and registration.
- The initial viewer scope excludes synchronized crosshairs.
- Reports use HTML. PDF support would require an additional rendering runtime.
- The file picker uses Streamlit's uploader inside the PyWebView window. The app copies the source CTA into a session-specific temporary directory and leaves the original file intact.
- Each new architecture requires a checkpoint named `models/final_{model}.pt` containing both `config` and `model_state`.
