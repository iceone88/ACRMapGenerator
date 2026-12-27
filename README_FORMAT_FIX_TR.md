# Ruff format fixes for ACRMapGenerator

These five files are based on the exact GitHub Actions commit that failed the Ruff format check:
`1196053adf4488ed2605d5de65ccc4e4b5e8d59e` (`Editor-improvement`).

Only Ruff formatting changes from the CI job log were applied; no intended runtime behavior was changed.

## Install
Extract this archive at the repository root and overwrite files at the same relative paths. Then run:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

The full Ruff formatter was not rerun in this offline workspace. The formatting edits mirror the exact diff reported by the repository's CI run. Python syntax compilation was checked locally; the pytest suite is not included in this archive and was not run here.
