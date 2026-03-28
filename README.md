# remarkable-joplin-pipeline

Local, one-way pipeline for importing reMarkable exports into Joplin.

## Current scope

This first slice implements:

- Python project scaffold
- Joplin Data API client
- Local PDF importer with SQLite-backed idempotency
- reMarkable SSH mirror orchestration
- reMarkable export discovery plus `rm2pdf` subprocess integration
- Container image suitable for one-shot execution

The export path currently targets the classic `xochitl` bundle format used by `rm2pdf`.
Upstream `rm2pdf` still documents that `.rm` v6 files from newer reMarkable v3 software are not supported.

## Quick start

1. Copy `.env.example` to `.env` and fill in the Joplin settings.
2. For importer-only testing, put PDFs in your scan directory, default `/data/exported`.
3. Run:

```bash
python main.py
```

If `REMARKABLE_HOST`, `REMARKABLE_SSH_KEY_PATH`, and `RM2PDF_PATH` are configured, the app will also:

- mirror the tablet `xochitl` directory into `/data/xochitl`
- export documents into `/data/exported`
- import newly exported PDFs into Joplin

For development, point `JOPLIN_NOTEBOOK_NAME` at a temporary notebook so you can wipe test data freely.

## Runtime modes

This app is designed for one-shot container execution and works well as a Kubernetes CronJob target later.

Examples:

```bash
python main.py --verbose
python main.py --skip-sync --skip-export
python main.py --skip-import
python main.py --fail-fast-export
```

- `--skip-sync`: use an already mirrored `/data/xochitl`
- `--skip-export`: only import existing PDFs from `/data/exported`
- `--skip-import`: mirror and export without touching Joplin
- `--fail-fast-export`: stop the run on the first broken reMarkable document instead of exporting the rest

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
```

The import stage reads only from exported PDFs and their sidecar manifests in `EXPORT_DIR`. It does not inspect raw `xochitl` directly.

## Runtime paths

- Xochitl mirror: `/data/xochitl`
- Exported PDFs: `/data/exported`
- State: `/data/state`
