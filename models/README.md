# Model artefacts

Không đặt dữ liệu bệnh nhân tại đây. Checkpoint suy luận tuân theo quy ước
`final_{model}.pt`, ví dụ `final_nnunet.pt` và `final_unet.pt`.

Mỗi checkpoint phải chứa `config` và `model_state`. Checksum được lưu trong
`config/model_manifest.json`. Có thể đổi thư mục model bằng biến môi trường
`AI_STROKE_MODELS_DIR`.
