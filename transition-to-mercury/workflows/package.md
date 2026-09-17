# Package Workflow

Generate final markdown billing update documents.

## Files

```text
{session}/working/reviewed_services.json
{session}/output/business-billing-updates.md
{session}/output/personal-billing-updates.md
{session}/output/needs-review-billing-updates.md
```

## Prerequisite

`working/reviewed_services.json` must exist.

## Steps

1. Run:

```bash
python3 scripts/package_outputs.py \
  --reviewed "{session_path}/working/reviewed_services.json" \
  --output-dir "{session_path}/output"
```

2. Confirm the script reports `status: pass`.
3. Confirm these files exist:
   - `output/business-billing-updates.md` when business services exist
   - `output/personal-billing-updates.md` when personal services exist
   - `output/needs-review-billing-updates.md` when unassigned services exist

## Behavior

- Do not regenerate candidates here.
- Packaging is deterministic from reviewed JSON.
- If packaging fails, fix the reviewed JSON structure and rerun.
- Output markdown only. Do not create CSV, spreadsheet, or JSON summary deliverables.
- Each service row should include a `Done` checkbox column so the user can mark completed billing updates directly in the markdown file.
