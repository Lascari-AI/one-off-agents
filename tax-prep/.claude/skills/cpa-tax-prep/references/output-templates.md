# Output Templates

Two deliverables: an xlsx spreadsheet (primary) and a markdown summary.

> **Data source of truth:** The JSON file (`{year}_tax_data.json`) is the canonical data source. See [`tax-data-schema.md`](tax-data-schema.md) for the exact JSON structure. The xlsx is built deterministically from the JSON by `build_xlsx.py` — the templates below describe the *layout* the builder produces. Do not manually construct xlsx files; generate JSON and run the builder.

## Spreadsheet: `{year} CPA Tax Package.xlsx`

Use the **xlsx skill** to create this workbook. Each tab below is a separate sheet.

### Tab: Summary

The Summary sheet uses key-value rows. Row 1 shows `{YEAR} Tax Preparation — {NAME} / {BUSINESS}`. FILER INFO is in row 3. Filer fields start in row 4 in this order.

| Field | When shown |
|-------|------------|
| Name | Always |
| Business | Always |
| Entity | Always |
| State(s) | Always |
| Filing Status | Optional, when nonempty |
| Address | Always |
| Address Change | Optional, when nonempty |
| Phone | Optional, when nonempty |
| Email | Optional, when nonempty |

Leave one blank row between sections. The ANNUAL TOTALS section follows the filer rows and shows these labels in order.

- Gross Business Income
- Interest Income
- Business Expenses
- Home Office Deduction
- Health Insurance
- Est. Taxes (Federal)
- Est. Taxes (State)
- Retirement

The QUESTIONS FOR CPA section follows the totals, with one question per row. The NOTES section follows the questions, with one note per row.

### Tab: Income

| Column | Description |
|--------|-------------|
| A: Month | January, February, ... December |
| B: Amount | Monthly income total |
| C: Notes | Source details if relevant |
| Last row | **TOTAL** with SUM formula |

### Tab: Business Expenses

Two sections are separated by an empty row. The workbook displays the category from the source. See the [Expense Categories in the tax extraction agent](../../../agents/tax-extract.md#expense-categories) for classification.

**Section 1: Monthly Recurring**

| Column | Description |
|--------|-------------|
| A: Vendor | Service/vendor name |
| B: Monthly Amount | Per-charge amount |
| C: Months Charged | "1/15, 2/13, 3/15..." |
| D: Annual Total | Amount x count of charges |
| E: Category | Category string from the source |

**Section 2: One-Time / Non-Recurring**

| Column | Description |
|--------|-------------|
| A: Date | Transaction date (M/D format) |
| B: Vendor | Vendor/payee name |
| C: Amount | Transaction amount |
| D: Category | Category string from the source |
| E: Description | Brief note on what it is |

**Last row**: **TOTAL** summing both sections.

### Tab: Personal Deductions

| Column | Description |
|--------|-------------|
| A: Type | Rent, Utilities, Internet, Health Insurance, Other |
| B: Vendor/Payee | Company or person |
| C: Monthly Amount | If recurring |
| D: Annual Total | Monthly x 12 (or actual count) |
| E: Payment Method | Venmo, Zelle, direct, etc. |
| F: Notes | "potential write-off", "ASK CPA", etc. |

### Tab: Home Office

Row-based layout per location. For mid-year moves, repeat the block.

```
Row 1: HOME OFFICE DEDUCTION — {YEAR}
Row 3: LOCATION 1: {description}
Row 4: Months        | {start} — {end} ({count} months)
Row 5: Office Sq Ft  | {number}
Row 6: Home Sq Ft    | {number}
Row 7: Office %      | {percentage}
Row 8: Monthly Rent  | ${amount}
Row 9: Monthly Deduction | ${amount}
Row 10: Subtotal     | ${amount}
Row 12: (repeat for additional locations)
Row N: TOTAL DEDUCTION | ${combined total}
```

### Tab: Estimated Taxes

| Column | Description |
|--------|-------------|
| A: Authority | IRS or {State Name} |
| B: Quarter | Q1, Q2, Q3, Q4 |
| C: Date Paid | Payment date |
| D: Amount | Payment amount |
| E: Confirmation # | Confirmation number |

Last rows: subtotals per authority, grand total.

### Tab: Health Insurance

| Column | Description |
|--------|-------------|
| A: Provider | Insurance company |
| B: Monthly Premium | Amount |
| C: Start Month | Coverage start |
| D: End Month | Coverage end |
| E: Months | Count |
| F: Annual Total | Premium x months |
| G: Payment Method | How premiums were paid |

### Tab: Retirement

| Column | Description |
|--------|-------------|
| A: Account Type | Roth IRA, SEP IRA, 401(k) |
| B: Institution | Where the account is held |
| C: Amount | Contribution amount |
| D: Date | When contributed |
| E: Tax Year | Tax year the contribution applies to |

---

## Summary Document: `{year} CPA Summary.md`

```markdown
# {YEAR} Tax Preparation — {NAME} / {BUSINESS}

## Filing Info
- Entity: {type}
- State(s): {states}
- Address: {address}
- Address changes: {if any}

## Annual Totals
| Category | Amount |
|----------|--------|
| Gross Business Income | ${total} |
| Interest Income | ${total} |
| Business Expenses | ${total} |
| Home Office Deduction | ${total} |
| Health Insurance | ${total} |
| Est. Taxes (Federal) | ${total} |
| Est. Taxes (State) | ${total} |
| Retirement | ${total} |

## Attached Documents
- {year} CPA Tax Package.xlsx — Full detailed breakdown
- Bank statements: {count} files
- Quarterly estimate receipts: {count} files
- {other docs}

## Questions for CPA
- {ASK CPA flagged items, one per line}

## Notes
- {Informational notes, one per line}
```
