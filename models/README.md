# Model artifacts

Keep patient data out of this directory. Use the `final_{model}.pt` naming convention for inference checkpoints, for example `final_resencunet.pt` and `final_unet.pt`.

Each checkpoint must contain `config` and `model_state`. The checksums are stored in `config/model_manifest.json`. Set the `AI_STROKE_MODELS_DIR` environment variable to use a different model directory.
