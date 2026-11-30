"""D-5: a user rule's target vault must be checked against the vault keys.

No entry may get a vault that is not a vault key. A case-only mismatch
('Clients' vs 'clients') maps to the matching key. A target that matches
no key is not applied, so the entry keeps vault None.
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
| clients | Clients | Past client accounts |
| unknown | Unknown | Manual sorting |

## Categorization Rules
<!-- STATUS: complete -->
- clientdomain.com → Clients
- foo.com → nowhere
"""

ROWS = [
    {"Title": "Client Portal", "Url": "https://clientdomain.com/login", "Username": "cuser", "Password": "pw"},
    {"Title": "Foo", "Url": "https://foo.com", "Username": "fuser", "Password": "pw"},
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


def test_user_rule_target_is_checked_against_vault_keys(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    with open(source / "export.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Title", "Url", "Username", "Password"])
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

    by_title = {
        e["original_row"]["Title"]: e for e in json.loads(result_path.read_text())["entries"]
    }
    assert by_title["Client Portal"]["vault"] == "clients", (
        "rule target 'Clients' was not mapped to the vault key 'clients'"
    )
    assert by_title["Foo"]["vault"] is None, (
        "rule target 'nowhere' is not a vault key but was applied"
    )
