"""D-4: apply_rules must read the same CSV column aliases as parse_csv.

parse_csv.py accepts Website as a url column and Login as a user column.
A user rule that matches only the Login value of a CSV with columns
Title, Website, Login, Password must match after parse_csv -> apply_rules.
"""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = (
    Path(__file__).resolve().parent.parent
    / "password-organizer/.claude/skills/pw-organize/scripts"
)

INTAKE = """# Intake

## Identity
<!-- STATUS: complete -->
- Personal Emails: me@gmail.com

## Vault Categories
<!-- STATUS: complete -->
| Key | Display Name | Description |
| --- | --- | --- |
| personal | Personal | Personal accounts |
| business | Business | Business tools |
| unknown | Unknown | Manual sorting |

## Categorization Rules
<!-- STATUS: complete -->
- ops-team-7 → business
"""

HEADERS = ["Title", "Website", "Login", "Password"]
ROWS = [
    {"Title": "Portal", "Website": "https://portal.example.org/sign-in", "Login": "ops-team-7", "Password": "pw"},
]


def _run(script, args, tmp_path):
    env = dict(os.environ, HOME=str(tmp_path))
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result


def test_user_rule_sees_login_alias_column(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    with open(source / "export.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(ROWS)
    intake = tmp_path / "intake.md"
    intake.write_text(INTAKE)
    parsed = tmp_path / "parsed_entries.json"
    result_path = tmp_path / "rules_result.json"

    _run("parse_csv.py", ["--source-dir", str(source), "--output", str(parsed)], tmp_path)
    _run(
        "apply_rules.py",
        ["--entries", str(parsed), "--intake", str(intake), "--output", str(result_path)],
        tmp_path,
    )

    (entry,) = json.loads(result_path.read_text())["entries"]
    assert entry["original_row"]["Login"] == "ops-team-7"
    assert entry["vault"] == "business", (
        "user rule on the Login value did not match: apply_rules ignores the Login alias"
    )
    assert entry["method"] == "rule:user-defined"


def test_summary_uses_nonempty_title_alias(tmp_path):
    reviewed = tmp_path / "reviewed.json"
    reviewed.write_text(json.dumps({
        "stats": {"headers": ["Title", "title"]},
        "entries": [{"vault": "_excluded", "original_row": {"Title": "", "title": "Recovered title"}}],
    }))
    output = tmp_path / "output"
    _run("build_export_csvs.py", ["--reviewed", str(reviewed), "--output-dir", str(output)], tmp_path)
    assert "- Recovered title" in (output / "summary.md").read_text().splitlines()
