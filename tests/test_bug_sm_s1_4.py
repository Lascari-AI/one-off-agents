"""SM-s1-4: a re-export must not leave stale vault CSVs in the output folder.

build_export_csvs.py writes one CSV per vault in reviewed.json. When a
re-review empties a vault and the export runs again into the same folder,
the old CSV for that vault must be gone, so validate_export.py passes.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = (
    Path(__file__).resolve().parent.parent
    / "password-organizer/.claude/skills/pw-organize/scripts"
)

HEADERS = ["Title", "Url", "Username", "Password"]


def _run(script, args, tmp_path):
    env = dict(os.environ, HOME=str(tmp_path))
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )


def _entry(title, vault):
    return {
        "original_row": {
            "Title": title,
            "Url": f"https://{title.lower()}.example",
            "Username": f"{title.lower()}-user",
            "Password": "pw",
        },
        "vault": vault,
        "method": "rule:user-defined",
    }


def _write_reviewed(path, entries):
    path.write_text(
        json.dumps(
            {
                "stats": {"headers": HEADERS},
                "vault_categories": [
                    {"key": "personal", "display_name": "Personal", "description": ""},
                    {"key": "unknown", "display_name": "Unknown", "description": ""},
                ],
                "entries": entries,
            }
        )
    )


def test_reexport_after_rereview_removes_stale_vault_csv(tmp_path):
    reviewed = tmp_path / "reviewed.json"
    out_dir = tmp_path / "output"
    export_args = ["--reviewed", str(reviewed), "--output-dir", str(out_dir)]

    _write_reviewed(reviewed, [_entry("Alpha", "personal"), _entry("Beta", "unknown")])
    first = _run("build_export_csvs.py", export_args, tmp_path)
    assert first.returncode == 0, first.stderr
    assert (out_dir / "unknown.csv").exists()

    # Re-review: Beta moves to personal, so no entry is left in unknown.
    _write_reviewed(reviewed, [_entry("Alpha", "personal"), _entry("Beta", "personal")])
    second = _run("build_export_csvs.py", export_args, tmp_path)
    assert second.returncode == 0, second.stderr

    assert not (out_dir / "unknown.csv").exists(), (
        "stale unknown.csv left from the first export"
    )

    validate = _run("validate_export.py", export_args, tmp_path)
    report = json.loads(validate.stdout)
    assert report["status"] == "pass", report["errors"]


def test_reexport_preserves_replaced_csv_and_private_mode(tmp_path):
    reviewed = tmp_path / "reviewed.json"
    output = tmp_path / "output"
    args = ["--reviewed", str(reviewed), "--output-dir", str(output)]
    _write_reviewed(reviewed, [_entry("Alpha", "personal"), _entry("Beta", "unknown")])
    assert _run("build_export_csvs.py", args, tmp_path).returncode == 0
    retired = output / "unknown.csv"
    retired.write_bytes(b"user backup\n")
    active = output / "personal.csv"
    active.chmod(0o640)
    _write_reviewed(reviewed, [_entry("Alpha", "personal")])
    assert _run("build_export_csvs.py", args, tmp_path).returncode == 0
    assert retired.read_bytes() == b"user backup\n"
    assert active.stat().st_mode & 0o777 == 0o640
