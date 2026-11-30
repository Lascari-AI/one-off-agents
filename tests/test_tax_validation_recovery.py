import json
import sys
from datetime import datetime

import openpyxl
import pytest

from conftest import run_script
from test_tax_scripts import VALIDATE, load_fixture, run_build


def build_workbook(tmp_path, data):
    (tmp_path / "tax.json").write_text(json.dumps(data), encoding="utf-8")
    proc = run_build(tmp_path, "tax.json", "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr
    return openpyxl.load_workbook(tmp_path / "pkg.xlsx")


@pytest.mark.parametrize("missing_source_quarter", [False, True], ids=["date", "missing"])
def test_validate_reports_quarter_and_amount_errors(tmp_path, missing_source_quarter):
    data = load_fixture("tax_single.json")
    workbook = build_workbook(tmp_path, data)
    sheet = workbook["Estimated Taxes"]
    pasted_date = datetime(2024, 4, 15)
    if missing_source_quarter:
        del data["estimated_taxes"]["payments"][0]["quarter"]
        (tmp_path / "tax.json").write_text(json.dumps(data), encoding="utf-8")
    else:
        sheet["B4"] = pasted_date
    sheet["D4"] = 1
    workbook.save(tmp_path / "pkg.xlsx")
    workbook.close()

    proc = run_script(VALIDATE, "tax.json", "pkg.xlsx", cwd=tmp_path)

    assert proc.returncode == 1, proc.stdout or proc.stderr
    assert proc.stdout, proc.stderr
    report = json.loads(proc.stdout)
    assert report["status"] == "fail"
    quarter, amount = report["errors"]
    assert (quarter["tab"], quarter["cell"], quarter["field"]) == (
        "Estimated Taxes", "B4", "payments[0].quarter"
    )
    if missing_source_quarter:
        assert quarter["actual"] == "Q1"
    else:
        assert quarter["expected"] == "Q1"
        assert datetime.fromisoformat(quarter["actual"]) == pasted_date
    assert amount == {
        "tab": "Estimated Taxes", "cell": "D4", "field": "payments[0].amount",
        "expected": 500, "actual": 1,
    }


@pytest.mark.skipif(sys.platform != "linux", reason="Requires an enforced address-space limit")
@pytest.mark.parametrize("section, missing_field", [
    ("empty", None),
    ("interest", "interest[0].source"),
    ("by_source", "by_source[0].source"),
    ("prior_year_payments", "prior_year_payments[0]"),
])
def test_validate_sparse_workbook_under_memory_limit(tmp_path, section, missing_field):
    data = load_fixture("tax_single.json")
    data["income"]["by_source"] = []
    sheet_name, column, label = "Income", "A", "Sparse source"
    if section == "interest":
        data["income"]["interest"] = [{"source": label, "amount": 25}]
    elif section == "by_source":
        data["income"]["by_source"] = [{"source": label, "annual_total": 25}]
    elif section == "prior_year_payments":
        sheet_name, column, label = "Estimated Taxes", "C", "January 3, 2024"
        data["estimated_taxes"][section] = [{
            "authority": "IRS", "date_paid": label, "amount": 25,
        }]

    workbook = build_workbook(tmp_path, data)
    sheet = workbook[sheet_name]
    if missing_field:
        cell, = (cell for cell in sheet[column] if cell.value == label)
        cell.value = None
    sheet["C1048576"].number_format = "0.00"
    workbook.save(tmp_path / "pkg.xlsx")
    workbook.close()

    limited = tmp_path / "run_limited.py"
    limited.write_text(
        "import os, resource, sys\n"
        "resource.setrlimit(resource.RLIMIT_AS, (128 * 1024**2,) * 2)\n"
        "os.execv(sys.executable, [sys.executable, *sys.argv[1:]])\n",
        encoding="utf-8",
    )
    proc = run_script(limited, VALIDATE, "tax.json", "pkg.xlsx", cwd=tmp_path)

    assert proc.stdout, proc.stderr
    report = json.loads(proc.stdout)
    if missing_field:
        assert proc.returncode == 1, proc.stdout
        assert report["status"] == "fail"
        assert [(error["field"], error["actual"]) for error in report["errors"]] == [
            (missing_field, "NOT FOUND"),
        ]
    else:
        assert proc.returncode == 0, proc.stdout
        assert report == {"status": "pass", "checks": 29, "errors": []}
