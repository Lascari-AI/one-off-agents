# Bank Transition Agent

Use this folder with Codex to find services charging old cards and create a billing-update checklist for a bank transition.

The user can ask Codex to run a phase in plain language, and Codex should follow the phase instructions below.

## Core Goal

Given recent card statements, identify services that likely need billing information updated to a new bank/card. Group the final output by old card/account and include billing-update links where reliable.

## Session Structure

```
{session}/
├── source-statements/
│   └── {account-or-card-label}/
│       └── *.pdf, *.csv, *.txt, *.tsv, *.md
├── working/
│   ├── intake.md
│   ├── transactions.json
│   ├── service_candidates.json
│   └── reviewed_services.json
└── output/
    ├── business-billing-updates.md
    ├── personal-billing-updates.md
    └── needs-review-billing-updates.md
```

Store real sessions under `data/`, for example `data/mercury-transition/`. The `data/` folder is ignored by git except for its placeholder file.

## Phase Commands

The user may phrase these naturally. Map them to the matching workflow:

| User Intent | Workflow |
|-------------|----------|
| Initialize or set up a session | `workflows/initialize.md` |
| Interview/intake/context | `workflows/intake.md` |
| Extract statements/find services | `workflows/extract.md` |
| Review detected services | `workflows/review.md` |
| Generate final checklist | `workflows/package.md` |

## Important Rules

- Source statements are read-only. Never modify files under `source-statements/`.
- Keep sensitive data local. Do not print full statement contents.
- Find billing relationships, not every purchase.
- Classify every service as `business`, `personal`, or `needs-review`.
- Categorize every service into an expense group such as Fixed Expenses, Rent, Utilities, Insurance, Software & Subscriptions, Professional Services, Marketing & Sales, Financial Services, Travel & Transportation, Other Recurring, or Needs Review.
- Final output is markdown-only. Do not create spreadsheets or CSV files.
- Include the old card/account as a table column instead of making it the main output grouping.
- Billing-update links must be researched for each candidate service using available web/search tools. Prefer official account, billing, payment, subscription, or help-center pages. Use `references/billing-links.md` only as seed knowledge to verify, not as the final authority.
- Human review is required before final packaging.
- If the user says Mercury, treat Mercury as the destination bank/card unless they specify otherwise.

## Scripts

- Initialize a session:

```bash
python3 scripts/init_session.py --session data/mercury-transition
```

- Package reviewed services:

```bash
python3 scripts/package_outputs.py \
  --reviewed data/mercury-transition/working/reviewed_services.json \
  --output-dir data/mercury-transition/output
```

## References

- `references/intake-template.md`
- `references/service-detection.md`
- `references/billing-links.md`
