# tests
Run: `python -B -m pytest -p no:cacheprovider tests -q` (needs openpyxl and pytest). Each script runs as a subprocess in a temp folder.
Snapshots live in `tests/snapshots/`. To regenerate them after a deliberate change, run with `UPDATE_SNAPSHOTS=1` and review the diff.
