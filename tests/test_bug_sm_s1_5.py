"""SM-s1-5: user-defined domain rules must match on domain boundaries.

A rule `- x.com → personal` must catch x.com and sub.x.com, but not
dropbox.com. A bare-word rule such as `- netflix → personal` must still
match an entry by its title.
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
| unknown | Unknown | Manual sorting |

## Categorization Rules
<!-- STATUS: complete -->
- x.com → personal
- bücher.de → personal
- netflix → personal
"""

ROWS = [
    {"Title": "Dropbox", "Url": "https://www.dropbox.com", "Username": "dbuser", "Password": "pw"},
    {"Title": "X", "Url": "https://x.com/home", "Username": "xuser", "Password": "pw"},
    {"Title": "Sub", "Url": "https://sub.x.com", "Username": "subuser", "Password": "pw"},
    {"Title": "Netflix", "Url": "", "Username": "nfuser", "Password": "pw"},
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


def _pipeline(tmp_path, rows=ROWS, url_column="Url"):
    source = tmp_path / "source"
    source.mkdir()
    with open(source / "export.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Title", url_column, "Username", "Password"])
        writer.writeheader()
        writer.writerows(rows)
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
    entries = json.loads(result_path.read_text())["entries"]
    return {e["original_row"]["Title"]: e for e in entries}


def test_domain_rule_matches_on_domain_boundary_only(tmp_path):
    by_title = _pipeline(tmp_path)

    # Kept behavior: these pass at the base.
    assert by_title["X"]["method"] == "rule:user-defined"
    assert by_title["Sub"]["method"] == "rule:user-defined"
    assert by_title["Netflix"]["method"] == "rule:user-defined"
    assert by_title["Netflix"]["vault"] == "personal"

    # Required: rule `x.com` must not catch dropbox.com.
    assert by_title["Dropbox"]["method"] != "rule:user-defined", (
        "rule 'x.com' matched dropbox.com by substring"
    )
    assert by_title["Dropbox"]["vault"] is None

def test_hostname_rules_use_website_host_and_international_domain_boundaries(tmp_path):
    urls = {
        "uppercase": "HTTPS://x.com",
        "relative": "//x.com",
        "unicode": "https://shop.bücher.de",
        "ascii": "https://xn--bcher-kva.de",
        "other": "https://abc-bücher.de",
        "path": "https://example.test/bücher.de",
    }
    rows = [{"Title": name, "Website": url} for name, url in urls.items()]
    entries = _pipeline(tmp_path, rows, "Website")
    matched = {name for name, entry in entries.items() if entry["method"] == "rule:user-defined"}
    assert matched == {"uppercase", "relative", "unicode", "ascii"}
