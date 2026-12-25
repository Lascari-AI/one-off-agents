"""validate_xlsx.py must hold what package.md promises in Step 7, Validate:

- "Every data cell in the xlsx matches the JSON"
- "Row counts match (no missing or extra rows)"
- "Totals from SUM formulas match expected sums"

An unchanged workbook from build_xlsx.py must pass. The workbooks here hold no
calculated totals, because the build runs without LibreOffice, so a test
writes the total that it needs.
"""

import json

import openpyxl
import pytest

from conftest import run_script
from test_tax_scripts import VALIDATE, load_fixture, run_build


def build(tmp_path, data):
    (tmp_path / "tax.json").write_text(json.dumps(data), encoding="utf-8")
    proc = run_build(tmp_path, "tax.json", "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr


def report(tmp_path):
    proc = run_script(VALIDATE, "tax.json", "pkg.xlsx", cwd=tmp_path)
    assert proc.stdout, proc.stderr
    result = json.loads(proc.stdout)
    assert proc.returncode == (0 if result["status"] == "pass" else 1)
    return result


def full_data():
    """One item or more on every tab, in the shape that merge_sections.py writes."""
    data = load_fixture("tax_single.json")
    data["summary"]["cpa_questions"] = ["ASK CPA: Example question?"]
    data["summary"]["cpa_notes"] = ["NOTE: Example note."]
    data["income"]["interest"] = [{"source": "Example Bank", "amount": 10}]
    data["business_expenses"]["one_time"] = [
        {"date": "1/2", "vendor": "Example Shop", "amount": 50, "category": "Supplies", "description": "Desk"}]
    data["business_expenses"]["excluded"] = [
        {"date": "1/3", "payee": "Example Shop", "amount": 50, "notes": "Personal"}]
    data["personal_deductions"] = [
        {"type": "Rent", "vendor": "Example Landlord", "monthly_amount": 100, "annual_total": 1200,
         "payment_method": "ACH", "notes": "Example"}]
    data["estimated_taxes"]["prior_year_payments"] = [
        {"authority": "IRS", "date_paid": "January 3, 2024", "amount": 70, "notes": "Example"}]
    data["health_insurance"] = [
        {"provider": "Example Plan", "monthly_premium": 40, "start_month": "January", "end_month": "March",
         "months": 3, "annual_total": 120, "payment_method": "ACH", "notes": ["Example"]}]
    data["retirement"]["contributions"] = [
        {"account_type": "Roth IRA", "institution": "Example Fund", "amount": 30, "date": "May 1, 2024",
         "tax_year": "2024"}]
    return data


@pytest.mark.parametrize("name", ["Example Bank", "Example Bank\r\n(1099-INT)"], ids=["plain", "two-lines"])
@pytest.mark.parametrize("section, amount", [("interest", "amount"), ("by_source", "annual_total")])
def test_items_with_the_same_source_name_each_match_their_own_row(tmp_path, section, amount, name):
    data = load_fixture("tax_single.json")
    data["income"][section] = [{"source": name, amount: 10}, {"source": name, amount: 20}]
    build(tmp_path, data)

    assert report(tmp_path)["errors"] == []


def label_cell(sheet, label, column):
    row, = (cell.row for cell in sheet["A"] if cell.value == label)
    return sheet.cell(row=row, column=column)


@pytest.mark.parametrize("tab, label, column, total", [
    ("Income", "TOTAL", 2, 2500.75),
    ("Business Expenses", "Recurring Subtotal", 4, 120),
    ("Business Expenses", "One-Time Subtotal", 3, 50),
    ("Personal Deductions", "TOTAL", 4, 1200),
    ("Estimated Taxes", "IRS Total", 4, 500),
    ("Estimated Taxes", "GRAND TOTAL", 4, 500),
    ("Health Insurance", "TOTAL", 6, 120),
    ("Retirement", "TOTAL", 3, 30),
    ("Summary", "Gross Business Income", 2, 2500.75),
    ("Summary", "Business Expenses", 2, 170),
])
def test_calculated_total_must_match_the_source(tmp_path, tab, label, column, total):
    build(tmp_path, full_data())
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    cell = label_cell(workbook[tab], label, column)

    cell.value = total
    workbook.save(tmp_path / "pkg.xlsx")
    assert report(tmp_path)["errors"] == []

    cell.value = round(total + 0.01, 2)
    workbook.save(tmp_path / "pkg.xlsx")
    error, = report(tmp_path)["errors"]
    assert (error["tab"], error["cell"], error["expected"], error["actual"]) == (
        tab, cell.coordinate, total, cell.value)


def test_missing_excluded_row_is_reported_beside_an_equal_one_time_expense(tmp_path):
    build(tmp_path, full_data())
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    sheet = workbook["Business Expenses"]
    _, excluded_row = (cell.row for cell in sheet["B"] if cell.value == "Example Shop")
    sheet.delete_rows(excluded_row)
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["field"], error["actual"]) == ("excluded[0].payee", "NOT FOUND")


@pytest.mark.parametrize("tab, after", [
    ("Estimated Taxes", "IRS"), ("Retirement", None), ("Health Insurance", "Example Plan"),
    ("Business Expenses", None), ("Summary", None),
])
def test_extra_row_is_reported(tmp_path, tab, after):
    build(tmp_path, full_data())
    assert report(tmp_path)["errors"] == []
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    sheet = workbook[tab]
    # Directly below the item when a blank row follows it, else below the last row.
    row = next((c.row + 1 for c in sheet["A"] if c.value == after), sheet.max_row + 1) if after else sheet.max_row + 1
    for column, value in enumerate(["IRS", "Q2", "June 15, 2024", 777], start=1):
        sheet.cell(row=row, column=column, value=value)
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["tab"], error["cell"], error["field"]) == (tab, f"A{row}", "unexpected_rows")


@pytest.mark.parametrize("tab, cell", [
    ("Summary", "B4"), ("Income", "C4"),
    ("Business Expenses", "B5"), ("Business Expenses", "E5"), ("Business Expenses", "E10"),
    ("Personal Deductions", "F4"), ("Home Office", "B7"),
    ("Estimated Taxes", "C4"), ("Health Insurance", "D4"), ("Retirement", "E4"),
])
def test_changed_data_cell_is_reported(tmp_path, tab, cell):
    build(tmp_path, full_data())
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    assert workbook[tab][cell].value is not None
    workbook[tab][cell] = "changed"
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["tab"], error["cell"], error["actual"]) == (tab, cell, "changed")


@pytest.mark.parametrize("tab", ["Income", "Business Expenses", "Personal Deductions", "Estimated Taxes",
                                 "Home Office", "Health Insurance", "Retirement", "Summary"])
def test_row_between_title_and_heading_is_reported(tmp_path, tab):
    build(tmp_path, full_data())
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    workbook[tab]["A2"] = "Example"
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["tab"], error["cell"], error["field"]) == (tab, "A2", "unexpected_rows")


def test_deduction_type_can_equal_the_total_label(tmp_path):
    data = full_data()
    data["personal_deductions"][0]["type"] = "TOTAL"
    build(tmp_path, data)

    assert report(tmp_path)["errors"] == []


def test_payment_authority_can_hold_a_line_break(tmp_path):
    data = full_data()
    data["estimated_taxes"]["payments"][0]["authority"] = "New\r\nYork"
    build(tmp_path, data)

    assert report(tmp_path)["errors"] == []


@pytest.mark.parametrize("provider", ["TOTAL Health", "TOTAL"])
def test_missing_total_row_is_reported_beside_a_similar_item(tmp_path, provider):
    data = full_data()
    data["health_insurance"][0].update(provider=provider, notes=[])
    build(tmp_path, data)
    assert report(tmp_path)["errors"] == []
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    workbook["Health Insurance"].delete_rows(6)
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["tab"], error["field"], error["actual"]) == ("Health Insurance", "total", "NOT FOUND")


@pytest.mark.parametrize("amount, changed", [(600000000000.06, 600000000000.07), (1, True)])
def test_wrong_amount_is_reported_for_large_and_logical_values(tmp_path, amount, changed):
    data = full_data()
    data["income"]["monthly"][0]["amount"] = amount
    build(tmp_path, data)
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    workbook["Income"]["B4"] = changed
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["cell"], error["expected"], error["actual"]) == ("B4", amount, changed)


def test_square_feet_with_many_digits_match(tmp_path):
    data = full_data()
    data["home_office"]["locations"][0]["office_sqft"] = 10.1 * 10.1
    build(tmp_path, data)

    assert report(tmp_path)["errors"] == []


@pytest.mark.parametrize("tab, cell", [("Estimated Taxes", "A4"), ("Income", "C4")])
def test_added_space_in_text_is_reported(tmp_path, tab, cell):
    build(tmp_path, full_data())
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    workbook[tab][cell] = workbook[tab][cell].value + " "
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["tab"], error["cell"]) == (tab, cell)


def test_small_change_in_square_feet_is_reported(tmp_path):
    build(tmp_path, full_data())
    workbook = openpyxl.load_workbook(tmp_path / "pkg.xlsx")
    workbook["Home Office"]["B6"] = 1000.0000005
    workbook.save(tmp_path / "pkg.xlsx")

    error, = report(tmp_path)["errors"]
    assert (error["cell"], error["field"]) == ("B6", "locations[0].home_sqft")


@pytest.mark.parametrize("section, items, amount", [
    ("income", "monthly", "amount"), ("income", "interest", "amount"),
    ("estimated_taxes", "payments", "amount"), ("retirement", "contributions", "amount"),
])
def test_text_amount_in_the_source_gives_a_report(tmp_path, section, items, amount):
    data = full_data()
    build(tmp_path, data)
    data[section][items][0][amount] = str(data[section][items][0][amount])
    (tmp_path / "tax.json").write_text(json.dumps(data), encoding="utf-8")

    assert f"{items}[0].{amount}" in [error["field"] for error in report(tmp_path)["errors"]]
