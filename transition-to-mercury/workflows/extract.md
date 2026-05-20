# Extract Workflow

Read statements, normalize charges, and identify likely services that need billing updates.

## Files

```text
{session}/working/intake.md
{session}/working/transactions.json
{session}/working/service_candidates.json
references/service-detection.md
references/billing-links.md
```

## Prerequisites

- Intake exists and is complete.
- Statement files exist under `source-statements/`.

## Steps

1. Read intake, service detection guidance, and billing links.
2. Build a manifest of statement files under `source-statements/`.
3. Extract card charges into normalized records:

```json
{
  "source_file": "",
  "account_label": "",
  "statement_period": "YYYY-MM",
  "date": "YYYY-MM-DD",
  "merchant_raw": "",
  "merchant_normalized": "",
  "amount": 0.0,
  "currency": "USD",
  "direction": "charge",
  "notes": ""
}
```

4. Exclude payments, credits, interest, fees, balance transfers, cash advances, and statement summary rows.
5. Write all normalized records to `working/transactions.json`.
6. Group charges into service candidates using `references/service-detection.md`.
7. For each candidate service, research a billing-update URL using available internet/search tools.
8. Prefer official sources:
   - the service's own account settings page
   - official billing/payment settings pages
   - official help-center articles that describe updating payment methods
   - app-store subscription management pages when billing is clearly through Apple or Google
9. Use `references/billing-links.md` only as seed knowledge. If it suggests a URL, verify that URL or find a current official source before adding it.
10. Record the researched link and source quality in candidate notes.
11. If no reliable official link is found, leave `billing_update_url` blank and add `Needs manual lookup` in notes.
12. Write:

```json
{
  "services": []
}
```

to `working/service_candidates.json`.

## Candidate Shape

```json
{
  "service_name": "",
  "account_label": "",
  "merchant_examples": [],
  "frequency": "monthly|quarterly|annual|usage_based|one_time_possible|unknown",
  "first_charge_date": "",
  "last_charge_date": "",
  "charge_count": 0,
  "amount_min": 0.0,
  "amount_max": 0.0,
  "currency": "USD",
  "scope": "business|personal|needs-review",
  "expense_category": "Fixed Expenses|Rent|Utilities|Insurance|Software & Subscriptions|Professional Services|Marketing & Sales|Financial Services|Travel & Transportation|Other Recurring|Needs Review",
  "confidence": "high|medium|low",
  "needs_update": true,
  "billing_update_url": "",
  "billing_link_source": "",
  "link_research_notes": "",
  "status": "needs_update|already_updated|not_needed|cancelled|unknown|duplicate",
  "notes": ""
}
```

## Behavior

- Do not print full statement contents.
- If PDF extraction is partial, continue and flag that file in notes.
- Treat this as a candidate list until review.
- Do not invent billing links. A blank URL with `Needs manual lookup` is better than an unverified link.
- Search each candidate service separately. Batch search is fine, but each service needs its own link decision.
- Use the intake context to classify each service as business or personal when possible.
- Use practical expense categories. Rent, utilities, insurance, and fixed expenses should not be buried under generic subscriptions.
