# ADR-0002: M3 Vision Model Selection & License Review

- **Status:** Accepted (M3)
- **Date:** 2026-12-16

## Selected Model
- **ONNX Checkpoint:** `Xenova/segformer-b0-finetuned-ade-512-512` (`onnx/model_quantized.onnx`, `4,418,863` bytes / ~4.4 MB)
- **Exact Revision:** `d3e5499fa8701ff0453ca940a8dfeae39b2f1504`
- **Upstream Checkpoint:** `nvidia/segformer-b0-finetuned-ade-512-512` (revision `489d5cd81a0b59fab9b7ea758d3548ebe99677da`)
- **Runtime:** `onnxruntime==1.32.0` (`CPUExecutionProvider`), `numpy==2.5.5`, `pillow==13.0.0`

## License & Commercial-Use Review
- The upstream `nvidia/segformer-b0-finetuned-ade-512-512` weights carry an **NVIDIA Non-Commercial Research License** (`license: other` on HuggingFace, ADE20K dataset `scene_parse_150`).
- **Research/prototype use:** Permitted for non-commercial technical evaluation.
- **Commercial deployment restriction:** Commercial product deployment MUST NOT reuse these weights without obtaining an explicit commercial license or swapping the adapter to a commercially permissive model (e.g. Apache-2.0 / MIT trained on permissively licensed data).

## Supported Classes & Limitations
- Supports 150 ADE20K semantic classes including `sidewalk`, `road`, `path`, `stairs`, `person`, `car`, `pole`, `streetlight`, `signboard`, `fence`, `earth`, `grass`.
- Does **not** provide calibrated metric geometry: `width_m`, `slope_pct`, and `step_m` remain explicitly `null`.
- No empirical precision/recall or field sidewalk validation is claimed; `docs/evaluation/m3_vision_evaluation.json` records a qualitative 5-image smoke log only.
