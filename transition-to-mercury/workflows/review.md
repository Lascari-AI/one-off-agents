# Review Workflow

Review detected services and finalize which ones need card updates.

## Files

```text
{session}/working/service_candidates.json
{session}/working/reviewed_services.json
references/billing-links.md
```

## Steps

1. Load `service_candidates.json`.
2. Group candidates by `account_label`.
3. Show compact service summaries:
   - Service
   - Business/personal scope
   - Expense category
   - Merchant examples
   - Frequency
   - Last charge
   - Amount range
   - Confidence
   - Link status
   - Current status
4. Ask for confirmation in batches where possible.
5. Set each service status to one of:
   - `needs_update`
   - `already_updated`
   - `not_needed`
   - `cancelled`
   - `unknown`
   - `duplicate`
6. Confirm or correct:
   - `scope`: `business`, `personal`, or `needs-review`
   - `expense_category`: `Fixed Expenses`, `Rent`, `Utilities`, `Insurance`, `Software & Subscriptions`, `Professional Services`, `Marketing & Sales`, `Financial Services`, `Travel & Transportation`, `Other Recurring`, or `Needs Review`
7. Resolve billing links:
   - For every service marked `needs_update`, use available internet/search tools to find or verify the billing-update link.
   - Prefer official service pages, official billing/payment settings pages, or official help-center pages.
   - Search with targeted queries such as `{service} update payment method`, `{service} billing settings`, `{service} change card`, and `{service} account billing`.
   - Use `references/billing-links.md` only as seed knowledge to verify.
   - Set `billing_link_source` to the official page or help article URL used to justify the link.
   - Use `link_research_notes` for the search query or short source rationale.
   - If no reliable official link is found, leave `billing_update_url` and `billing_link_source` blank and keep `Needs manual lookup` in notes.
8. Write:

```json
{
  "services": []
}
```

to `working/reviewed_services.json`.

## Behavior

- Do not ask one question per service when a batch confirmation is reasonable.
- Keep duplicates in reviewed JSON with `status: duplicate`; packaging omits them.
- If the user is unsure, use `unknown`.
- Do not invent links from memory. Verify with search before finalizing a URL.
