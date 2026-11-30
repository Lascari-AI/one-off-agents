import openpyxl

from conftest import run_script
from test_tax_scripts import VALIDATE, full_data, run_build


def test_validate_rejects_changed_estimated_payment_quarter(tmp_path, full_data):
    json_rel = "out/2025_tax_data.json"
    proc = run_build(tmp_path, json_rel, "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr

    path = tmp_path / "pkg.xlsx"
    workbook = openpyxl.load_workbook(path)
    workbook["Estimated Taxes"]["B4"] = "Q3"
    workbook.save(path)
    workbook.close()

    proc = run_script(VALIDATE, json_rel, "pkg.xlsx", cwd=tmp_path)

    assert proc.returncode == 1, proc.stdout
