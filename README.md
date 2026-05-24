# remarkable-joplin-pipeline

Local, one-way pipeline for importing reMarkable exports into Joplin.

## Current scope

This repo now contains the application-side pipeline only:

- reMarkable SSH sync from tablet to local xochitl mirror
- local-only document discovery from the mirrored xochitl data
- local PDF export with sqlite-backed export state
- Joplin import from exported PDFs plus manifest metadata
- top-level orchestration for sync, export, import, or full pipeline
- container image suitable for one-shot execution

The export path targets the classic `xochitl` bundle format and now uses a split renderer strategy:

- `rm2pdf` for notebook-only documents
- forked `rmrl` for PDF-backed documents, including mixed documents with inserted note pages

Upstream `rm2pdf` still documents limitations with newer reMarkable v3 `.rm` v6 files and some source PDFs.

## Quick start

1. Copy `.env.example` to `.env`.
2. Set the values you need in your local `.env`.
3. Run the full pipeline:

```bash
python main.py --verbose
```

For development, point `JOPLIN_NOTEBOOK_NAME` at a temporary notebook like `reMarkable-dev`.

## Apps And Stages

The repo is intentionally split by responsibility:

- [app/remarkable](/home/joshua/dev/personal/remarkable-joplin-pipeline/app/remarkable): reMarkable sync, inspection, metadata parsing, and local export
- [importer](/home/joshua/dev/personal/remarkable-joplin-pipeline/importer): import from exported PDFs plus manifest metadata into Joplin
- [joplin](/home/joshua/dev/personal/remarkable-joplin-pipeline/joplin): Joplin Data API client
- [app/pipeline.py](/home/joshua/dev/personal/remarkable-joplin-pipeline/app/pipeline.py): top-level orchestration

The pipeline stages remain cleanly separated:

1. sync
2. export
3. import

The import stage reads only from `EXPORT_DIR` and sidecar manifest JSON files. It does not inspect raw xochitl directly.

Importer recovery behavior:

- importer state remains the primary source of truth for note reuse
- if importer state is missing, the importer scans the target Joplin notebook for `Source UUID: ...` in note bodies
- if exactly one matching note exists, the importer updates that note instead of creating a duplicate
- if multiple matching notes exist, the importer deliberately reuses the oldest matching note by creation time to avoid making the duplicate situation worse
- changed exports create a new PDF resource and update the existing note body to point at the new resource
- unchanged exports are skipped cleanly on rerun

## reMarkable Source Sync

The source-side sync flow is also available as a standalone local tool, separate from PDF export and Joplin import.

Run it with:

```bash
python -m app.remarkable.cli --verbose
```

Or via the installed script:

```bash
remarkable-source-sync --verbose
```

It will:

- verify SSH access to the tablet
- pull `/home/root/.local/share/remarkable/xochitl` into `XOCHITL_DIR`
- print a summary of `.metadata`, `.content`, and `.pdf` files
- if the tablet is offline, skip the sync cleanly and exit 0 without treating the run as a failure

Useful flags:

- `--skip-verify`: skip the initial SSH command check
- `--summary-only`: only inspect the local mirror, without contacting the tablet

## Local PDF Export

Local export is intentionally separate from tablet sync. It works only from the mirrored `XOCHITL_DIR`.

Run it with:

```bash
python -m app.remarkable.export_cli --plan-only
python -m app.remarkable.export_cli --verbose
```

Or via the installed script:

```bash
remarkable-local-export --plan-only
remarkable-local-export --verbose
```

Defaults:

- `XOCHITL_DIR=/data/xochitl`
- `EXPORT_DIR=/data/exported`
- `STATE_DIR=/data/state`

The export step:

- discovers local documents from `.metadata` and `.content`
- decides what is exportable
- writes exported PDFs into `EXPORT_DIR`
- stores export state in sqlite under `STATE_DIR`
- skips unchanged documents on rerun when the source signature matches
- writes sidecar manifest JSON next to exported PDFs
- uses `rm2pdf` for notebook-only exports
- uses forked `rmrl` for PDF-backed exports
- uses `--no-expand` for PDF-backed exports to preserve the source PDF page geometry more faithfully

Note:

- export is fully local and does not require live tablet access
- PDF-backed export support currently depends on `joshua-nord/rmrl` branch `remarkable-pipeline`
- one source PDF in testing still fails due to an upstream `rm2pdf` parser limitation

## Full Pipeline

The top-level app now runs the three stages in order:

1. sync
2. export
3. import

By default:

```bash
python main.py --verbose
```

Stage-specific runs:

```bash
python main.py --sync-only
python main.py --export-only
python main.py --import-only
python main.py --process-only
```

Duplicate inspection helper:

```bash
python -m importer.duplicate_report
remarkable-joplin-duplicates
```

This helper is read-only. It reports duplicate groups by `Source UUID` in the configured Joplin notebook and shows which note the importer would prefer for recovery.

Export cleanup helper:

```bash
python -m app.remarkable.export_cleanup --dry-run
remarkable-export-cleanup
remarkable-export-cleanup --delete
```

This helper scans `EXPORT_DIR` and sidecar manifests to report:

- duplicate export groups for the same `source_uuid`
- orphaned PDFs with no sidecar
- orphaned sidecars with no PDF
- malformed sidecars or files that cannot be associated cleanly

Dry-run is the default and is the recommended first step. When duplicates exist, the helper keeps the newest valid export by manifest `exported_at`, then falls back to file mtime, then breaks ties deterministically by path. `--delete` removes only the stale/orphaned files identified by that same logic.

Behavior:

- if sync hits a real error, the full pipeline fails clearly
- if the tablet is offline, sync skips cleanly and the pipeline can continue with the local mirror
- if export partially fails, import can still process successfully exported PDFs
- if one import fails, the importer continues with the rest
- `--process-only` runs export -> import only and does not require tablet access
- `--process-only` exits `0` after overall processing completes, even if some documents fail within export or import; those failures are still logged and included in the summary

## Config

Primary runtime settings live in your local `.env`.

Important keys:

- `REMARKABLE_HOST`
- `REMARKABLE_SSH_KEY_PATH`
- `REMARKABLE_SSH_USER`
- `REMARKABLE_SSH_PORT`
- `REMARKABLE_SSH_CONNECT_TIMEOUT`
- `REMARKABLE_REMOTE_DIR`
- `XOCHITL_DIR`
- `EXPORT_DIR`
- `STATE_DIR`
- `STATE_DB_PATH`
- `RM2PDF_PATH`
- `RMRL_PYTHON_PATH`
- `RMRL_NO_EXPAND`
- `JOPLIN_API_URL`
- `JOPLIN_TOKEN`
- `JOPLIN_NOTEBOOK_NAME`

## Runtime paths

- Xochitl mirror: `/data/xochitl`
- Exported PDFs: `/data/exported`
- State: `/data/state`

## Packaging Notes

- This repo contains the application only
- Kubernetes and Helm configuration should live outside this repo
- The container image is designed for one-shot execution and is the intended unit for later CronJob packaging
- The current container build installs forked `rmrl` from `https://github.com/joshua-nord/rmrl` branch `remarkable-pipeline`
