# AI Stroke Desktop

Ứng dụng desktop chạy cục bộ để **hỗ trợ phát hiện vùng nghi ngờ phình động mạch não** trên CTA 3D bằng nnU-Net v2. Dữ liệu không được tải lên máy chủ.

> Kết quả chỉ hỗ trợ phát hiện vùng nghi ngờ phình động mạch não và không thay thế chẩn đoán của bác sĩ.

## Model đã tích hợp

Các artefact đã được đối chiếu với training/evaluation và chép vào ứng dụng:

- nnU-Net v2.8.1;
- `Dataset101_LargeIA`, một channel CT/CTA, hai label `background`/`aneurysm`;
- hai kiến trúc 3D: `ResidualEncoderUNet` và `PlainConvUNet`, patch `128×128×128`;
- target spacing `[0.462890625, 0.4000244140625, 0.462890625]`;
- `CTNormalization`: clip `[59, 641]`, mean `261.7395935`, std `116.8175049`;
- `final_nnunet.pt` và `final_unet.pt`, epoch 1000;
- inference step size `0.5`, Gaussian blending, không TTA, threshold `0.5`;
- hậu xử lý theo evaluation: closing `7×7×7`, loại component có `≤10` voxel.

Cấu trúc model được đóng gói:

```text
models/
├── final_nnunet.pt
└── final_unet.pt
```

App dựng kiến trúc trực tiếp từ metadata trong checkpoint, strict-load `model_state`, rồi dùng sliding-window inference của nnU-Net v2. Preprocessing, transpose, crop, normalization và resampling đều lấy từ `checkpoint["config"]`. Metadata và checksum nằm tại `config/model_manifest.json`.

## Chạy development

Khuyến nghị Windows 10/11 x64, Python 3.11 x64. Python 3.13 chưa được hỗ trợ bởi toàn bộ stack nnU-Net/PyInstaller.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m streamlit run app/main.py --server.address=127.0.0.1
```

Chạy đúng dạng desktop (không mở trình duyệt ngoài):

```powershell
python -m launcher.desktop_launcher
```

Có thể đặt model ngoài thư mục ứng dụng bằng biến môi trường `AI_STROKE_MODELS_DIR`; không có quá trình tự tải model từ Internet.

## Kiểm thử

```powershell
python -m pytest
```

Test bao phủ NIfTI `.nii`/`.nii.gz`, validation, voxel↔world, resampling hình học, connected components, thể tích vật lý, export, CPU/GPU selection, launcher lifecycle và smoke test synthetic. Test CUDA tự skip khi không có GPU; test NIfTI tự skip nếu dependency chưa được cài.

## Build Windows và bộ cài

Mở `AI_Stroke_Setup_0.1.0_x64.exe` để cài AI Stroke trên Windows 10/11 x64. Bộ cài chứa hai checkpoint và môi trường chạy Python. Sau khi cài, mở **AI Stroke** từ Start Menu. Cửa sổ desktop dùng Microsoft Edge WebView2 Runtime.

Để tự build, đặt `final_nnunet.pt` và `final_unet.pt` trong `models/` theo checksum trong manifest. Cài [Inno Setup 6](https://jrsoftware.org/inno-setup/downloads) và các dependency phát triển trong môi trường Python x64. Có thể đặt icon tại `assets/AI_Stroke.ico`.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

Script xác minh checksum, chạy test và tạo `dist/installer/AI_Stroke_Setup_0.1.0_x64.exe`. Bộ cài giải nén một lần khi cài đặt. Để build bản có GPU, chuẩn bị sẵn PyTorch hỗ trợ CUDA trong `.venv`. Máy chạy cần driver NVIDIA tương thích với bản PyTorch đã đóng gói. Nếu ISCC không nằm trong đường dẫn mặc định, truyền `-InnoCompiler` với đường dẫn đến `ISCC.exe`.

Git lưu mã nguồn và manifest. Checkpoint, dữ liệu CTA và bộ cài nằm ngoài lịch sử Git. Bộ cài CUDA có thể vượt [giới hạn 2 GiB mỗi tệp của GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas).

## Luồng và kiến trúc

- `app/`: UI Streamlit, metadata, viewer axial/coronal/sagittal độc lập và điều hướng theo tổn thương.
- `core/`: config, NIfTI, validation, thiết bị, coordinate/geometry.
- `inference/`: interface predictor và nnU-Net v2 implementation có thể mở rộng U-Net/GLIA-Net/SwinUNETR.
- `postprocessing/`: resampling vật lý, connected components và measurements.
- `visualization/`: Plotly overlay/zoom/window-level.
- `export/`: mask/probability NIfTI, CSV, JSON metadata và HTML report.
- `launcher/`: backend chỉ bind `127.0.0.1`, cổng động, PyWebView và cleanup process.
- `installer/`, `scripts/`: PyInstaller/Inno Setup.
- `tests/`: unit/integration/synthetic smoke tests.

## Giới hạn hiện tại

- Inference model đầy đủ cần GPU có VRAM phù hợp; CPU fallback đúng chức năng nhưng có thể rất chậm với CTA `512³`.
- Không suy đoán vị trí giải phẫu vì chưa có atlas/registration.
- Viewer không có crosshair đồng bộ, đúng phạm vi phiên bản đầu.
- Report hiện xuất HTML; PDF chưa bật để tránh thêm runtime dựng PDF nặng.
- Hộp chọn file dùng upload nội bộ của Streamlit trong cửa sổ PyWebView; file được sao chép vào thư mục tạm riêng của phiên và CTA nguồn không bị sửa.
- Mỗi kiến trúc mới phải cung cấp checkpoint theo tên `models/final_{model}.pt` với đầy đủ `config` và `model_state`.
