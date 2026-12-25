"""Regression test for SM-s1-9.

output-templates.md shows the Summary row 'Est. Taxes (Federal) | ${total}'.
With no IRS payment that total is 0, so the cell must hold 0, not stay blank.
"""

import json

import openpyxl

from conftest import TAX_SCRIPTS, minimal_tax_data, run_script

BUILD = TAX_SCRIPTS / "build_xlsx.py"


def test_summary_federal_estimated_taxes_is_zero_without_irs_payment(tmp_path):
    payments = [
        {"authority": "NY State", "quarter": "Q1", "date_paid": "April 14, 2025", "amount": 300.0},
    ]
    json_path = tmp_path / "tax_data.json"
    json_path.write_text(json.dumps(minimal_tax_data(states="NY", payments=payments)))
    xlsx_path = tmp_path / "out.xlsx"

    result = run_script(BUILD, json_path, xlsx_path, cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    summary = openpyxl.load_workbook(xlsx_path)["Summary"]
    label_row = next(
        r for r in range(1, summary.max_row + 1)
        if summary.cell(row=r, column=1).value == "Est. Taxes (Federal)"
    )
    federal = summary.cell(row=label_row, column=2).value
    assert federal is not None and federal == 0, (
        f"Summary B{label_row} 'Est. Taxes (Federal)' is {federal!r}, expected 0 with no IRS payment"
    )
