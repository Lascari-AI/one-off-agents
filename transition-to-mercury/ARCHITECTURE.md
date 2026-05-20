# Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    Bank Transition — Data Flow                              │
└─────────────────────────────────────────────────────────────────────────────┘


  ┌──────────────┐      ┌───────────────┐      ┌──────────────┐      ┌──────────────┐
  │  1. INTAKE   │ ───▶ │  2. EXTRACT   │ ───▶ │  3. REVIEW   │ ───▶ │  4. PACKAGE  │
  │  Interview   │      │ Statements    │      │ Human check  │      │ Checklist    │
  └──────┬───────┘      └──────┬────────┘      └──────┬───────┘      └──────┬───────┘
         │                     │                      │                     │
         ▼                     ▼                      ▼                     ▼
    intake.md          transactions.json       reviewed_services.json  markdown docs


═══════════════════════════════════════════════════════════════════════════════
  PHASE 0 — INITIALIZE
═══════════════════════════════════════════════════════════════════════════════

  Ask Codex: "Initialize a bank transition session named mercury-transition."

  Creates:

  ┌─────────────────────────────┐
  │ mercury-transition/         │
  │ ├── source-statements/      │
  │ ├── working/                │
  │ │   └── intake.md           │
  │ └── output/                 │
  └─────────────────────────────┘


═══════════════════════════════════════════════════════════════════════════════
  PHASE 1 — INTAKE
═══════════════════════════════════════════════════════════════════════════════

  Ask Codex: "Run intake for mercury-transition."

  The intake captures:

  - Source cards/accounts being replaced
  - Destination bank/card details
  - Statement period coverage
  - Whether to include personal, business, household, or all services
  - Known services already updated
  - Ignore rules for one-off merchants, reimbursements, transfers, fees, and cash-like activity

  Output:

  working/intake.md


═══════════════════════════════════════════════════════════════════════════════
  PHASE 2 — EXTRACT
═══════════════════════════════════════════════════════════════════════════════

  Ask Codex: "Extract services from the mercury-transition statements."

  The agent reads every file under source-statements/. CSV files can be parsed
  directly. PDFs are read by the coding agent and converted into normalized
  transaction records.

  Normalized transaction:

  ```json
  {
    "source_file": "source-statements/Bank of America Visa 1234/2026-03.pdf",
    "account_label": "Bank of America Visa 1234",
    "statement_period": "2026-03",
    "date": "2026-03-14",
    "merchant_raw": "OPENAI *CHATGPT SUBSCR",
    "merchant_normalized": "OpenAI",
    "amount": 20.00,
    "currency": "USD",
    "direction": "charge"
  }
  ```

  After extraction, the service detector groups charges into candidates using:

  - Merchant normalization
  - Repeated monthly, quarterly, or annual cadence
  - Similar amounts
  - Known subscription/service descriptors
  - Exclusion of payments, credits, interest, fees, transfers, and ATM/cash activity
  - Internet/search verification for each candidate billing-update link

  Output:

  - working/transactions.json
  - working/service_candidates.json


═══════════════════════════════════════════════════════════════════════════════
  PHASE 3 — REVIEW
═══════════════════════════════════════════════════════════════════════════════

  Ask Codex: "Review the mercury-transition service candidates."

  The review walks through service candidates by account/card:

  - Confirm real services that need card updates
  - Mark services already updated
  - Mark not needed, unknown, cancelled, or duplicate
  - Fill missing service names
  - Search for or verify billing-update links for each service marked needs_update
  - Resolve ambiguous merchants

  Output:

  working/reviewed_services.json


═══════════════════════════════════════════════════════════════════════════════
  PHASE 4 — PACKAGE
═══════════════════════════════════════════════════════════════════════════════

  Ask Codex: "Package the mercury-transition billing update checklist."

  The packaging script creates deterministic outputs from the reviewed JSON:

  - output/business-billing-updates.md
  - output/personal-billing-updates.md
  - output/needs-review-billing-updates.md if needed

  The markdown checklists are organized by business/personal and then by
  expense category. Old card/account remains visible in each table row.


═══════════════════════════════════════════════════════════════════════════════
  DATA LINEAGE
═══════════════════════════════════════════════════════════════════════════════

  source-statements/*
       │
       ▼
  working/transactions.json
       │
       ▼
  working/service_candidates.json
       │
       ▼
  working/reviewed_services.json
       │
       ▼
  output/business-billing-updates.md
  output/personal-billing-updates.md
  output/needs-review-billing-updates.md
