# Package Type-Specific Instructions

The orchestrator matches the manifest's instruction block key to a heading below and passes that block to the `tax-package` subagent. Each output's section key selects its schema.

---

## income

Extract all income data from the finalized Income file:

1. **monthly** — Array of 12 objects (January–December). Each has `month` (full name), `amount` (number), and `sources` (string describing income sources for that month).
2. **by_source** — Array of annual totals by income source. Each has `source` (string) and `annual_total` (number).
3. **interest** — Array of interest income items. Each has `source` (string) and `amount` (number).

Include ALL months even if income was $0 (use amount: 0). The monthly amounts should match what's in the finalized file exactly.

---

## business_expenses

Extract all business expense data from the finalized Expenses file:

1. **recurring** — Array of recurring expenses. Each has: `vendor`, `monthly_amount` (number or string if varied), `months_charged` (string), `annual_total` (number), `category` (string).
2. **one_time** — Array of one-time expenses. Each has: `date` (M/D), `vendor`, `amount` (number), `category`, and optional `description`.
3. **excluded** — Array of excluded items (tax payments, owner draws, transfers). Each has: `date`, `payee`, `amount` (number), `notes`.

Preserve the exact categorization from the source file. Do not re-categorize or merge items.

---

## personal_deductions

Extract personal deduction items from the finalized Personal Deductions file:

Output an array of deduction objects. Each has:
- `type` — Deduction type (Rent, Utilities, Internet, etc.)
- `vendor` — Vendor/payee name
- `monthly_amount` — Monthly amount if recurring (number, or string if varied). Omit when it does not apply.
- `annual_total` — Annual total (number, required)
- `payment_method` — How it was paid (string)
- `notes` — Additional notes (optional string)

Include every deduction line item from the source. For items with multiple periods (e.g., rent at two addresses), keep them as separate entries.

Do NOT include home office calculation data here — that goes in the home_office section.

---

## home_office

Extract home office deduction data. You will read TWO sources:
1. The Personal Deductions file — for home office square footage, percentages, and deduction calculations
2. The intake file — for address details and move dates

Output an object with:
- **locations** — Array of location objects. Each has: `description` (full address), `months` (coverage period string), `months_count` (integer), `office_sqft` (number), `home_sqft` (number), `office_pct` (number, e.g., 8.95 for 8.95%), `monthly_rent` (number), `monthly_deduction` (number), `subtotal` (number).
- **notes** — Array of strings with calculation notes.

Handle mid-year moves by creating separate location entries. The subtotals should sum to the total home office deduction.

---

## estimated_taxes_and_retirement

Extract estimated tax payments AND retirement contribution data from the finalized Estimated Taxes file. You will write TWO output files.

**File 1: estimated_taxes** — Object with:
- **payments** — Array of current-year estimated tax payments. Each has: `authority` (IRS or state), `quarter` (Q1–Q4), `date_paid`, `amount` (number), and optional `confirmation` (string).
- **prior_year_payments** — Array of prior-year tax payments made during this calendar year. Each has: `authority`, `date_paid`, `amount` (number), and optional `notes`.
- **notes** — Array of strings with general notes about estimated tax payments.

**File 2: retirement** — Object with:
- **contributions** — Array of retirement contribution objects. Each has: `account_type`, `institution`, `amount` (number), `date`, `tax_year`. May be empty array if no contributions were made.
- **notes** — Array of strings with retirement-related notes.

Write both files to the paths supplied for their respective section keys. Each file contains its own section key and `_cpa_items` array.

---

## health_insurance

Extract health insurance data from the finalized Health Insurance file:

Output an array of health insurance objects. Each has:
- `provider` — Insurance provider name
- `monthly_premium` — Monthly premium (number)
- `start_month` — Coverage start month (string, e.g., "January")
- `end_month` — Coverage end month (string, e.g., "December")
- `months` — Number of months covered (integer)
- `annual_total` — Total premiums paid (number)
- `payment_method` — How premiums were paid (string)
- `notes` — Optional array of strings (1095-A info, deduction type, etc.)

Include all insurance providers/plans if there were multiple during the year.
