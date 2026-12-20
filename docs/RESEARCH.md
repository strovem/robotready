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

## Camera pairing before imagery arrives

An unordered set of capture positions can reduce the number of candidate pairs for visual matching. It does not identify an adjacent frame, direction of travel, panorama seam orientation, GPS error or road side. Several routes through a junction can pass close to one point. The filename layer therefore only proposes neighbors on demand. It never writes an observation.

| Source reviewed | Potential use and decision |
|---|---|
| [OpenSfM pair selection](https://github.com/OpenSfM/OpenSfM/blob/master/opensfm/pairs_selection.py) · BSD-2-Clause per repository metadata | The [archived Mapillary version](https://github.com/mapillary/OpenSfM) directs users to this successor. Its distance matcher queries a SciPy cKDTree with a distance upper bound and a neighbor cap. Independent implementation here uses the existing SQLite R-tree, rectangular prefilter and spherical distance. No need for a second array of every position or SciPy. |
| [COLMAP](https://github.com/colmap/colmap#license) · new BSD with separate dependency licenses | Candidate for small, overlapping, calibrated perspective views. Native build and feature matching increase cost. A reconstructed model needs an independent scale reference and validation before metric use. |
| [LightGlue](https://github.com/cvg/LightGlue#license) · Apache-2.0 matcher and matcher weights | Consider only after measuring overlap and a simpler baseline. Torch and feature extraction add cost. The SuperPoint implementation and weights have separate restrictive terms. Check the extractor and checkpoint independently. |
| [VGGT](https://github.com/facebookresearch/vggt#license) · custom terms | Deferred. The README distinguishes the commercial checkpoint and excludes military applications. A large transformer needs a memory and accuracy benchmark on appropriate perspectives. |
| [DUSt3R](https://github.com/naver/dust3r#license) · CC BY-NC-SA 4.0 | Exclude from a commercial path. Additional training data and base weight terms apply. |
| [Open3D](https://github.com/isl-org/Open3D/blob/main/LICENSE) · MIT | Defer registration and inspection tools until reliable point clouds exist. |

No code or weights from these projects ship with the inventory. These source and README checks do not establish performance. Next, on explicitly authorized samples, compare candidate pairs with manually identified overlaps and known negatives from parallel streets. Record retrieval recall at eight, ambiguous matches, incomplete dense queries and false matches. For a subsequent geometric check, mask the car and blurred nadir, compare overlapping perspective views, and verify matches across multiple static structures. Reject low parallax, repeated facades and inconsistent pose solutions. Require independent camera calibration, north alignment and scale checks before any geographic projection of pixels.

## Açık kaynak yaya erişimi ve haritalama çalışmaları

GitHub depo lisansları, README ve aşağıdaki kaynak dosyaları incelendi. Üç depo da inceleme sırasında arşivlenmemişti. Kod veya veri aktarılmadı. Yazılım lisansı, üçüncü taraf sokak görüntülerinin kullanım hakkını sağlamaz.

| Proje ve incelenen kaynak | Gözlem | RobotReady kararı |
|---|---|---|
| [Project Sidewalk](https://github.com/ProjectSidewalk/SidewalkWebpage/blob/8fb7a880ae/app/models/audit/AuditTaskTable.scala) · MIT | Yaya erişilebilirliği denetiminde yol kimliği, tamamlanma durumu ve görülen metre aralıklarını tutuyor. | Kamera sayısını incelenmiş yol uzunluğundan ayır. Gelecekte doğrulanmış görüş aralıklarını kesim bazında birleştir. |
| [HOT Tasking Manager](https://github.com/hotosm/tasking-manager/blob/a11b31fd0b/backend/services/task_annotations_service.py) · BSD-2-Clause | Haritalama alanını küçük görevlere bölüyor. Görev açıklamaları proje ve kaynakla ilişkilendiriliyor. | İlk adım olarak pilot dışı konumları karelerde sayıp en yoğun alanı haritada aç. Sonraki aşamada insan incelemesi ve doğrulama durumları ekle. |
| [openrouteservice](https://github.com/GIScience/openrouteservice/blob/72d30dd208/ors-engine/src/main/java/org/heigit/ors/routing/graphhopper/extensions/edgefilters/WheelchairEdgeFilter.java) · GPL-3.0 | Tekerlekli sandalye filtresi genişlik, bordür, eğim ve yüzey koşullarını ayrı kontrol ediyor. | Fiziksel eşikleri ayrı tut. Robotlara tekerlekli sandalye eşikleri aktarma. Sıradaki rota iyileştirmesi, eksik ölçüm ile fiziksel engeli haritada farklı işaretlemek. |

### Uygulanan kapsam hesabı

Yerel dosya dizini her yenilendiğinde tekil konumları paketlerin kapalı sınır kutularıyla karşılaştırır. Birden fazla kutudaki konum, genel toplamda bir kez sayılır. Dışarıdaki konumlar WGS84 üzerinde 0,01 derece aralıklarla gruplanır. Eşit sayıda konum varsa önce batıdaki, sonra güneydeki kare seçilir. Kareler eşit metrekareli değildir. Sonuç örnekleme sıklığından etkilenir. Amaç bir sonraki incelemeye yer seçmektir. Kaldırım kapsamı veya güzergâh uygunluğu ölçülmez. Kalıcı veri tabanına yazılmaz.

## Robot-specific comparison

[Source review, license checks, demo and measured pilot counts](ROBOTABILITY_TR.md).
