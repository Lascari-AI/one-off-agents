"""Regression test for SM-s1-7.

The Summary 'Est. Taxes (State)' cell must cover every state authority.
tax-data-schema.md lets `authority` be "IRS" or any state name, so one year
can hold payments to more than one state.
"""

import json
import re

import openpyxl

from conftest import TAX_SCRIPTS, minimal_tax_data, run_script

BUILD = TAX_SCRIPTS / "build_xlsx.py"

_REF = re.compile(r"(?:'([^']+)'!|([A-Za-z_][\w ]*)!)?\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?")


def evaluate(wb, sheet, value):
    """Evaluate a cell value with only refs, ranges, SUM and + - (no recalc)."""
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return value
    if not (isinstance(value, str) and value.startswith("=")):
        raise AssertionError(f"non-numeric cell value {value!r}")
    expr = value[1:]

    def repl(m):
        ref_sheet = m.group(1) or m.group(2) or sheet
        c1, r1, c2, r2 = m.group(3), int(m.group(4)), m.group(5), m.group(6)
        ws = wb[ref_sheet]
        if c2 is None:
            return repr(evaluate(wb, ref_sheet, ws[f"{c1}{r1}"].value))
        total = 0
        for row in ws[f"{c1}{r1}:{c2}{r2}"]:
            for cell in row:
                total += evaluate(wb, ref_sheet, cell.value)
        return repr(total)

    py = _REF.sub(repl, expr.replace("SUM(", "_sum("))
    return eval(py, {"__builtins__": {}, "_sum": lambda *a: sum(a)})


def test_summary_state_estimated_taxes_covers_every_state_authority(tmp_path):
    payments = [
        {"authority": "IRS", "quarter": "Q1", "date_paid": "April 14, 2025", "amount": 1000.0},
        {"authority": "NY State", "quarter": "Q1", "date_paid": "April 14, 2025", "amount": 300.0},
        {"authority": "NJ", "quarter": "Q1", "date_paid": "April 14, 2025", "amount": 200.0},
    ]
    json_path = tmp_path / "tax_data.json"
    json_path.write_text(json.dumps(minimal_tax_data(states="NY, NJ", payments=payments)))
    xlsx_path = tmp_path / "out.xlsx"

    result = run_script(BUILD, json_path, xlsx_path, cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    wb = openpyxl.load_workbook(xlsx_path)
    summary = wb["Summary"]
    state_cell = next(
        summary.cell(row=r, column=2)
        for r in range(1, summary.max_row + 1)
        if summary.cell(row=r, column=1).value == "Est. Taxes (State)"
    )

    est = wb["Estimated Taxes"]
    state_subtotals = {
        est.cell(row=r, column=1).value: f"D{r}"
        for r in range(1, est.max_row + 1)
        if est.cell(row=r, column=1).value in ("NY State Total", "NJ Total")
    }
    assert set(state_subtotals) == {"NY State Total", "NJ Total"}, state_subtotals

    state_value = evaluate(wb, "Summary", state_cell.value)
    assert abs(state_value - 500.0) < 0.01, (
        f"Summary 'Est. Taxes (State)' is {state_cell.value!r} = {state_value}, "
        f"expected NY 300 + NJ 200 = 500 (state subtotals at {state_subtotals})"
    )
