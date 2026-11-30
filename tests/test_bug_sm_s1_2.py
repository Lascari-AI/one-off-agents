"""SM-s1-2: the Vault Categories table documented in intake.md must parse fully.

password-organizer/.claude/commands/pw-organize/intake.md shows the table with
a separator row that has no spaces (`|-----|---...|`). parse_intake must keep
every data row, including the first one.
"""

import importlib.util
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "password-organizer/.claude/skills/pw-organize/scripts/apply_rules.py"
)


def _load_apply_rules():
    spec = importlib.util.spec_from_file_location("apply_rules_sm_s1_2", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Table copied from intake.md ("Save as a table:").
INTAKE = """# Intake

## Vault Categories
<!-- STATUS: complete -->
| Key | Display Name | Description |
|-----|-------------|-------------|
| personal | Personal | Personal accounts, entertainment, social media |
| business | Business | SaaS tools, dev tools, business finance |
| clients | Clients | Past client accounts to archive |
| unknown | Unknown | Items needing manual sorting |
"""


def test_documented_vault_table_keeps_first_data_row(tmp_path):
    intake = tmp_path / "intake.md"
    intake.write_text(INTAKE)

    data = _load_apply_rules().parse_intake(intake)

    keys = [vc["key"] for vc in data["vault_categories"]]
    assert keys == ["personal", "business", "clients", "unknown"]
