import json

import openpyxl

from conftest import run_script
from test_tax_scripts import VALIDATE, full_data, run_build


def test_validate_rejects_missing_prior_payment_despite_same_current_payment(tmp_path, full_data):
    taxes = full_data["estimated_taxes"]
    current = taxes["payments"][0]
    taxes["prior_year_payments"] = [{
        "authority": "Oregon",
        "date_paid": current["date_paid"],
        "amount": current["amount"],
    }]
    (tmp_path / "tax.json").write_text(json.dumps(full_data), encoding="utf-8")
    proc = run_build(tmp_path, "tax.json", "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr

    path = tmp_path / "pkg.xlsx"
    workbook = openpyxl.load_workbook(path)
    sheet = workbook["Estimated Taxes"]
    prior_row, = (cell.row for cell in sheet["A"] if cell.value == "Oregon")
    sheet.delete_rows(prior_row)
    workbook.save(path)
    workbook.close()

    proc = run_script(VALIDATE, "tax.json", "pkg.xlsx", cwd=tmp_path)

    assert proc.returncode == 1, proc.stdout
