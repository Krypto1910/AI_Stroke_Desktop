# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [
    ("app/main.py", "app"),
    ("app/components/slice_viewer.js", "app/components"),
    ("app/components/volume_viewer.js", "app/components"),
    ("app/components/viewer_dialog.js", "app/components"),
    ("app/components/vendor/three.module.js", "app/components/vendor"),
    ("app/components/vendor/LICENSE.three.txt", "app/components/vendor"),
    ("config/model.yaml", "config"),
    ("config/model_manifest.json", "config"),
    (".streamlit/config.toml", ".streamlit"),
    ("models/final_*.pt", "models"),
]
hiddenimports = [
    "app.components.analysis_log", "app.components.completion_toast", "app.components.lesion_results",
    "app.components.slice_viewer", "app.components.volume_viewer", "app.state.jobs", "app.state.tasks", "app.state.analysis_worker",
    "visualization.volume_preview",
]
binaries = []
for package in (
    "streamlit", "webview", "torch", "nnunetv2", "monai", "nibabel", "plotly",
    "dynamic_network_architectures", "batchgenerators", "SimpleITK", "safetensors", "acvl_utils",
):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

a = Analysis(
    ["launcher/desktop_launcher.py"], pathex=["."], binaries=binaries, datas=datas,
    hiddenimports=hiddenimports + collect_submodules("skimage"), hookspath=[], hooksconfig={},
    runtime_hooks=[], excludes=["tkinter.test"], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="AI_Stroke", debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False, console=False,
    icon="assets/AI_Stroke.ico" if Path("assets/AI_Stroke.ico").is_file() else None,
    version="installer/version_info.txt",
)
coll = COLLECT(
    exe, a.binaries, a.datas, strip=False, upx=False, name="AI_Stroke",
)
