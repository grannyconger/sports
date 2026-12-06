# Sheet sync

Keeps the Winter basketball schedule in `index.html` matched to the AD's Google Sheet
("GMC 26-27 Athletics Calendar", tab "Winter 26").

- `winter26.raw.json` - raw cell values copied from the sheet (A1:G200).
- `parse.py` - reads the wall-calendar layout into dated, tagged events.
- `build_site.py` - turns basketball contests into site entries and rewrites the data block in `index.html`.
- `../.github/workflows/sync.yml` - GitHub Action that reruns `build_site.py` whenever this folder changes and commits the updated `index.html`.

Run from the repo root: `python3 sync/build_site.py sync/winter26.raw.json`
Add `--dry-run` to see the change list without writing.
