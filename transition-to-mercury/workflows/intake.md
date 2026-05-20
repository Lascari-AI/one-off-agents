# Intake Workflow

Capture the context needed to identify services that need card billing updates.

## Files

```text
{session}/working/intake.md
references/intake-template.md
```

## Steps

1. Confirm the session folder exists.
2. Inspect `source-statements/` folder and file names only.
3. Use folder names as suggested source account labels.
4. Fill out `working/intake.md` section by section:
   - Transition Goal
   - Source Accounts
   - Destination Accounts
   - Statement Coverage
   - Scope Rules
   - Already Updated
   - Known Aliases And Context
   - Confirmation
5. Mark each finished section `Status: Complete`.

## Questions To Resolve

- Which old cards/accounts are being replaced?
- Which new bank/card should billing move to?
- How many months of statements are included?
- Should the output include personal, business, household, utilities, insurance, and annual renewals?
- Are any services already updated?
- Are there known merchant aliases or services expected to appear?

## Behavior

- Lead with findings from filenames instead of asking the user to repeat visible details.
- Do not read full statement contents during intake.
- Save progress after each completed section.
