#!/usr/bin/env python3
import argparse
import json
from collections import defaultdict
from pathlib import Path


CATEGORY_ORDER = [
    "Fixed Expenses",
    "Rent",
    "Utilities",
    "Insurance",
    "Software & Subscriptions",
    "Professional Services",
    "Marketing & Sales",
    "Financial Services",
    "Travel & Transportation",
    "Other Recurring",
    "Needs Review",
]

SCOPE_FILENAMES = {
    "business": "business-billing-updates.md",
    "personal": "personal-billing-updates.md",
}


def money(value, currency):
    if value in ("", None):
        return ""
    try:
        return f"{currency or 'USD'} {float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value)


def load_services(path):
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        return data.get("services", [])
    if isinstance(data, list):
        return data
    raise ValueError("reviewed services must be a list or object with a services array")


def normalize_scope(service):
    scope = (service.get("scope") or service.get("life_area") or "").strip().lower()
    if scope in {"biz", "work", "company"}:
        return "business"
    if scope in {"home", "household", "family"}:
        return "personal"
    if scope not in {"business", "personal"}:
        return "needs-review"
    return scope


def normalize_category(service):
    category = (service.get("expense_category") or service.get("category") or "").strip()
    if not category:
        return "Needs Review"
    lookup = {item.lower(): item for item in CATEGORY_ORDER}
    return lookup.get(category.lower(), category)


def write_scope_markdown(scope, services, output):
    categorized = defaultdict(list)
    for service in services:
        categorized[normalize_category(service)].append(service)

    title = "Business Billing Updates" if scope == "business" else "Personal Billing Updates"
    lines = [
        f"# {title}",
        "",
        "Use this while moving card-on-file billing to the new bank/card.",
        "",
    ]

    ordered_categories = [cat for cat in CATEGORY_ORDER if cat in categorized]
    ordered_categories.extend(sorted(cat for cat in categorized if cat not in CATEGORY_ORDER))

    for category in ordered_categories:
        lines.extend([f"## {category}", ""])
        lines.append("| Done | Service | Old Card/Account | Merchant Seen | Frequency | Last Charge | Amount Range | Update Link | Status | Notes |")
        lines.append("|------|---------|------------------|---------------|-----------|-------------|--------------|-------------|--------|-------|")
        for service in sorted(categorized[category], key=lambda item: (item.get("status", ""), item.get("service_name", ""))):
            examples = service.get("merchant_examples") or []
            if isinstance(examples, list):
                examples = "; ".join(examples[:3])
            amount = money(service.get("amount_min"), service.get("currency"))
            if service.get("amount_max") not in ("", None, service.get("amount_min")):
                amount = f"{amount} - {money(service.get('amount_max'), service.get('currency'))}"
            link = service.get("billing_update_url") or "Needs manual lookup"
            link_source = service.get("billing_link_source") or ""
            notes = service.get("notes") or ""
            if link_source:
                notes = f"{notes} Link source: {link_source}".strip()
            lines.append(
                "| [ ] | {service} | {account} | {merchant} | {frequency} | {last_charge} | {amount} | {link} | {status} | {notes} |".format(
                    service=service.get("service_name", ""),
                    account=service.get("account_label", ""),
                    merchant=str(examples).replace("|", "/"),
                    frequency=service.get("frequency", ""),
                    last_charge=service.get("last_charge_date", ""),
                    amount=amount,
                    link=link,
                    status=service.get("status", ""),
                    notes=notes.replace("|", "/"),
                )
            )
        lines.append("")

    output.write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="Package reviewed bank transition services.")
    parser.add_argument("--reviewed", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    reviewed = Path(args.reviewed)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    services = load_services(reviewed)
    services = [service for service in services if service.get("status") != "duplicate"]

    grouped = defaultdict(list)
    for service in services:
        grouped[normalize_scope(service)].append(service)

    written = []
    for scope in ("business", "personal"):
        if grouped.get(scope):
            filename = SCOPE_FILENAMES[scope]
            write_scope_markdown(scope, grouped[scope], output_dir / filename)
            written.append(filename)

    if grouped.get("needs-review"):
        write_scope_markdown("personal", grouped["needs-review"], output_dir / "needs-review-billing-updates.md")
        written.append("needs-review-billing-updates.md")

    print(json.dumps({
        "status": "pass",
        "service_count": len(services),
        "files": written,
        "scopes": sorted(grouped),
    }, indent=2))


if __name__ == "__main__":
    main()
