# Local review operations

Install backend API, vision and dev dependencies as in README. For a fresh venv on Python 3.11+ use the repo lock/constraints where supplied. From backend, run the following in PowerShell with that environment active. Use the real absolute directories and a completed, authorized snapshot. [Rights schema and storage](FOUNDATION.md) and [Turkish walkthrough](LOCAL_START_TR.md) apply unchanged.

    python -m robotready.lake names --source D:/Pilot --limit 100
    $env:ROBOTREADY_LAKE = "D:/PilotLake"
    $a = @("--source","D:/Pilot","--metadata","D:/PilotMeta","--limit","5","--panorama","--filename-order","lat-lon","--region","osm_city_eskisehir_kuzey","--mode","apache")
    python -m robotready.lake preflight @a

Check projection, coordinate order, bounds and permissions. Stop on blocked. Investigate review reasons before continuing. Use a new lake if any configuration changes. For non-panoramic photos omit --panorama. For research mode check NVIDIA terms and weights. With no model or inference permission use --mode off for authorized geographic intake only. Once ready:

    python -m robotready.lake scan @a
    python -m robotready.lake run @a --batch 4 --workers 1
    python -m robotready.lake status @a
    python -m robotready.lake semantic @a --neighbors 5 --novelty 0.12
    python -m robotready.lake priorities @a
    $env:ROBOTREADY_LOCAL_PREVIEW = "1"
    python -m robotready.local

Scan limit bounds the input prefix. Repeating scan with the same limit does not advance the prefix. Use separate authorized snapshots or a deliberate full inventory after validation. Run limits bound job attempts. Create PAUSE in the lake to stop between batches or semantic items. Remove it and invoke the same job to continue. Check permissions before each run. Use retry for failed analysis and semantic --retry-semantic for unavailable responses or repaired thumbnails. Back up via backup before migration. The optional tables are additive, existing schema v1 and result keys are unchanged. No private files belong in the repository.

In Studio select the same pack and enable local cameras. Inspect a point and its candidate streets. For human correction use candidates with --image N, then review --image N --segment ID --cue obstacle or clear_view with the same source flags. Review --segment clear removes the link. Events preserve previous choices. A clear view is not passage approval. priorities ranks up to 100 records per page. Pass next_image as --image to continue. A flag count is a triage aid, not a calibrated confidence. Manually reviewed links are omitted. Unmatched cameras stay available even if a sidewalk has no geometry.

The semantic stage requires both previews and inference rights. It uses existing thumbnails only. Optional local review requires a trusted offline, non-forwarding OpenAI-compatible server with a licensed vision model. Explicitly request it with semantic @a --local-vlm MODEL --vlm-revision REVISION --vlm-port 8080. Only use a server you control. This sends a thumbnail even if no original file leaves the computer. No endpoint is contacted by default. Never expose this local layer via a tunnel.

### Before the first pixel read

[Filename inventory](LOCAL_START_TR.md#dosya-konumları) is a separate opt-in local process. Run it while a directory is filling. It does a full name rescan after each configured delay, atomically swaps its private index on success and keeps the previous view after I/O errors. The reader does not lock the download folder, so a file arriving during a scan may appear in the next one. No jobs are scheduled and no rights are inferred. The durable, rights-gated pipeline remains a separate step. See [pair selection](RESEARCH.md#camera-pairing-before-imagery-arrives) and [benchmark](EVALUATION.md#filename-inventory-benchmark).
