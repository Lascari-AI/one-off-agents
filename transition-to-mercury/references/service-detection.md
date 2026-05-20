# Service Detection Guidance

## Include

Include charges that represent a service likely to keep billing the old card:

- Monthly, quarterly, annual, or usage-based subscriptions
- SaaS, cloud, AI, app stores, developer tools, hosting, domains
- Utilities, phone, internet, insurance, gyms, memberships
- Card-on-file marketplaces or ad platforms
- Professional tools with repeated billing
- Any merchant the user explicitly says to include

## Usually Exclude

Exclude unless the user asks otherwise:

- Card payments, transfers, balance adjustments, credits, interest, fees
- ATM, cash advance, check, wire, ACH transfer descriptors
- Restaurants, groceries, gas, hotels, airlines, retail purchases with no recurring pattern
- Refunds and chargebacks
- One-time medical, repair, or shopping purchases

## Confidence

Use these confidence levels:

- `high`: clear service name and repeated cadence or known subscription descriptor
- `medium`: likely service, but cadence or descriptor is imperfect
- `low`: vague descriptor, one occurrence, or multiple possible services

## Cadence Detection

Consider a service recurring when one of these is true:

- Same normalized merchant appears in 2+ monthly periods
- Same normalized merchant appears with similar amount at a regular interval
- Merchant is a known subscription/autopay provider even with one charge
- Annual renewal appears once but statement coverage is long enough or descriptor says annual

## Merchant Normalization

Normalize noisy descriptors:

- Remove payment processor prefixes such as `SQ *`, `TST*`, `PAYPAL *`, `STRIPE`, `SP`.
- Keep the processor in notes if it affects confidence.
- Collapse obvious variants: `GOOGLE *YOUTUBE`, `YOUTUBE PREMIUM` -> `YouTube`.
- Preserve the raw descriptor in `merchant_examples`.

## Status Values

Review status must be one of:

- `needs_update`
- `already_updated`
- `not_needed`
- `cancelled`
- `unknown`
- `duplicate`

## Required Candidate Fields

```json
{
  "service_name": "OpenAI",
  "account_label": "Bank of America Visa 1234",
  "merchant_examples": ["OPENAI *CHATGPT SUBSCR"],
  "frequency": "monthly",
  "last_charge_date": "2026-03-14",
  "amount_min": 20.0,
  "amount_max": 20.0,
  "currency": "USD",
  "scope": "business",
  "expense_category": "Software & Subscriptions",
  "confidence": "high",
  "needs_update": true,
  "billing_update_url": "https://chatgpt.com/#settings",
  "billing_link_source": "https://help.openai.com/",
  "link_research_notes": "Verified through official help/account pages during review.",
  "status": "needs_update",
  "notes": "ChatGPT subscription."
}
```
