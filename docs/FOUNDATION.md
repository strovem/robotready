# Local lake v1

Use a private, read-only source snapshot and a separate trusted local working directory outside version control and web roots. Keep external drives mounted at stable paths. Local disk with OS locking is required for SQLite WAL. Source and output may be on different drives. Do not use a mutable shared tree or links. Discovery from backend with the existing API dependencies installed:

    python -m robotready.lake discover --source "/path/to/source" --limit 100

Without a dataset-level rights.json in the source root only names/extensions and sizes are counted. The operator must have already verified and documented processing, privacy and derivative rights for every file. A declaration is not a licence verifier. Use a separate authorized snapshot if the original is immutable. Never include tokens. Example for generated fixtures only:

    {"source":"generated test cards","license":"owned","authorization":"created locally for testing","local_processing":true,"previews":true,"inference":false}

Supported optional sidecars in that same snapshot are coordinates.csv (header), coordinates.json (array up to 4 MB) or coordinates.jsonl (one object per line up to 64 KiB). Use unique relative paths with forward slashes. The manifest is indexed on temporary disk, including when sampling images. Large manifests should be sliced before a pilot. Example:

    {"path":"day1/001.jpg","lon":30.52,"lat":39.77,"accuracy_m":7,"heading":90,"captured":"2025-01-30T12:00:00+03:00"}

Coordinates in the manifest take precedence over EXIF as a complete pose. Heading is true north clockwise in degrees. Optional pitch in degrees, left/right side relative to directed geometry. EXIF times without offset are retained as metadata only. No raw copies. Unsupported/corrupt inputs remain failed. The limit is a prefix of the directory traversal, not a representative sample. A full inventory streams paths and hashes, but does decode every authorized image within the limit to detect corruption.
