# Intelligence audit and design

Baseline eff5ba8 on feature/foundation-geospatial-infrastructure. Linux CPU with local weights. 222 tests passed with REAL_VISION=1, TypeScript build and 4 tests passed. Map and Studio passed Chromium both with weights and with an empty model directory. No private archive was available.

| Existing boundary | Reuse | Gaps and decisions |
|---|---|---|
| FastAPI monolith, Pydantic profiles and deterministic core | evaluate_segment, measurement and evidence types, custom profiles, strict MultiDiGraph Dijkstra and Pareto alternatives | Keep graph eligibility pure. Distance and balanced ranking with uncertainty exposure do not establish a globally optimal evidence route. Geometry lacks validated turns and many curbs. |
| Leaflet and TypeScript Studio | Türkiye overview, city selector, regional canvas, robot selector, private camera layer | At most 5000 edges per pack. Camera viewport capped at 100. Pilot coverage is sparse, across-pack routing unavailable. |
| lake.inventory, poses and spatial | Recursive rights gate, optional filename positions, manifest/EXIF reconciliation, SQLite R-tree, heading, competing edges, review history | Manual selection restricted to candidate list. Missing sidewalks need their own geometry. Camera orientation in a panorama is relative. GPS precision cannot be inferred from decimals. |
| lake.worker and store | WAL, one writer, bounded worker pool, interruption reset, SHA-256 results per configuration, review events | Existing lake configuration includes network digest. A new region or changed network requires a separate lake and can repeat inference. Source is a stable snapshot, deleted files are not automatically purged. |
| ONNX providers | Detector, relative depth, optional research segmentation, six perspective views, model identity and timestamps | Original segment summary discards per-angle observations. No calibrated width, curb height or risk probabilities. No CLIP weights or VLM server required. |
| Local API | Explicit opt-in, same-origin loopback and live permissions check | A local boundary is no multi-user authentication system. Keep raw inputs, previews and derived vectors private. |

## Implementation order

1. Preserve the relationship between image, view and evidence. Compare retained cues with profile constraints on demand in the segment inspector. Test a profile change with unchanged results.
2. Add a separate optional retrieval and annotation pass with versioned state, exact content reuse, bounded nearest-neighbor search, conservative abstention and operator review. Test failures and benchmark retrieval separately from model execution.
3. Benchmark licensed samples. Require surveyed reference labels before any change to compatibility or routing.

The flow is source → SHA → results (model and view) → match (camera and segment) → transient profile review. The optional similarity index has no write path into the last two stages. No robot ID enters inference keys. See [research](RESEARCH.md) and [operations](DATA_PIPELINE.md).
