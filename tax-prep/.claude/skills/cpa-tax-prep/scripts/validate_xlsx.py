#!/usr/bin/env python3
"""
Validation script for CPA tax package xlsx files.

Compares a generated xlsx workbook against the source JSON data to verify
that all values were written correctly.

Usage:
    python validate_xlsx.py <json_file> <xlsx_file>

Output: JSON with pass/fail status, check count, and error details.
The check count covers the main fields of each row. The other cells of a row,
the Summary tab and unexpected rows add errors, not checks.
"""

import json
import math
import sys

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

import workbook_layout as layout


TOLERANCE = 0.01  # currency tolerance for floating point
HEADER_ROWS = (1, layout.FIRST_DATA_ROW - 1)  # the title, then the column or section heading


def is_number(value):
    """True for a number. Python counts TRUE and FALSE as numbers, a workbook does not."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def approx_eq(expected, actual):
    """Check if two currency amounts differ by less than one cent."""
    if not (is_number(expected) and is_number(actual)):
        return False
    # 500.01 - 500 is a little less than 0.01, and the gap grows with the amount.
    float_error = 0.000001 + 2 * math.ulp(max(abs(expected), abs(actual)))
    return abs(expected - actual) + float_error < TOLERANCE


def total(items, key):
    """Add up one field. Text counts as 0, because its own cell check reports it."""
    return sum(item[key] for item in items if is_number(item[key]))


def cell_val(ws, row, col):
    """Read a cell value without creating a cell at a blank coordinate."""
    cell = ws._cells.get((row, col))
    return cell.value if cell is not None else None


def populated_rows(ws, col):
    """Return rows with values in a column, in worksheet order."""
    # openpyxl's cell() and iter_rows() materialize holes in a sparse sheet.
    return sorted(row for (row, column), cell in ws._cells.items()
                  if column == col and cell.value is not None)


def is_blank(value):
    return value is None or value == ""


def normalized(value):
    """A workbook stores each kind of line break as a line feed."""
    return value.replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else value


def matches(expected, actual, exact=False):
    """Compare a source value with a cell. A missing value and an empty string are both blank.

    Numbers are currency unless `exact` is set, as for square feet.
    """
    if is_blank(expected) or is_blank(actual):
        return is_blank(expected) and is_blank(actual)
    if isinstance(expected, str) and isinstance(actual, str):
        return normalized(expected) == normalized(actual)
    if exact:
        # A workbook keeps about 15 digits of a number.
        return is_number(expected) and is_number(actual) and math.isclose(expected, actual, rel_tol=1e-12)
    return approx_eq(expected, actual)


def check_cells(ws, row, field, cells, errors, exact=False):
    """Compare cells of one row. `cells` holds (column, name, expected value)."""
    for col, name, expected in cells:
        actual = cell_val(ws, row, col)
        if not matches(expected, actual, exact):
            errors.append({
                "tab": ws.title, "cell": f"{get_column_letter(col)}{row}",
                "field": f"{field}{name}",
                "expected": expected, "actual": actual
            })


def find_row(ws, label, first_row, prefix=False):
    """Return the first row at or below first_row with this label in column A, or None.

    first_row is where the builder puts the label. An item above it can have the same text.
    """
    label = normalized(label)
    for r in populated_rows(ws, 1):
        text = normalized(cell_val(ws, r, 1))
        if r >= first_row and (text == label or prefix and str(text).startswith(label)):
            return r
    return None


def check_total(ws, row, col, field, expected, errors):
    """Compare a total. A blank cell is a formula that nothing has calculated yet, so skip it."""
    actual = cell_val(ws, row, col) if row else "NOT FOUND"
    if actual is not None and not approx_eq(expected, actual):
        errors.append({
            "tab": ws.title, "cell": f"{get_column_letter(col)}{row}" if row else "?",
            "field": field,
            "expected": expected, "actual": actual
        })


def check_notes(ws, heading_row, first_row, col, field, notes, errors):
    """Compare a list of notes, one per row. Return the rows it uses, heading included."""
    if not notes:
        return set()
    for i, note in enumerate(notes):
        check_cells(ws, first_row + i, f"{field}[{i}]", [(col, "", note)], errors)
    return {heading_row, *range(first_row, first_row + len(notes))}


def match_items(ws, rows, items, field, key, amount, errors, missing_field=None):
    """Match each item to its own row by key and amount. Return {item index: row}.

    `key` and `amount` are (name, column). Items can share a key, so an exact
    match goes first and a row with only the same key reports its amount.
    """
    matched = {}
    key_name, key_col = key
    amount_name, amount_col = amount
    free = {}
    for r in rows:
        free.setdefault(normalized(cell_val(ws, r, key_col)), []).append(r)
    for i, item in enumerate(items):
        same_key = free.get(normalized(item[key_name]))
        if same_key:
            row = next((r for r in same_key
                        if approx_eq(item[amount_name], cell_val(ws, r, amount_col))), None)
            if row is None:
                row = same_key[0]
                errors.append({
                    "tab": ws.title, "cell": f"{get_column_letter(amount_col)}{row}",
                    "field": f"{field}[{i}].{amount_name}",
                    "expected": item[amount_name], "actual": cell_val(ws, row, amount_col)
                })
            matched[i] = row
            same_key.remove(row)
        else:
            suffix = f".{key_name}" if missing_field is None else missing_field
            errors.append({
                "tab": ws.title, "cell": "?",
                "field": f"{field}[{i}]{suffix}",
                "expected": item[key_name], "actual": "NOT FOUND"
            })
    return matched


def check_extra_rows(ws, used, not_found, errors):
    """Report rows that no source item, heading or total explains.

    An item reported as NOT FOUND can still have a damaged row, so allow for one each.
    """
    extra = sorted({row for (row, _), cell in ws._cells.items() if not is_blank(cell.value)} - used)
    if len(extra) > not_found:
        errors.append({
            "tab": ws.title, "cell": f"A{extra[0]}",
            "field": "unexpected_rows",
            "expected": not_found, "actual": extra
        })


def health_total(item):
    """Premium times months, as the workbook formula has it. Text counts as 0."""
    premium, months = item["monthly_premium"], item["months"]
    return premium * months if approx_eq(premium, premium) and approx_eq(months, months) else 0


def validate_summary(wb, data, errors):
    """Validate the Summary tab: filer info, annual totals, CPA questions and notes."""
    ws = wb["Summary"]
    filer = data["summary"]["filer"]
    expenses = data["business_expenses"]
    payments = data["estimated_taxes"].get("payments", [])

    info = [
        ("Name", filer.get("name")),
        ("Business", filer.get("business")),
        ("Entity", filer.get("entity")),
        ("State(s)", filer.get("states")),
        ("Filing Status", filer.get("filing_status")),
        ("Address", filer.get("address")),
        ("Address Change", filer.get("address_change")),
        ("Phone", filer.get("phone")),
        ("Email", filer.get("email")),
    ]
    optional = {"Filing Status", "Address Change", "Phone", "Email"}
    info = [(label, value) for label, value in info if value or label not in optional]
    for i, (label, value) in enumerate(info):
        check_cells(ws, layout.FIRST_DATA_ROW + i, f"filer[{i}]",
                    [(1, ".label", label), (2, ".value", value)], errors)
    info_end = layout.FIRST_DATA_ROW + len(info)
    used = {1, *range(layout.FIRST_DATA_ROW - 1, info_end)}

    totals = [
        ("Gross Business Income", total(data["income"].get("monthly", []), "amount")),
        ("Interest Income", total(data["income"].get("interest", []), "amount")),
        ("Business Expenses", total(expenses.get("recurring", []), "annual_total")
         + total(expenses.get("one_time", []), "amount")),
        ("Home Office Deduction", total(data["home_office"].get("locations", []), "subtotal")),
        ("Health Insurance", sum(health_total(h) for h in data.get("health_insurance", []))),
        ("Est. Taxes (Federal)", total([p for p in payments if p["authority"] == "IRS"], "amount")),
        ("Est. Taxes (State)", total([p for p in payments if p["authority"] != "IRS"], "amount")),
        ("Retirement", total(data["retirement"].get("contributions", []), "amount")),
    ]
    totals_start = info_end + 1
    for i, (label, expected) in enumerate(totals):
        row = totals_start + 1 + i
        check_cells(ws, row, f"totals[{i}]", [(1, ".label", label)], errors)
        check_total(ws, row, 2, f"totals[{i}].{label}", expected, errors)

    questions = data["summary"].get("cpa_questions", [])
    questions_start = totals_start + len(totals) + 2
    notes_start = questions_start + len(questions) + 2
    used.update(range(totals_start, totals_start + 1 + len(totals)), (questions_start, notes_start))
    used |= check_notes(ws, questions_start, questions_start + 1, 1, "cpa_questions", questions, errors)
    used |= check_notes(ws, notes_start, notes_start + 1, 1, "cpa_notes",
                        data["summary"].get("cpa_notes", []), errors)
    check_extra_rows(ws, used, 0, errors)


def validate_income(wb, data, errors):
    """Validate the Income tab against JSON data."""
    checks = 0
    ws = wb["Income"]
    monthly = data["income"].get("monthly", [])

    for i, item in enumerate(monthly):
        r = layout.FIRST_DATA_ROW + i
        # Check month name
        actual_month = cell_val(ws, r, 1)
        if not matches(item["month"], actual_month):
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
        check_cells(ws, r, f"monthly[{i}]", [(3, ".sources", item.get("sources"))], errors)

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

    data_end = layout.FIRST_DATA_ROW + len(monthly)
    total_row = find_row(ws, layout.TOTAL_LABEL, data_end)
    check_total(ws, total_row, 2, "monthly.total", total(monthly, "amount"), errors)
    used = {*HEADER_ROWS, *range(layout.FIRST_DATA_ROW, data_end), total_row}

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
        if interest:
            used.add(interest_header)
        if by_source:
            used.update((source_header, source_header + 1))

    # Interest and by_source rows, each inside its own section.
    interest_matches = match_items(ws, interest_rows, interest, "interest",
                                   ("source", 1), ("amount", 2), errors)
    source_matches = match_items(ws, source_rows, by_source, "by_source",
                                 ("source", 1), ("annual_total", 2), errors)
    checks += len(interest) + len(by_source)

    used.update(interest_matches.values(), source_matches.values())
    not_found = len(interest) + len(by_source) - len(interest_matches) - len(source_matches)
    check_extra_rows(ws, used, not_found, errors)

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
        if not matches(item["vendor"], actual_vendor):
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
        check_cells(ws, r, f"recurring[{i}]", [
            (2, ".monthly_amount", item.get("monthly_amount")),
            (3, ".months_charged", item.get("months_charged")),
            (5, ".category", item.get("category")),
        ], errors)

    # With no items, the builder leaves one empty row above each subtotal.
    recurring_end = layout.RECURRING_EXPENSES_FIRST_DATA_ROW + len(recurring)
    recurring_total_row = find_row(ws, "Recurring Subtotal", max(
        recurring_end, layout.RECURRING_EXPENSES_FIRST_DATA_ROW + 1))
    used = {*HEADER_ROWS, *range(layout.RECURRING_EXPENSES_FIRST_DATA_ROW - 1, recurring_end),
            recurring_total_row}

    # Find where one-time section starts by looking for its heading
    onetime_heading = find_row(ws, layout.ONE_TIME_EXPENSES_LABEL, (recurring_total_row or recurring_end) + 2)
    onetime_data_start = onetime_heading and onetime_heading + layout.ONE_TIME_EXPENSES_DATA_OFFSET

    # Validate one-time
    one_time = expenses.get("one_time", [])
    if onetime_data_start:
        for i, item in enumerate(one_time):
            r = onetime_data_start + i
            actual_vendor = cell_val(ws, r, 2)
            if not matches(item["vendor"], actual_vendor):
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
            check_cells(ws, r, f"one_time[{i}]", [
                (1, ".date", item.get("date")),
                (4, ".category", item.get("category")),
                (5, ".description", item.get("description")),
            ], errors)
        onetime_end = onetime_data_start + len(one_time)
        onetime_total_row = find_row(ws, "One-Time Subtotal", max(onetime_end, onetime_data_start + 1))
        used.update(range(onetime_heading, onetime_end), (onetime_total_row,))
    else:
        onetime_end = recurring_end
        onetime_total_row = None
        errors.append({
            "tab": "Business Expenses", "cell": "?",
            "field": "one_time",
            "expected": layout.ONE_TIME_EXPENSES_LABEL, "actual": "NOT FOUND"
        })

    # Validate excluded items — match by payee AND amount to handle duplicate payees
    excluded = expenses.get("excluded", [])
    grand_row = find_row(ws, layout.GRAND_TOTAL_MARKER, (onetime_total_row or onetime_end) + 2, prefix=True)
    excluded_heading = find_row(ws, "EXCLUDED FROM EXPENSES", (grand_row or onetime_end) + 2, prefix=True) if excluded else None
    excluded_rows = []
    if excluded_heading:
        # A one-time expense can have the same vendor and amount, so stay below the heading.
        excluded_rows = [r for r in populated_rows(ws, 2) if r >= excluded_heading + 2]
        used.update((excluded_heading, excluded_heading + 1))
    matched = match_items(ws, excluded_rows, excluded, "excluded", ("payee", 2), ("amount", 3), errors)
    for i, r in matched.items():
        check_cells(ws, r, f"excluded[{i}]", [
            (1, ".date", excluded[i].get("date")),
            (4, ".notes", excluded[i].get("notes")),
        ], errors)
    checks += len(excluded)

    # Validate totals (computed from JSON)
    expected_recurring = total(recurring, "annual_total")
    expected_onetime = total(one_time, "amount")
    expected_grand = expected_recurring + expected_onetime

    check_total(ws, recurring_total_row, 4, "recurring.total", expected_recurring, errors)
    check_total(ws, onetime_total_row, 3, "one_time.total", expected_onetime, errors)
    # The grand total shows in both amount columns.
    for col in (3, 4):
        check_total(ws, grand_row, col, "grand_total", expected_grand, errors)
    checks += 1

    used.update((grand_row, *matched.values()))
    check_extra_rows(ws, used, len(excluded) - len(matched), errors)

    return checks


def validate_personal_deductions(wb, data, errors):
    """Validate the Personal Deductions tab."""
    checks = 0
    ws = wb["Personal Deductions"]
    items = data.get("personal_deductions", [])

    for i, item in enumerate(items):
        r = layout.FIRST_DATA_ROW + i
        actual_type = cell_val(ws, r, 1)
        if not matches(item["type"], actual_type):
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

        if item.get("monthly_amount") is not None:
            checks += 1
        check_cells(ws, r, f"[{i}]", [
            (2, ".vendor", item.get("vendor")),
            (3, ".monthly_amount", item.get("monthly_amount")),
            (5, ".payment_method", item.get("payment_method")),
            (6, ".notes", item.get("notes")),
        ], errors)

    # Check row count
    checks += 1
    expected_count = len(items)
    actual_count = 0
    data_end = layout.FIRST_DATA_ROW + expected_count
    total_row = find_row(ws, layout.TOTAL_LABEL, max(data_end, layout.FIRST_DATA_ROW + 1))
    for r in range(layout.FIRST_DATA_ROW, data_end + 5):
        # A deduction type can also be "TOTAL", so stop at the row and not at the text.
        if r == total_row or cell_val(ws, r, 1) is None:
            break
        actual_count += 1
    if actual_count != expected_count:
        errors.append({
            "tab": "Personal Deductions", "cell": "A",
            "field": "length",
            "expected": expected_count, "actual": actual_count
        })

    check_total(ws, total_row, 4, "total", total(items, "annual_total"), errors)
    check_extra_rows(ws, {*HEADER_ROWS, *range(layout.FIRST_DATA_ROW, data_end), total_row}, 0, errors)

    return checks


def validate_home_office(wb, data, errors):
    """Validate the Home Office tab."""
    checks = 0
    ws = wb["Home Office"]
    locations = data["home_office"].get("locations", [])
    used = {1}
    next_row = layout.FIRST_DATA_ROW - 1

    for i, loc in enumerate(locations):
        location_marker = layout.LOCATION_MARKER.format(i + 1)
        header = find_row(ws, f"{location_marker}:", next_row, prefix=True)
        if header is None:
            errors.append({
                "tab": "Home Office", "cell": "?",
                "field": f"locations[{i}]",
                "expected": location_marker, "actual": "NOT FOUND"
            })
        else:
            field = f"locations[{i}]"
            check_cells(ws, header, field, [
                (1, ".description", f"{location_marker}: {loc.get('description')}")], errors)
            # Rows in the order that the builder writes them.
            rows = [
                ("Months", "months", loc.get("months")),
                ("Office Sq Ft", "office_sqft", loc["office_sqft"]),
                ("Home Sq Ft", "home_sqft", loc["home_sqft"]),
                ("Office %", "office_pct", f"{loc.get('office_pct')}%"),
                ("Monthly Rent", "monthly_rent", loc["monthly_rent"]),
                ("Monthly Deduction", "monthly_deduction", loc["monthly_deduction"]),
                (f"Subtotal ({loc.get('months_count')} months)", "subtotal", loc["subtotal"]),
            ]
            for r, (label, name, expected) in enumerate(rows, start=header + 1):
                check_cells(ws, r, f"{field}.{name}", [(1, ".label", label), (2, "", expected)],
                            errors, exact=name.endswith("_sqft"))
            used.update(range(header, header + 1 + len(rows)))
            next_row = header + len(rows) + 2
            checks += 5
        checks += 1

    total_row = find_row(ws, layout.HOME_OFFICE_TOTAL_MARKER, next_row, prefix=True)
    check_total(ws, total_row, 2, "total", total(locations, "subtotal"), errors)
    checks += 1

    used.add(total_row)
    if total_row:
        used |= check_notes(ws, total_row + 2, total_row + 2, 2, "notes",
                            data["home_office"].get("notes", []), errors)
    check_extra_rows(ws, used, 0, errors)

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
        if not matches(item["authority"], actual_auth):
            errors.append({
                "tab": "Estimated Taxes", "cell": f"A{r}",
                "field": f"payments[{i}].authority",
                "expected": item["authority"], "actual": actual_auth
            })
        actual_quarter = cell_val(ws, r, 2)
        expected_quarter = item.get("quarter", "Required in source JSON")
        if "quarter" not in item or not matches(expected_quarter, actual_quarter):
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
        check_cells(ws, r, f"payments[{i}]", [
            (3, ".date_paid", item.get("date_paid")),
            (5, ".confirmation", item.get("confirmation")),
        ], errors)

    # Subtotals per authority, then the grand total.
    payments_end = layout.FIRST_DATA_ROW + len(payments)
    subtotals = {authority: total([p for p in payments if p["authority"] == authority], "amount")
                 for authority in dict.fromkeys(p["authority"] for p in payments)}
    has_state = any(authority != "IRS" for authority in subtotals)
    subtotal_rows = [(f"{authority} Total", amount) for authority, amount in subtotals.items()]
    if not has_state:
        subtotal_rows.append(("State Total", 0))
    next_row = payments_end + 1
    used = {*HEADER_ROWS, *range(layout.FIRST_DATA_ROW, payments_end)}
    for label, amount in subtotal_rows:
        row = find_row(ws, label, next_row)
        check_total(ws, row, 4, label, amount, errors)
        used.add(row)
        next_row = (row or next_row) + 1
    grand_row = find_row(ws, layout.GRAND_TOTAL_MARKER, next_row + 1)
    check_total(ws, grand_row, 4, "grand_total", sum(subtotals.values()), errors)
    used.add(grand_row)
    if grand_row:
        used |= check_notes(ws, grand_row + 2, grand_row + 3, 1, "notes", est.get("notes", []), errors)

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
                used.update((r, r + 1))
                break
    matched = match_items(ws, prior_rows, prior, "prior_year_payments",
                          ("date_paid", 3), ("amount", 4), errors, missing_field="")
    for i, r in matched.items():
        check_cells(ws, r, f"prior_year_payments[{i}]", [
            (1, ".authority", prior[i].get("authority")),
            (5, ".notes", prior[i].get("notes")),
        ], errors)
    checks += len(prior)

    used.update(matched.values())
    check_extra_rows(ws, used, len(prior) - len(matched), errors)

    return checks


def validate_health_insurance(wb, data, errors):
    """Validate the Health Insurance tab."""
    checks = 0
    ws = wb["Health Insurance"]
    items = data.get("health_insurance", [])

    for i, item in enumerate(items):
        r = layout.FIRST_DATA_ROW + i
        actual_provider = cell_val(ws, r, 1)
        if not matches(item["provider"], actual_provider):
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
        if not matches(item["months"], actual_months, exact=True):
            errors.append({
                "tab": "Health Insurance", "cell": f"E{r}",
                "field": f"[{i}].months",
                "expected": item["months"], "actual": actual_months
            })
        checks += 1
        check_cells(ws, r, f"[{i}]", [
            (3, ".start_month", item.get("start_month")),
            (4, ".end_month", item.get("end_month")),
            (7, ".payment_method", item.get("payment_method")),
        ], errors)
        check_total(ws, r, 6, f"[{i}].annual_total", health_total(item), errors)

    data_end = layout.FIRST_DATA_ROW + len(items)
    total_row = find_row(ws, layout.TOTAL_LABEL, max(data_end, layout.FIRST_DATA_ROW + 1) + 1)
    check_total(ws, total_row, 6, "total", sum(health_total(item) for item in items), errors)
    used = {*HEADER_ROWS, *range(layout.FIRST_DATA_ROW, data_end), total_row}
    if total_row:
        notes = [note for item in items for note in item.get("notes", [])]
        used |= check_notes(ws, total_row + 2, total_row + 3, 1, "notes", notes, errors)
    check_extra_rows(ws, used, 0, errors)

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
            if not matches(item["account_type"], actual_type):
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
            check_cells(ws, r, f"contributions[{i}]", [
                (2, ".institution", item.get("institution")),
                (4, ".date", item.get("date")),
                (5, ".tax_year", item.get("tax_year")),
            ], errors)

    # The total row, or the message that takes its place.
    last_row = layout.FIRST_DATA_ROW
    if contributions:
        last_row = find_row(ws, layout.TOTAL_LABEL, layout.FIRST_DATA_ROW + len(contributions))
        check_total(ws, last_row, 3, "contributions.total", total(contributions, "amount"), errors)
    used = {*HEADER_ROWS, last_row,
            *range(layout.FIRST_DATA_ROW, layout.FIRST_DATA_ROW + len(contributions))}

    notes = retirement.get("notes", [])
    if last_row:
        used |= check_notes(ws, last_row + 2, last_row + 3, 1, "notes", notes, errors)
    checks += len(notes)
    check_extra_rows(ws, used, 0, errors)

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
    if "Summary" in wb.sheetnames:
        validate_summary(wb, data, errors)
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
