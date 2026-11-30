"""Regression test for SM-s1-9.

output-templates.md shows the Summary row 'Est. Taxes (Federal) | ${total}'.
With no IRS payment that total is 0, so the cell must hold 0, not stay blank.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import openpyxl

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "tax-prep" / ".claude" / "skills" / "cpa-tax-prep" / "scripts"
BUILD = SCRIPTS / "build_xlsx.py"


def minimal_tax_data(payments):
    return {
        "meta": {"year": 2025, "generated_at": "2026-02-25T14:30:00", "source_files": []},
        "summary": {
            "filer": {
                "name": "Test Filer",
                "business": "Test LLC",
                "entity": "Single-member LLC",
                "states": "NY",
                "address": "1 Test St",
            },
            "cpa_questions": [],
            "cpa_notes": [],
        },
        "income": {
            "monthly": [{"month": "January", "amount": 1000.0, "sources": "Test"}],
            "by_source": [],
            "interest": [],
        },
        "business_expenses": {"recurring": [], "one_time": [], "excluded": []},
        "personal_deductions": [],
        "home_office": {"locations": [], "notes": []},
        "estimated_taxes": {"payments": payments, "prior_year_payments": [], "notes": []},
        "health_insurance": [],
        "retirement": {"contributions": [], "notes": []},
    }


def run_script(script, args, tmp_path):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = dict(os.environ)
    env.update({"HOME": str(home), "TMPDIR": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"})
    return subprocess.run(
        [sys.executable, "-B", str(script), *[str(a) for a in args]],
        capture_output=True, text=True, timeout=180, env=env, cwd=str(tmp_path),
    )


def test_summary_federal_estimated_taxes_is_zero_without_irs_payment(tmp_path):
    payments = [
        {"authority": "NY State", "quarter": "Q1", "date_paid": "April 14, 2025", "amount": 300.0},
    ]
    json_path = tmp_path / "tax_data.json"
    json_path.write_text(json.dumps(minimal_tax_data(payments)))
    xlsx_path = tmp_path / "out.xlsx"

    result = run_script(BUILD, [json_path, xlsx_path], tmp_path)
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
