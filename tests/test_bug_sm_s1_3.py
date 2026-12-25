"""SM-s1-3: an email/domain vault conflict must be flagged ambiguous.

password-organizer/.claude/skills/pw-organize/references/categorization-rules.md
(Conflict Resolution): "If email says personal but domain says business, flag
as ambiguous". Drive apply_rules.py through its CLI and read rules_result.json.
"""

import json

from conftest import PW_SCRIPTS, run_script

# Plain identity format and a spaced separator row, so the base parser reads it.
INTAKE = """# Intake

## Identity
<!-- STATUS: complete -->
- Personal Emails: me@gmail.com
- Business Domains: acme.com

## Vault Categories
<!-- STATUS: complete -->
| Key | Display Name | Description |
| --- | --- | --- |
| personal | Personal | Personal accounts |
| business | Business | Business tools |
| unknown | Unknown | Manual sorting |
"""

ENTRIES = {
    "stats": {"headers": ["Title", "Url", "Username", "Password"]},
    "entries": [
        {
            "_source_file": "export.csv",
            "_row_number": 2,
            "_parsed_domain": "admin.acme.com",
            "_parsed_email": "me@gmail.com",
            "original_row": {
                "Title": "Acme Admin",
                "Url": "https://admin.acme.com",
                "Username": "me@gmail.com",
                "Password": "x",
            },
        }
    ],
}


def test_personal_email_on_business_domain_is_flagged_ambiguous(tmp_path):
    intake = tmp_path / "intake.md"
    intake.write_text(INTAKE)
    entries = tmp_path / "parsed_entries.json"
    entries.write_text(json.dumps(ENTRIES))
    output = tmp_path / "rules_result.json"

    proc = run_script(PW_SCRIPTS / "apply_rules.py", "--entries", entries,
                      "--intake", intake, "--output", output, cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr

    entry = json.loads(output.read_text())["entries"][0]
    assert entry["flag"] == "ambiguous", (
        entry["vault"], entry["method"], entry["confidence"]
    )
