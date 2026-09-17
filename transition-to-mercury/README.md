# Bank Transition Agent

Move recurring card billing from one bank/card to another. It is named for a Mercury transition, but the workflow works for any old bank and any new bank.

Drop recent card statements into the session, and the agent identifies services that are probably charging each card, groups them by card/account, and produces a checklist with billing-update links.

## What You Get

- Reviewed markdown checklists for business and personal billing updates
- Services organized into practical expense categories such as fixed expenses, rent, utilities, insurance, subscriptions, and other recurring charges
- Billing-update links researched with web/search tools for each service where a reliable official link can be found
- Confidence flags for ambiguous merchants, annual subscriptions, and likely one-time charges
- Markdown tables you can work through while updating cards

## Requirements

- Codex CLI or Codex in your editor
- Python 3.10+
- PDF reading support in your Codex environment for PDF statements

## Quick Start

```bash
cd transition-to-mercury
```

Ask Codex:

```
Initialize a bank transition session named data/mercury-transition.
```

Drop your statements into:

```
data/mercury-transition/source-statements/
```

Recommended layout:

```
data/mercury-transition/
└── source-statements/
    ├── Bank of America - Visa 1234/
    │   ├── 2026-01.pdf
    │   ├── 2026-02.pdf
    │   └── 2026-03.pdf
    └── Amex 9876/
        └── ...
```

Then run:

```
Run intake for data/mercury-transition.
Extract services from the data/mercury-transition statements.
Review the data/mercury-transition service candidates.
Package the data/mercury-transition billing update checklist.
```

Codex will use [AGENTS.md](AGENTS.md) and the workflow files in [workflows/](workflows/) to run each phase.

## Workflow

### 1. Initialize

Creates a session folder with a statement drop zone, working files, and output folder.

### 2. Intake

Captures the transition context:

- Old bank/card names
- New bank/card names
- Months covered
- Which charges to include or exclude
- Known aliases, household/business context, and services you already updated

### 3. Extract

Reads statements and builds a transaction ledger. It focuses on card charges and recurring billing patterns, not full personal finance categorization.

For each likely service, Codex should use available web/search tools to find or verify the current billing, payment, subscription, or account-management link.

### 4. Review

Walks card by card through detected services. You confirm what needs an update, mark anything already done, and resolve ambiguous merchants.

### 5. Package

Generates:

- `output/business-billing-updates.md`
- `output/personal-billing-updates.md`
- `output/needs-review-billing-updates.md` when something cannot be confidently assigned

## Output Sections

The final checklists are grouped by business/personal, then by expense category:

```markdown
## Fixed Expenses

| Done | Service | Old Card/Account | Merchant Seen | Frequency | Last Charge | Amount Range | Update Link | Status | Notes |
|------|---------|------------------|---------------|-----------|-------------|--------------|-------------|--------|-------|
| [ ] | Office Rent | Bank of America Visa 1234 | LANDLORD PORTAL | Monthly | 2026-04-01 | USD 2,500.00 | Needs manual lookup | needs_update | Business fixed expense |

## Utilities

| Done | Service | Old Card/Account | Merchant Seen | Frequency | Last Charge | Amount Range | Update Link | Status | Notes |
|------|---------|------------------|---------------|-----------|-------------|--------------|-------------|--------|-------|
| [ ] | Verizon | Bank of America Visa 1234 | VERIZON WIRELESS | Monthly | 2026-04-08 | USD 95.00 | https://secure.verizon.com/vzauth/UI/Login | needs_update | Link source verified during review |
```

## Tips

- Use at least 3 months of statements for monthly subscriptions.
- Use 12-13 months if you want to catch annual renewals.
- Put each card/account in its own folder so the output can be grouped correctly.
- Include CSV statements when available; PDFs are fine, but CSVs are easier to verify.
- Put private statement/session data under `data/`. The folder is gitignored except for a placeholder.
- Leave source files untouched. The agent writes all working data separately.

## Limitations

- Billing-update URLs are best-effort. Some services change account pages or require app-only updates.
- Links should be verified during the run; static reference links are only search seeds.
- Merchant descriptors can be vague. You should review every item before relying on the checklist.
- One-time purchases can look recurring if they repeat in a short window.
- Annual services require enough statement history to detect reliably.

## Disclaimer

This tool is an organization assistant, not financial advice. Always verify statements, services, billing links, and card updates yourself before closing or replacing any account.
