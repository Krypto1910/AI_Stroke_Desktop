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

The packaged checkpoints use this directory structure.

```text
models/
├── final_resencunet.pt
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
python -m launcher.desktop_launcher
```

Set `AI_STROKE_MODELS_DIR` to use checkpoints stored outside the app directory. Provide the checkpoints locally.

## Tests

```powershell
python -m pytest
```

The tests cover NIfTI `.nii` and `.nii.gz` files, validation, voxel-to-world and world-to-voxel conversions, geometric resampling, connected components, physical volume, export, CPU/GPU selection, the launcher lifecycle, and a synthetic smoke test. CUDA tests require a GPU, and NIfTI tests require the corresponding dependency. The test runner skips them when those requirements are missing.

## Windows build and installer

Run `AI_Stroke_Setup_0.1.0_x64.exe` to install AI Stroke on Windows 10 or 11 x64. The installer includes both checkpoints and the Python runtime. After installation, open **AI Stroke** from the Start menu. The desktop window uses Microsoft Edge WebView2 Runtime.

To build the installer, put `final_resencunet.pt` and `final_unet.pt` in `models/` and verify their checksums against the manifest. Install Inno Setup 6 and the development dependencies in a 64-bit Python environment. You can provide an icon at `assets/AI_Stroke.ico`. [Inno Setup 6 downloads](https://jrsoftware.org/inno-setup/downloads)

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

The script verifies checksums, runs the tests, and creates `dist/installer/AI_Stroke_Setup_0.1.0_x64.exe`. The installer extracts the application once during installation. For a GPU build, install a CUDA-enabled PyTorch build in `.venv`. The target machine needs an NVIDIA driver compatible with the packaged PyTorch build. If you install ISCC outside the default path, pass `-InnoCompiler` with the path to `ISCC.exe`.

Git tracks source code and the manifest. Checkpoints, CTA data, and installers are stored outside Git history. The CUDA installer can exceed the 2 GiB limit per release asset. [GitHub Releases storage and bandwidth quotas](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas)

## Workflow and architecture

- `app/` contains the Streamlit UI, metadata display, independent axial, coronal, and sagittal views, and navigation by region.
- `core/` handles configuration, NIfTI files, validation, device selection, and coordinate geometry.
- `inference/` defines the predictor interface and the nnU-Net v2 implementation, with extension points for U-Net, GLIA-Net, and SwinUNETR.
- `postprocessing/` handles physical-space resampling, connected components, and measurements.
- `visualization/` handles Plotly overlays, zoom, and window level.
- `export/` writes NIfTI masks and probability maps, CSV, JSON metadata, and HTML reports.
- `launcher/` binds the backend to `127.0.0.1` on a dynamic port, opens PyWebView, and cleans up the backend process.
- `installer/` and `scripts/` contain the PyInstaller and Inno Setup build tooling.
- `tests/` contains unit, integration, and synthetic smoke tests.

## Current limitations

- Full model inference requires suitable GPU VRAM for practical performance. CPU fallback works but can be very slow on a `512³` CTA volume.
- Anatomical localization would require an atlas and registration.
- The initial viewer scope excludes synchronized crosshairs.
- Reports use HTML. PDF support would require an additional rendering runtime.
- The file picker uses Streamlit's uploader inside the PyWebView window. The app copies the source CTA into a session-specific temporary directory and leaves the original file intact.
- Each new architecture requires a checkpoint named `models/final_{model}.pt` containing both `config` and `model_state`.
