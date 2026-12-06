# Sheet sync

Keeps the Winter basketball schedule matched to the AD's Google Sheet
("GMC 26-27 Athletics Calendar", tab "Winter 26").

- `winter26.raw.json` - raw cell values copied from the sheet (A1:G200).
- `parse.py` - reads the wall-calendar layout into dated, tagged events.
- `build_site.py` - turns basketball contests into site entries and writes `../winter.js`.
- `../winter.js` - loaded by `index.html` right after its built-in data. It swaps in the
  current Winter basketball entries. Fall, Spring and cross country are untouched.

Run from the repo root: `python3 sync/build_site.py sync/winter26.raw.json`
Add `--dry-run` to see the change list without writing.

If `index.html` is ever rebuilt from the desktop template, keep the line
`<script src="winter.js"></script>` right after the data block's closing `</script>`.
