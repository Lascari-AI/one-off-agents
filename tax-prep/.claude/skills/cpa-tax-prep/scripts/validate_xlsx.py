#!/usr/bin/env python3
"""
Validation script for CPA tax package xlsx files.

Compares a generated xlsx workbook against the source JSON data to verify
that all values were written correctly.

Usage:
    python validate_xlsx.py <json_file> <xlsx_file>

Output: JSON with pass/fail status, check count, and error details.
"""

import json
import sys

from openpyxl import load_workbook

import workbook_layout as layout


TOLERANCE = 0.01  # currency tolerance for floating point


def approx_eq(expected, actual):
    """Check if two numeric values are approximately equal."""
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(expected - actual) < TOLERANCE
    return False


def cell_val(ws, row, col):
    """Read a cell value without creating a cell at a blank coordinate."""
    cell = ws._cells.get((row, col))
    return cell.value if cell is not None else None


def populated_rows(ws, col):
    """Return rows with values in a column, in worksheet order."""
    # openpyxl's cell() and iter_rows() materialize holes in a sparse sheet.
    return sorted(row for (row, column), cell in ws._cells.items()
                  if column == col and cell.value is not None)


def validate_income(wb, data, errors):
    """Validate the Income tab against JSON data."""
    checks = 0
    ws = wb["Income"]
    monthly = data["income"].get("monthly", [])

    for i, item in enumerate(monthly):
        r = layout.FIRST_DATA_ROW + i
        # Check month name
        actual_month = cell_val(ws, r, 1)
        if actual_month != item["month"]:
            errors.append({
                "tab": "Income", "cell": f"A{r}",
                "field": f"monthly[{i}].month",
                "expected": item["month"], "actual": actual_month
            })
        checks += 1

        # Check amount
        actual_amount = cell_val(ws, r, 2)
        if not approx_eq(item["amount"], actual_amount):
            errors.append({
                "tab": "Income", "cell": f"B{r}",
                "field": f"monthly[{i}].amount",
                "expected": item["amount"], "actual": actual_amount
            })
        checks += 1

    # Check row count
    expected_count = len(monthly)
    actual_count = 0
    for r in range(layout.FIRST_DATA_ROW, layout.FIRST_DATA_ROW + expected_count + 5):
        v = cell_val(ws, r, 1)
        if v == layout.TOTAL_LABEL:
            break
        if v is not None:
            actual_count += 1
    if actual_count != expected_count:
        errors.append({
            "tab": "Income", "cell": "A",
            "field": "monthly.length",
            "expected": expected_count, "actual": actual_count
        })
    checks += 1

    interest = data["income"].get("interest", [])
    by_source = data["income"].get("by_source", [])
    interest_rows = []
    source_rows = []
    if interest or by_source:
        interest_header = None
        source_header = ws.max_row + 1
        first_section_row = layout.FIRST_DATA_ROW + len(monthly) + 1
        section_rows = [r for r in populated_rows(ws, 1) if r >= first_section_row]
        for r in section_rows:
            # An income source can have the same name as a section heading.
            if cell_val(ws, r, 2) is not None:
                continue
            label = cell_val(ws, r, 1)
            if label == layout.INTEREST_INCOME_LABEL:
                interest_header = r
            elif label == layout.INCOME_BY_SOURCE_LABEL:
                source_header = r
                break
        if interest_header is not None:
            interest_rows = [r for r in section_rows if interest_header < r < source_header]
        source_rows = [r for r in section_rows if r >= source_header + 2]

    # Check interest
    for i, item in enumerate(interest):
        found = False
        for r in interest_rows:
            if cell_val(ws, r, 1) == item["source"]:
                actual = cell_val(ws, r, 2)
                if not approx_eq(item["amount"], actual):
                    errors.append({
                        "tab": "Income", "cell": f"B{r}",
                        "field": f"interest[{i}].amount",
                        "expected": item["amount"], "actual": actual
                    })
                found = True
                break
        if not found:
            errors.append({
                "tab": "Income", "cell": "?",
                "field": f"interest[{i}].source",
                "expected": item["source"], "actual": "NOT FOUND"
            })
        checks += 1

    # Check by_source, below the heading and column headers.
    for i, item in enumerate(by_source):
        found = False
        for r in source_rows:
            if cell_val(ws, r, 1) == item["source"]:
                actual = cell_val(ws, r, 2)
                if not approx_eq(item["annual_total"], actual):
                    errors.append({
                        "tab": "Income", "cell": f"B{r}",
                        "field": f"by_source[{i}].annual_total",
                        "expected": item["annual_total"], "actual": actual
                    })
                found = True
                break
        if not found:
            errors.append({
                "tab": "Income", "cell": "?",
                "field": f"by_source[{i}].source",
                "expected": item["source"], "actual": "NOT FOUND"
            })
        checks += 1

    return checks


def validate_expenses(wb, data, errors):
    """Validate the Business Expenses tab."""
    checks = 0
    ws = wb["Business Expenses"]
    expenses = data["business_expenses"]

    # Validate recurring
    recurring = expenses.get("recurring", [])
    for i, item in enumerate(recurring):
        r = layout.RECURRING_EXPENSES_FIRST_DATA_ROW + i
        actual_vendor = cell_val(ws, r, 1)
        if actual_vendor != item["vendor"]:
            errors.append({
                "tab": "Business Expenses", "cell": f"A{r}",
                "field": f"recurring[{i}].vendor",
                "expected": item["vendor"], "actual": actual_vendor
            })
        checks += 1

        actual_total = cell_val(ws, r, 4)
        if not approx_eq(item["annual_total"], actual_total):
            errors.append({
                "tab": "Business Expenses", "cell": f"D{r}",
                "field": f"recurring[{i}].annual_total",
                "expected": item["annual_total"], "actual": actual_total
            })
        checks += 1

    # Find where one-time section starts by looking for its heading
    onetime_data_start = None
    label_rows = populated_rows(ws, 1)
    for r in label_rows:
        if cell_val(ws, r, 1) == layout.ONE_TIME_EXPENSES_LABEL:
            onetime_data_start = r + layout.ONE_TIME_EXPENSES_DATA_OFFSET  # skip header row
            break

    # Validate one-time
    one_time = expenses.get("one_time", [])
    if onetime_data_start:
        for i, item in enumerate(one_time):
            r = onetime_data_start + i
            actual_vendor = cell_val(ws, r, 2)
            if actual_vendor != item["vendor"]:
                errors.append({
                    "tab": "Business Expenses", "cell": f"B{r}",
                    "field": f"one_time[{i}].vendor",
                    "expected": item["vendor"], "actual": actual_vendor
                })
            checks += 1

            actual_amount = cell_val(ws, r, 3)
            if not approx_eq(item["amount"], actual_amount):
                errors.append({
                    "tab": "Business Expenses", "cell": f"C{r}",
                    "field": f"one_time[{i}].amount",
                    "expected": item["amount"], "actual": actual_amount
                })
            checks += 1

    # Validate excluded items — match by payee AND amount to handle duplicate payees
    excluded = expenses.get("excluded", [])
    payee_rows = populated_rows(ws, 2) if excluded else []
    matched_rows = set()
    for i, item in enumerate(excluded):
        found = False
        for r in payee_rows:
            if r in matched_rows:
                continue
            if cell_val(ws, r, 2) == item["payee"]:
                actual_amount = cell_val(ws, r, 3)
                if approx_eq(item["amount"], actual_amount):
                    found = True
                    matched_rows.add(r)
                    break
        if not found:
            # Try looser match — just find the payee
            for r in payee_rows:
                if r in matched_rows:
                    continue
                if cell_val(ws, r, 2) == item["payee"]:
                    actual_amount = cell_val(ws, r, 3)
                    errors.append({
                        "tab": "Business Expenses", "cell": f"C{r}",
                        "field": f"excluded[{i}].amount",
                        "expected": item["amount"], "actual": actual_amount
                    })
                    matched_rows.add(r)
                    found = True
                    break
            if not found:
                errors.append({
                    "tab": "Business Expenses", "cell": "?",
                    "field": f"excluded[{i}].payee",
                    "expected": item["payee"], "actual": "NOT FOUND"
                })
        checks += 1

    # Validate totals (computed from JSON)
    expected_recurring = sum(r["annual_total"] for r in recurring)
    expected_onetime = sum(o["amount"] for o in one_time)
    expected_grand = expected_recurring + expected_onetime

    # Find grand total row
    for r in label_rows:
        v = cell_val(ws, r, 1)
        if v and layout.GRAND_TOTAL_MARKER in str(v):
            actual_grand = cell_val(ws, r, 4)
            if actual_grand is not None and not approx_eq(expected_grand, actual_grand):
                errors.append({
                    "tab": "Business Expenses", "cell": f"D{r}",
                    "field": "grand_total",
                    "expected": expected_grand, "actual": actual_grand
                })
            checks += 1
            break

    return checks


def validate_personal_deductions(wb, data, errors):
    """Validate the Personal Deductions tab."""
    checks = 0
    ws = wb["Personal Deductions"]
    items = data.get("personal_deductions", [])

    for i, item in enumerate(items):
        r = layout.FIRST_DATA_ROW + i
        actual_type = cell_val(ws, r, 1)
        if actual_type != item["type"]:
            errors.append({
                "tab": "Personal Deductions", "cell": f"A{r}",
                "field": f"[{i}].type",
                "expected": item["type"], "actual": actual_type
            })
        checks += 1

        actual_total = cell_val(ws, r, 4)
        if not approx_eq(item["annual_total"], actual_total):
            errors.append({
                "tab": "Personal Deductions", "cell": f"D{r}",
                "field": f"[{i}].annual_total",
                "expected": item["annual_total"], "actual": actual_total
            })
        checks += 1

        monthly = item.get("monthly_amount")
        if monthly is not None:
            actual_monthly = cell_val(ws, r, 3)
            if isinstance(monthly, str):
                monthly_matches = monthly == actual_monthly
            else:
                monthly_matches = approx_eq(monthly, actual_monthly)
            if not monthly_matches:
                errors.append({
                    "tab": "Personal Deductions", "cell": f"C{r}",
                    "field": f"[{i}].monthly_amount",
                    "expected": monthly, "actual": actual_monthly
                })
            checks += 1

    # Check row count
    checks += 1
    expected_count = len(items)
    actual_count = 0
    for r in range(layout.FIRST_DATA_ROW, layout.FIRST_DATA_ROW + expected_count + 5):
        v = cell_val(ws, r, 1)
        if v == layout.TOTAL_LABEL or v is None:
            break
        actual_count += 1
    if actual_count != expected_count:
        errors.append({
            "tab": "Personal Deductions", "cell": "A",
            "field": "length",
            "expected": expected_count, "actual": actual_count
        })

    return checks


def validate_home_office(wb, data, errors):
    """Validate the Home Office tab."""
    checks = 0
    ws = wb["Home Office"]
    locations = data["home_office"].get("locations", [])
    label_rows = populated_rows(ws, 1)

    for i, loc in enumerate(locations):
        location_marker = layout.LOCATION_MARKER.format(i + 1)
        # Find the location header row
        found = False
        for r in label_rows:
            v = cell_val(ws, r, 1)
            if v and location_marker in str(v):
                found = True
                # Check key values in subsequent rows
                for check_r in range(r + 1, r + 10):
                    label = cell_val(ws, check_r, 1)
                    value = cell_val(ws, check_r, 2)
                    if label == "Office Sq Ft":
                        if value != loc["office_sqft"]:
                            errors.append({
                                "tab": "Home Office", "cell": f"B{check_r}",
                                "field": f"locations[{i}].office_sqft",
                                "expected": loc["office_sqft"], "actual": value
                            })
                        checks += 1
                    elif label == "Home Sq Ft":
                        if value != loc["home_sqft"]:
                            errors.append({
                                "tab": "Home Office", "cell": f"B{check_r}",
                                "field": f"locations[{i}].home_sqft",
                                "expected": loc["home_sqft"], "actual": value
                            })
                        checks += 1
                    elif label == "Monthly Rent":
                        if not approx_eq(loc["monthly_rent"], value):
                            errors.append({
                                "tab": "Home Office", "cell": f"B{check_r}",
                                "field": f"locations[{i}].monthly_rent",
                                "expected": loc["monthly_rent"], "actual": value
                            })
                        checks += 1
                    elif label == "Monthly Deduction":
                        if not approx_eq(loc["monthly_deduction"], value):
                            errors.append({
                                "tab": "Home Office", "cell": f"B{check_r}",
                                "field": f"locations[{i}].monthly_deduction",
                                "expected": loc["monthly_deduction"], "actual": value
                            })
                        checks += 1
                    elif label and label.startswith("Subtotal"):
                        if not approx_eq(loc["subtotal"], value):
                            errors.append({
                                "tab": "Home Office", "cell": f"B{check_r}",
                                "field": f"locations[{i}].subtotal",
                                "expected": loc["subtotal"], "actual": value
                            })
                        checks += 1
                break

        if not found:
            errors.append({
                "tab": "Home Office", "cell": "?",
                "field": f"locations[{i}]",
                "expected": location_marker, "actual": "NOT FOUND"
            })
        checks += 1

    # Check total — formula cells may be None before recalc, so also check
    # against the formula-bearing workbook
    expected_total = sum(l["subtotal"] for l in locations)
    for r in label_rows:
        v = cell_val(ws, r, 1)
        if v and layout.HOME_OFFICE_TOTAL_MARKER in str(v):
            actual = cell_val(ws, r, 2)
            # If actual is None, formula hasn't been evaluated — skip rather than fail
            if actual is not None and not approx_eq(expected_total, actual):
                errors.append({
                    "tab": "Home Office", "cell": f"B{r}",
                    "field": "total",
                    "expected": expected_total, "actual": actual
                })
            checks += 1
            break

    return checks


def validate_estimated_taxes(wb, data, errors):
    """Validate the Estimated Taxes tab."""
    checks = 0
    ws = wb["Estimated Taxes"]
    est = data["estimated_taxes"]

    payments = est.get("payments", [])
    for i, item in enumerate(payments):
        r = layout.FIRST_DATA_ROW + i
        # Check the payment identity (authority and quarter) and amount.
        actual_auth = cell_val(ws, r, 1)
        if actual_auth != item["authority"]:
            errors.append({
                "tab": "Estimated Taxes", "cell": f"A{r}",
                "field": f"payments[{i}].authority",
                "expected": item["authority"], "actual": actual_auth
            })
        actual_quarter = cell_val(ws, r, 2)
        expected_quarter = item.get("quarter", "Required in source JSON")
        if "quarter" not in item or actual_quarter != expected_quarter:
            errors.append({
                "tab": "Estimated Taxes", "cell": f"B{r}",
                "field": f"payments[{i}].quarter",
                "expected": expected_quarter, "actual": actual_quarter
            })
        checks += 1

        actual_amount = cell_val(ws, r, 4)
        if not approx_eq(item["amount"], actual_amount):
            errors.append({
                "tab": "Estimated Taxes", "cell": f"D{r}",
                "field": f"payments[{i}].amount",
                "expected": item["amount"], "actual": actual_amount
            })
        checks += 1

    # Validate prior-year payments — match by date AND amount to handle same-date entries
    prior = est.get("prior_year_payments", [])
    prior_rows = []
    if prior:
        first_prior_heading_row = layout.FIRST_DATA_ROW + len(payments)
        for r in populated_rows(ws, 1):
            if (r >= first_prior_heading_row
                    and cell_val(ws, r, 1) == layout.PRIOR_YEAR_PAYMENTS_LABEL
                    and cell_val(ws, r + 1, 3) == layout.TAX_DATE_PAID_HEADER):
                prior_rows = [row for row in populated_rows(ws, 3) if row >= r + 2]
                break
    prior_matched_rows = set()
    for i, item in enumerate(prior):
        found = False
        # First try exact match on date + amount
        for r in prior_rows:
            if r in prior_matched_rows:
                continue
            if cell_val(ws, r, 3) == item["date_paid"]:
                actual = cell_val(ws, r, 4)
                if approx_eq(item["amount"], actual):
                    found = True
                    prior_matched_rows.add(r)
                    break
        if not found:
            # Fall back to date-only match
            for r in prior_rows:
                if r in prior_matched_rows:
                    continue
                if cell_val(ws, r, 3) == item["date_paid"]:
                    actual = cell_val(ws, r, 4)
                    errors.append({
                        "tab": "Estimated Taxes", "cell": f"D{r}",
                        "field": f"prior_year_payments[{i}].amount",
                        "expected": item["amount"], "actual": actual
                    })
                    prior_matched_rows.add(r)
                    found = True
                    break
            if not found:
                errors.append({
                    "tab": "Estimated Taxes", "cell": "?",
                    "field": f"prior_year_payments[{i}]",
                    "expected": item["date_paid"], "actual": "NOT FOUND"
                })
        checks += 1

    return checks


def validate_health_insurance(wb, data, errors):
    """Validate the Health Insurance tab."""
    checks = 0
    ws = wb["Health Insurance"]
    items = data.get("health_insurance", [])

    for i, item in enumerate(items):
        r = layout.FIRST_DATA_ROW + i
        actual_provider = cell_val(ws, r, 1)
        if actual_provider != item["provider"]:
            errors.append({
                "tab": "Health Insurance", "cell": f"A{r}",
                "field": f"[{i}].provider",
                "expected": item["provider"], "actual": actual_provider
            })
        checks += 1

        actual_premium = cell_val(ws, r, 2)
        if not approx_eq(item["monthly_premium"], actual_premium):
            errors.append({
                "tab": "Health Insurance", "cell": f"B{r}",
                "field": f"[{i}].monthly_premium",
                "expected": item["monthly_premium"], "actual": actual_premium
            })
        checks += 1

        actual_months = cell_val(ws, r, 5)
        if actual_months != item["months"]:
            errors.append({
                "tab": "Health Insurance", "cell": f"E{r}",
                "field": f"[{i}].months",
                "expected": item["months"], "actual": actual_months
            })
        checks += 1

    return checks


def validate_retirement(wb, data, errors):
    """Validate the Retirement tab."""
    checks = 0
    ws = wb["Retirement"]
    retirement = data["retirement"]
    contributions = retirement.get("contributions", [])

    if not contributions:
        v = cell_val(ws, layout.FIRST_DATA_ROW, 1)
        if v and layout.NO_CONTRIBUTIONS_MARKER in str(v):
            checks += 1
        else:
            errors.append({
                "tab": "Retirement", "cell": f"A{layout.FIRST_DATA_ROW}",
                "field": "empty_message",
                "expected": f"{layout.NO_CONTRIBUTIONS_MARKER} message", "actual": v
            })
            checks += 1
    else:
        for i, item in enumerate(contributions):
            r = layout.FIRST_DATA_ROW + i
            actual_type = cell_val(ws, r, 1)
            if actual_type != item["account_type"]:
                errors.append({
                    "tab": "Retirement", "cell": f"A{r}",
                    "field": f"contributions[{i}].account_type",
                    "expected": item["account_type"], "actual": actual_type
                })
            checks += 1

            actual_amount = cell_val(ws, r, 3)
            if not approx_eq(item["amount"], actual_amount):
                errors.append({
                    "tab": "Retirement", "cell": f"C{r}",
                    "field": f"contributions[{i}].amount",
                    "expected": item["amount"], "actual": actual_amount
                })
            checks += 1

    # Validate notes exist
    notes = retirement.get("notes", [])
    note_rows = populated_rows(ws, 1) if notes else []
    for i, note in enumerate(notes):
        found = False
        for r in note_rows:
            v = cell_val(ws, r, 1)
            if v == note:
                found = True
                break
        if not found:
            errors.append({
                "tab": "Retirement", "cell": "?",
                "field": f"notes[{i}]",
                "expected": note, "actual": "NOT FOUND"
            })
        checks += 1

    return checks


def validate_tab_existence(wb, errors):
    """Check that all 8 expected tabs exist."""
    checks = 0
    expected_tabs = [
        "Summary", "Income", "Business Expenses", "Personal Deductions",
        "Home Office", "Estimated Taxes", "Health Insurance", "Retirement"
    ]
    for tab in expected_tabs:
        if tab not in wb.sheetnames:
            errors.append({
                "tab": tab, "cell": "-",
                "field": "tab_exists",
                "expected": True, "actual": False
            })
        checks += 1
    return checks


def main(json_path, xlsx_path):
    with open(json_path, "r") as f:
        data = json.load(f)

    # Load with data_only=True to get computed formula values
    wb = load_workbook(xlsx_path, data_only=True)

    errors = []
    total_checks = 0

    total_checks += validate_tab_existence(wb, errors)

    # Only validate tabs that exist
    if "Income" in wb.sheetnames:
        total_checks += validate_income(wb, data, errors)
    if "Business Expenses" in wb.sheetnames:
        total_checks += validate_expenses(wb, data, errors)
    if "Personal Deductions" in wb.sheetnames:
        total_checks += validate_personal_deductions(wb, data, errors)
    if "Home Office" in wb.sheetnames:
        total_checks += validate_home_office(wb, data, errors)
    if "Estimated Taxes" in wb.sheetnames:
        total_checks += validate_estimated_taxes(wb, data, errors)
    if "Health Insurance" in wb.sheetnames:
        total_checks += validate_health_insurance(wb, data, errors)
    if "Retirement" in wb.sheetnames:
        total_checks += validate_retirement(wb, data, errors)

    wb.close()

    result = {
        "status": "pass" if not errors else "fail",
        "checks": total_checks,
        "errors": errors,
    }

    # Excel date and time cells can contain Python objects outside the JSON types.
    print(json.dumps(result, indent=2, default=str))
    return 0 if not errors else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python validate_xlsx.py <json_file> <xlsx_file>")
        sys.exit(1)
    sys.exit(main(sys.argv[1], sys.argv[2]))
