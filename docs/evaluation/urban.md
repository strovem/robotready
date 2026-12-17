# Sidewalk and road comparison

## Scope and rights

This experiment compares two quantized, CPU-only SegFormer B0 checkpoints for noncommercial research. Neither checkpoint has been cleared for commercial deployment. No image, reference mask, or weight is bundled with RobotReady.

* [ADE20K by Zhou et al.](https://ade20k.csail.mit.edu/) supplies semantic scene parsing labels. Use the pinned [validation data](https://huggingface.co/datasets/zhoubolei/scene_parse_150/resolve/e660d866a1351c70bcf07925d2600b60bd6e3bc3/scene_parsing/validation/0000.parquet) only when authorized under the [MIT terms](https://ade20k.csail.mit.edu/terms/).
* The existing [ADE export](https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512) is evaluated in its own label domain. The [Cityscapes export](https://huggingface.co/Xenova/segformer-b0-finetuned-cityscapes-512-1024/tree/18b12204d4c787afb8df24e49efc36a20d9f16d0) uses 19 urban classes. Its [upstream card](https://huggingface.co/nvidia/segformer-b0-finetuned-cityscapes-512-1024/tree/7a91500a7086b805eeb868719ea5542a3e0bdeb3) links the [NVIDIA research license](https://github.com/NVlabs/SegFormer/blob/master/LICENSE). Review [Cityscapes terms](https://www.cityscapes-dataset.com/license/) separately. The model is an evaluation candidate only.
* The Segments sidewalk corpus is gated. This evaluation does not bypass that gate. The CamVid copy reviewed has no clear upstream license. Neither was used. The Segments models examined derive from NVIDIA weights, so a fine-tune's Apache metadata alone is insufficient.

## Method

Scan all 2,000 validation masks. Keep every frame containing raw class 12 (sidewalk) or 7 (road). Exclude void 0 at pixel level. Pair each image and mask by original file stem. Retain all 470 matching images, including the negatives of the other class. This is a label-conditioned sample. Images without either class are not tested. Do not pool earlier ADE reports as independent evidence.

Use RGB, bilinear resize, ImageNet normalization and 512×512 inputs as specified by the pinned ONNX [processor](https://huggingface.co/Xenova/segformer-b0-finetuned-cityscapes-512-1024/blob/18b12204d4c787afb8df24e49efc36a20d9f16d0/preprocessor_config.json). The name 512-1024 describes training resolution. The fixed input equalizes compute and may distort street geometry. For both models take argmax over raw logits and resize class IDs to the reference by nearest neighbor. Sidewalk and road IDs are 11 and 6 for ADE, 1 and 0 for Cityscapes. This measures semantic pixel overlap. It does not assess width, traversability, curb geometry, object detection or depth.

The [paired file](urban_counts.jsonl) has one line per frame. Arrays contain true positive, false positive and false negative pixel counts. Sum before computing IoU, precision and recall. Negative-frame counts use any positive pixel, even an isolated one. Bootstrap 2,000 samples with replacement at image level using seed 2026 and identical indices for both models. Report 2.5th and 97.5th percentiles of the paired IoU difference. This describes resampling variability conditional on the selected frames. It cannot correct domain mismatch, dependence between scenes, or annotation bias. The timing starts at preprocessing and ends after resizing the labels, excludes loading, and uses two intra-op CPU threads, sequential ADE then Cityscapes, on a shared Linux host. Interpret timing as descriptive.

## Reproduction

After installing the locked backend dependencies, run the following from backend to recompute the [summary](../../data/manifests/urban_eval.json) from counts without downloading research assets.

```bash
python -m robotready.providers.vision.urban_report ../docs/evaluation/urban_counts.jsonl
```

For authorized original inference, save the validation parquet above as val.parquet and the [quantized ONNX](https://huggingface.co/Xenova/segformer-b0-finetuned-cityscapes-512-1024/resolve/18b12204d4c787afb8df24e49efc36a20d9f16d0/onnx/model_quantized.onnx) as city.onnx in a private folder outside the repository. SHA-256 is checked before use. Use a new output path. Standard application startup does not require PyArrow or the comparison checkpoint.

```bash
python -m pip install pyarrow==20.0.0
python -m robotready.providers.vision.setup_model --weights-only
python -m robotready.providers.vision.urban_eval /path/to/private/folder my-run.jsonl
python -m robotready.providers.vision.urban_report my-run.jsonl
```

A new run has different timings and file digest. Compare pixel counts and label support separately. A complete run is required to publish a summary.

## Observed results and decision

| Target | Training domain | Pooled IoU | Precision | Recall | Negative frames with ≥1 false-positive pixel |
|---|---|---:|---:|---:|---:|
| Sidewalk | ADE20K | 57.14% | 72.66% | 72.79% | 91/159 |
| Sidewalk | Cityscapes | 34.35% | 65.27% | 42.03% | 149/159 |
| Road | ADE20K | 80.05% | 91.02% | 86.92% | 32/63 |
| Road | Cityscapes | 70.98% | 76.14% | 91.29% | 60/63 |

The paired sidewalk IoU difference (Cityscapes minus ADE) was −22.80 percentage points, with bootstrap percentiles −29.20 to −16.15 points. Median CPU times were 222.7 ms for ADE and 209.3 ms for Cityscapes. Keep the existing ADE research default. The candidate had higher road recall but lower sidewalk recall and lower IoU on both targets. This in-domain evaluation cannot establish which model works better in a different city. The earlier 18.25% sidewalk IoU used only one positive frame. The larger result reflects a different sample, not an improvement to the weights. The next useful evidence is an independent pedestrian-view set with rights and local annotations.
