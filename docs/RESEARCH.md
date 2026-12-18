# Research decisions for offline mapping

Inspected papers, project site and pinned source snapshots. Repository licenses below cover the root project and do not establish all weights or bundled subprojects' terms. No upstream navigation code imported. Hardware and complexity columns are engineering estimates from dependencies, not benchmarks.

| Source and files reviewed | Mechanism | Cost, terms and decision |
|---|---|---|
| [CATNAV v1](https://arxiv.org/pdf/2603.22800), [site](https://adipotnis.github.io/catnav-website/) | Unit CLIP 768-D, Euclidean nearest distance, k neighbors and class-wise risk aggregation, embodiment prompts, CLIPSeg and visual trajectory choice | Site Code href was #. No verified code license. High value for selective queries. Implement independently with a smaller descriptor and separate robot rules. Paper k=5 and γ=0.55 experiment cannot calibrate our feature space. Skip trajectory VLM and MPC. |
| [G2-Nav v2](https://arxiv.org/abs/2607.16956) · [df29d390 scripts](https://github.com/centiLinda/G2-Nav/tree/df29d390b9c2d1ef4c4a7fde156478de34d9305e/g2nav_ws/src/g2nav/scripts) | detection.py uses RAM++ open tags, GroundingDINO box/text filters 0.4, NMS 0.5 and SAM masks. vlm_local.py buffers three images, adds tracked-object context and requests local Qwen verification. costmap.py needs depth, lidar and odometry. | MIT. ROS, CUDA defaults and several external checkpoints, RAM++ and local checkpoint grants unresolved. High integration cost. Reuse separation of proposal and bounded semantic verification, omit tracking and metric projection. |
| [BehAV v2](https://arxiv.org/abs/2409.16484) · [7ef5a48](https://github.com/GAMMA-UMD-Outdoor-Navigation/BehAV/tree/7ef5a48e175569a9bffa63e5725a1f378f3e55d7) | instruction-to-behavioral-costs.py compares actions to references. planning/behav-planner.py combines text-conditioned CLIPSeg maps into behavior costs. | Apache-2.0 root. ROS2, torch, transformers, GPT instruction stage and separate tracking dependencies. High cost. Use explicit per-profile review rules without text-derived permissions. |
| [Wild Visual Navigation](https://github.com/leggedrobotics/wild_visual_navigation/tree/3d6d9d95d3b322956de4e9294e04639cfe30b3cd) | dino_interface.py exposes dense patch features, traversability_estimator.py uses mission and supervision graphs. | MIT. CUDA-oriented, ROS integration, pretrained backbones and robot supervision. Offline street photos lack contact feedback. Evaluate frozen features later, no training from assumed successes. |
| [CHUNGUS](https://github.com/andreschreiber/CHUNGUS/tree/92dac2031c50e5309fe0e431c1b325b54338e2f0/offline/training) | losses.py LRIZZ pairwise margin and equality losses, reconstruction term, prediction_heads.py. | MIT. PyTorch, external Box weights with unverified terms. High training cost. Use novelty as a review priority only. No claim to reproduce learned uncertainty. |
| [VLFM](https://github.com/rai-opensource/vlfm/tree/584ed56008754fde7997d904983607def8328322/vlfm) | mapping/value_map.py supports confidence-weighted fusion or higher-confidence replacement. policy/itm_policy.py ranks frontiers. | MIT. Habitat, MobileSAM, GroundingDINO and PointNav artifacts. High cost. Keep source observations and conflicting evidence separately. No calibrated egocentric projection here. |
| [OmniVLA](https://github.com/NHirose/OmniVLA/tree/5182600cb4a9ee07684e17cdd2a6cbafc56b8a68/inference) | run_omnivla.py loads separate policy checkpoints, model_omnivla_edge.py includes a transformer decoder. | MIT root. GPU-oriented action generation with separate weights. Future read-only observation export at most. No current dependency. |

### Weight and storage screen

Hugging Face registry model metadata, snapshot prefixes and parameter counts (rounded). Each of the following reported apache-2.0. Review the actual files, upstream terms and data before adoption.

- [CLIPSeg refined](https://huggingface.co/CIDAS/clipseg-rd64-refined) 999e0328d9, 151M. Prompt-sensitive masks.
- [GroundingDINO tiny](https://huggingface.co/IDEA-Research/grounding-dino-tiny) a2bb814dd3, 172M. Open-set boxes need prompt validation.
- [SAM ViT base](https://huggingface.co/facebook/sam-vit-base) 70c1a07f89, 94M. Masks need prompts and class attribution.
- [DINOv2 small](https://huggingface.co/facebook/dinov2-small) ed25f3a31f, 22M. Candidate frozen retrieval baseline.
- [Qwen3.5 2B](https://huggingface.co/Qwen/Qwen3.5-2B) 15852e8c16, 2274M. Roughly 4.55 GB for two-byte parameters alone, excluding runtime.
- [CLIP B/32](https://huggingface.co/openai/clip-vit-base-patch32) 3d74acf9a2 lacked license metadata in the API response. Defer.

No new checkpoints downloaded. Retain installed CPU ONNX models. Compare a bounded SQLite + NumPy window against labeled scenes before adopting [FAISS](https://github.com/facebookresearch/faiss) (native index lifecycle) or [Qdrant](https://github.com/qdrant/qdrant) (extra persistence and service operations). Neither is needed for a small window. See [geospatial trade-offs](TECHNOLOGY_RESEARCH.md) for R-tree, H3, OSMnx and PostGIS.
