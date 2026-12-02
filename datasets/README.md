# Datasets

Place local datasets here. This repository does not redistribute third-party datasets.

## Acquisition and provenance

The registered EuRoC development acquisition entry point is `python scripts/acquire_euroc_development.py --help` and follows the project split registry. For another public archive, use `ros2 run shield_vio_benchmark fetch_dataset_asset` only with its official HTTPS URL and independently registered SHA-256; successful retrieval writes a `.provenance.json` sidecar. A hash learned only after downloading is not an independent integrity check. Keep dataset archives and extracted files out of Git.

EuRoC/TUM-VI adapters and replay commands do not make a sequence part of a frozen protocol. Respect `DATASET_SPLITS.md`; the TUM-VI split registry remains pending, so TUM-VI confirmatory evaluation is not currently defined.
