"""Regression test for SM-s1-8.

The data rules let `monthly_amount` be a string when the amount varied
(tax-data-schema.md rule 3, tax-package.md rule 3), and merge_sections.py
accepts it. validate_xlsx.py must pass a workbook that build_xlsx.py made
from that valid input.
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
VALIDATE = SCRIPTS / "validate_xlsx.py"

VARIED = "$80→$120 (varied)"


def minimal_tax_data(personal_deductions):
    return {
        "meta": {"year": 2025, "generated_at": "2026-02-25T14:30:00", "source_files": []},
        "summary": {
            "filer": {
                "name": "Test Filer",
                "business": "Test LLC",
                "entity": "Single-member LLC",
                "states": "Texas (no state income tax)",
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
        "personal_deductions": personal_deductions,
        "home_office": {"locations": [], "notes": []},
        "estimated_taxes": {"payments": [], "prior_year_payments": [], "notes": []},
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


def test_validate_passes_workbook_with_varied_string_monthly_amount(tmp_path):
    deductions = [{
        "type": "Utilities",
        "vendor": "Test Power Co",
        "monthly_amount": VARIED,
        "annual_total": 1200.0,
        "payment_method": "ACH",
    }]
    json_path = tmp_path / "tax_data.json"
    json_path.write_text(json.dumps(minimal_tax_data(deductions)))
    xlsx_path = tmp_path / "out.xlsx"

    build = run_script(BUILD, [json_path, xlsx_path], tmp_path)
    assert build.returncode == 0, build.stdout + build.stderr

    wb = openpyxl.load_workbook(xlsx_path)
    assert wb["Personal Deductions"]["C4"].value == VARIED

    validate = run_script(VALIDATE, [json_path, xlsx_path], tmp_path)
    report = json.loads(validate.stdout)
    assert validate.returncode == 0 and report["status"] == "pass", (
        f"validate_xlsx exit {validate.returncode}, report: {json.dumps(report, ensure_ascii=False)}"
    )
