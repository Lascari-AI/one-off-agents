---
description: Generate the final CPA deliverables — xlsx spreadsheet with tabs and a summary document
argument-hint: [year]
allowed-tools: Read, Write, Edit, Glob, Bash, Task, AskUserQuestion
---

# Tax Prep Package

Produce the final CPA-ready deliverables: an xlsx spreadsheet with tabs for each section and a markdown summary document.

## Skill Reference

- Output templates: `.claude/skills/cpa-tax-prep/references/output-templates.md`
- JSON schema: `.claude/skills/cpa-tax-prep/references/tax-data-schema.md`
- Type-specific instructions: `.claude/skills/cpa-tax-prep/references/package-type-instructions.md`
- Section resume script: `.claude/skills/cpa-tax-prep/scripts/package_sections.py`
- Merge script: `.claude/skills/cpa-tax-prep/scripts/merge_sections.py`
- Build script: `.claude/skills/cpa-tax-prep/scripts/build_xlsx.py`
- Validation script: `.claude/skills/cpa-tax-prep/scripts/validate_xlsx.py`

## Variables

```
$1 = tax year (e.g., "2025"). If empty, detect from existing files.
TAXES_DIR = {$1} Taxes
WRITEUP_DIR = {TAXES_DIR}/{$1} taxes write up
INTAKE = {WRITEUP_DIR}/intake.md
FINAL_DIR = {WRITEUP_DIR}/final
OUTPUT_DIR = {WRITEUP_DIR}/output
SECTIONS_DIR = {OUTPUT_DIR}/sections
```

## Prerequisites

- Review must be complete: finalized files should exist in `{FINAL_DIR}/`
- If `{FINAL_DIR}/` is empty or doesn't exist (but `{WRITEUP_DIR}/raw/` has files), tell the user to run `/cpa-tax-prep:review` first

## Instructions

### Step 1: Load Data

1. List all finalized files from `{FINAL_DIR}/` and note their exact filenames
2. Read `.claude/skills/cpa-tax-prep/references/tax-data-schema.md` for the exact JSON schema
3. Read `.claude/skills/cpa-tax-prep/references/package-type-instructions.md` for the type-specific instruction blocks

### Step 2: Build Section Manifest

Run the section resume script with the tax year and writeup directory:

```bash
python3 .claude/skills/cpa-tax-prep/scripts/package_sections.py \
  --writeup-dir "{WRITEUP_DIR}" --year {year} prepare
```

The script returns `reused` job names and a `pending` manifest. A job is reusable only when its source files and all its valid section outputs match the last successful run. The script tracks intake for every job because each job receives intake context. Report the reused and pending jobs.

| Job | Section Keys | Source Files |
|-----|--------------|--------------|
| income | `income` | `Income {year}.md` |
| business_expenses | `business_expenses` | All `Expenses * {year}.md` files |
| personal_deductions | `personal_deductions` | `Personal Deductions {year}.md` |
| home_office | `home_office` | `Personal Deductions {year}.md` and intake |
| estimated_taxes_and_retirement | `estimated_taxes`, `retirement` | `Estimated Taxes {year}.md` |
| health_insurance | `health_insurance` | `Health Insurance {year}.md` |

Read filer info for each pending job from its manifest `intake` path. Use only the input copies listed for that attempt.

### Step 3: Spawn Pending Subagents

For each pending job, build a dynamic prompt from the manifest and the matching reference blocks:

- Job name and tax year
- All absolute source paths from `sources`. If an expected source is absent, include an empty section and flag the gap in `_cpa_items`.
- All absolute output paths from `outputs`. The subagent must write each section to its listed path.
- Filer basics from intake. For home_office, pass the full intake.
- The matching schemas and type-specific instructions

Spawn the pending jobs together with the Task tool and `subagent_type: "tax-package"`.

### Step 4: Record Completed Jobs

After each successful job, pass its `attempt` path to the resume script. This checks the source inputs again and publishes the full set of section outputs. Record every successful job, even if another job fails.

```bash
python3 .claude/skills/cpa-tax-prep/scripts/package_sections.py \
  --writeup-dir "{WRITEUP_DIR}" --year {year} record "{attempt}"
```

If any generation or record step fails, run `prepare --job {job_name}` for that job and use any new pending attempt paths. Read the new attempt’s intake copy before spawning a retry.

Before merging, run:

```bash
python3 .claude/skills/cpa-tax-prep/scripts/package_sections.py \
  --writeup-dir "{WRITEUP_DIR}" --year {year} verify
```

If verification reports pending jobs, return to Step 2. Merge only after verification succeeds.

### Step 5: Merge into Monolithic JSON

Run the merge script to combine all section JSONs:

```bash
python3 .claude/skills/cpa-tax-prep/scripts/merge_sections.py \
  --sections-dir "{SECTIONS_DIR}" \
  --filer-json '<filer JSON from intake>' \
  --year {year} \
  --source-files "final/Income {year}.md,final/Expenses ... {year}.md,..." \
  --output "{OUTPUT_DIR}/{year}_tax_data.json"
```

The `--filer-json` argument should be a JSON string with the filer object extracted from intake.md (name, business, entity, states, filing_status, address, address_change, phone, email).

The `--source-files` argument should be a comma-separated list of the finalized files (relative paths from the writeup dir).

Review the merge script's JSON output summary to confirm success.

### Step 6: Build the Spreadsheet

Run the deterministic builder:

```bash
python3 .claude/skills/cpa-tax-prep/scripts/build_xlsx.py "{OUTPUT_DIR}/{year}_tax_data.json" "{OUTPUT_DIR}/{year} CPA Tax Package.xlsx"
```

This script:
- Creates an 8-tab workbook with proper formatting (blue headers, currency formatting, bold totals)
- Uses SUM formulas for totals (not hardcoded sums)
- Wires Summary tab totals to other tabs via cross-sheet formulas
- Runs recalc.py automatically
- Prints a JSON result summary with computed totals

**Do NOT write any openpyxl code.** The builder script handles all spreadsheet creation deterministically.

If the builder fails, read the error output and fix the JSON file — do not modify the builder script.

### Step 7: Validate

Run the validation script:

```bash
python3 .claude/skills/cpa-tax-prep/scripts/validate_xlsx.py "{OUTPUT_DIR}/{year}_tax_data.json" "{OUTPUT_DIR}/{year} CPA Tax Package.xlsx"
```

This checks:
- Every data cell in the xlsx matches the JSON
- Row counts match (no missing or extra rows)
- Totals from SUM formulas match expected sums
- All 8 tabs exist

If validation fails, review the error details. Fix the JSON (either edit the merged JSON directly or repeat Steps 2–5 after correcting the source inputs) and re-run steps 6–7.

### Step 8: Build the Summary

Create `{OUTPUT_DIR}/{year} CPA Summary.md`:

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
| Gross Income | ${total} |
| Business Expenses | ${total} |
| Home Office Deduction | ${total} |
| Health Insurance | ${total} |
| Est. Taxes (Federal) | ${total} |
| Est. Taxes (State) | ${total} |
| Retirement Contributions | ${total} |

## Attached Documents
- {year} CPA Tax Package.xlsx — Full detailed breakdown
- Bank statements: {count} files
- Quarterly estimate receipts: {count} files
- Health insurance docs: {count} files
- {other supporting docs}

## Questions for CPA
{numbered list from summary.cpa_questions — items needing CPA input}

## Notes
{numbered list from summary.cpa_notes — informational context for CPA}
```

Use the totals from the JSON (or from the builder's output) to populate the summary — don't re-derive them from the source files. The questions/notes split comes from the JSON `summary.cpa_questions` and `summary.cpa_notes` arrays (separated automatically by the merge script based on "ASK CPA" prefix).

### Step 9: Final Checklist

Present to the user:

```markdown
## CPA Package Complete

### Deliverables (in {OUTPUT_DIR}/)
- **{year}_tax_data.json** — Structured data (source of truth)
- **{year} CPA Tax Package.xlsx** — Spreadsheet with 8 tabs
- **{year} CPA Summary.md** — One-page overview

### Validation
- [ ] `validate_xlsx.py` passed: {checks} checks, {errors} errors
- [ ] Income total: ${X}
- [ ] Expenses total: ${X}
- [ ] All 8 tabs populated
- [ ] ASK CPA items listed
- [ ] Supporting PDFs organized

### What to Send Your CPA
1. {year} CPA Tax Package.xlsx
2. {year} CPA Summary.md
3. All bank statement PDFs (in {TAXES_DIR}/source-documents/bank-statements/)
4. Income summary/1099s
5. Quarterly estimate receipts
6. Health insurance documentation
7. Any other supporting documents

Everything is in: {WRITEUP_DIR}/
```

### Step 10: Cleanup (Optional)

Ask the user if they want to:
- Remove the `raw/`, `extractions/`, and `output/sections/` working directories (keep only `final/` and `output/` deliverables)
- Keep everything as-is for records

## Behavior

- Read tax-data-schema.md carefully before filling template — each subagent gets only its relevant schema section
- Never write openpyxl code directly — always use build_xlsx.py
- If any data is missing, note it in `_cpa_items` rather than omitting the field
- If validation fails, fix the JSON and re-run — don't modify the builder script
- The JSON file is the source of truth — the xlsx is derived from it deterministically
- Section JSONs in `output/sections/` are intermediate artifacts — the monolithic JSON is the deliverable
