"""Regression test for SM-s1-8.

The data rules let `monthly_amount` be a string when the amount varied
(tax-data-schema.md rule 3, tax-package.md rule 3), and merge_sections.py
accepts it. validate_xlsx.py must pass a workbook that build_xlsx.py made
from that valid input.
"""

import json

import openpyxl

from conftest import TAX_SCRIPTS, minimal_tax_data, run_script

BUILD = TAX_SCRIPTS / "build_xlsx.py"
VALIDATE = TAX_SCRIPTS / "validate_xlsx.py"

VARIED = "$80→$120 (varied)"


def test_validate_passes_workbook_with_varied_string_monthly_amount(tmp_path):
    deductions = [{
        "type": "Utilities",
        "vendor": "Test Power Co",
        "monthly_amount": VARIED,
        "annual_total": 1200.0,
        "payment_method": "ACH",
    }]
    json_path = tmp_path / "tax_data.json"
    json_path.write_text(json.dumps(minimal_tax_data(
        states="Texas (no state income tax)", personal_deductions=deductions)))
    xlsx_path = tmp_path / "out.xlsx"

    build = run_script(BUILD, json_path, xlsx_path, cwd=tmp_path)
    assert build.returncode == 0, build.stdout + build.stderr

    wb = openpyxl.load_workbook(xlsx_path)
    assert wb["Personal Deductions"]["C4"].value == VARIED

    validate = run_script(VALIDATE, json_path, xlsx_path, cwd=tmp_path)
    report = json.loads(validate.stdout)
    assert validate.returncode == 0 and report["status"] == "pass", (
        f"validate_xlsx exit {validate.returncode}, report: {json.dumps(report, ensure_ascii=False)}"
    )
