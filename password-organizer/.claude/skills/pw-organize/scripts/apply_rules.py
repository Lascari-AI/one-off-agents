#!/usr/bin/env python3
"""
Apply deterministic categorization rules to parsed password entries.

Reads the parsed entries JSON and the intake.md, applies email-match,
domain-match, and user-defined rules in priority order.

Usage:
    python apply_rules.py --entries "working/parsed_entries.json" \
                          --intake "working/intake.md" \
                          --output "working/rules_result.json"
"""

import argparse
import json
import re
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from urllib.parse import urlsplit


# Load by path so callers can import this script directly from a file.
_columns_spec = spec_from_file_location(
    "csv_columns", Path(__file__).resolve().with_name("csv_columns.py"),
)
csv_columns = module_from_spec(_columns_spec)
_columns_spec.loader.exec_module(csv_columns)


def parse_intake_values(section: str, label: str, marker: str) -> list[str]:
    """Read comma- or semicolon-separated values from plain or bold labels."""
    pattern = rf"(?:\*\*{label}\*\*|{label}):\s*(.+)"
    return [
        value.strip().lower()
        for values in re.findall(pattern, section)
        for value in re.split(r"[,;]", values)
        if marker in value
    ]


def parse_intake(intake_path: Path) -> dict:
    """Parse intake.md to extract rules data."""
    content = intake_path.read_text()
    data = {
        "personal_emails": [],
        "business_emails": [],
        "client_emails": [],
        "business_domains": [],
        "client_domains": [],
        "vault_categories": [],
        "user_rules": [],
        "email_to_vault": {},
        "domain_to_vault": {},
    }

    # Parse vault categories table
    vault_section = re.search(
        r"## Vault Categories\n<!-- STATUS: complete -->\n(.*?)(?=\n## |\Z)",
        content, re.DOTALL
    )
    if vault_section:
        for line in vault_section.group(1).splitlines():
            match = re.search(r"\|\s*([^\s|]+)\s*\|([^|]+)\|([^|]*)\|", line)
            if not match:
                continue
            key = match.group(1)
            if key == "Key" or key.startswith("-"):
                continue
            data["vault_categories"].append({
                "key": key,
                "display_name": match.group(2).strip(),
                "description": match.group(3).strip(),
            })

    # Parse identity section for emails and domains
    identity_section = re.search(
        r"## Identity\n<!-- STATUS: complete -->\n(.*?)(?=\n## |\Z)",
        content, re.DOTALL
    )
    if identity_section:
        section = identity_section.group(1)
        data["personal_emails"] = parse_intake_values(section, r"[Pp]ersonal [Ee]mails?", "@")
        data["business_emails"] = parse_intake_values(section, r"[Bb]usiness [Ee]mails?", "@")
        data["business_domains"] = parse_intake_values(section, r"[Bb]usiness [Dd]omains?", ".")

    # Parse past clients section
    clients_section = re.search(
        r"## Past Clients\n<!-- STATUS: complete -->\n(.*?)(?=\n## |\Z)",
        content, re.DOTALL
    )
    if clients_section:
        section = clients_section.group(1)
        data["client_emails"] = parse_intake_values(section, r"[Cc]lient [Ee]mails?", "@")
        data["client_domains"] = parse_intake_values(section, r"[Cc]lient [Dd]omains?", ".")

    # Parse user-defined rules section
    rules_section = re.search(
        r"## Categorization Rules\n<!-- STATUS: complete -->\n(.*?)(?=\n## |\Z)",
        content, re.DOTALL
    )
    if rules_section:
        for match in re.finditer(r"[-*]\s+(.+?)→\s*(\S+)", rules_section.group(1)):
            data["user_rules"].append({
                "pattern": match.group(1).strip().lower(),
                "vault": match.group(2).strip(),
            })

    # Build email→vault mapping
    # Determine vault keys for personal/business/clients by finding
    # vault categories that match those concepts
    vault_keys = {vc["key"]: vc for vc in data["vault_categories"]}

    for email in data["personal_emails"]:
        # Find a vault key that matches "personal"
        for key in vault_keys:
            if "personal" in key.lower():
                data["email_to_vault"][email] = key
                break

    for email in data["business_emails"]:
        for key in vault_keys:
            if "business" in key.lower():
                data["email_to_vault"][email] = key
                break

    for email in data["client_emails"]:
        for key in vault_keys:
            if "client" in key.lower():
                data["email_to_vault"][email] = key
                break

    # Build domain→vault mapping
    for domain in data["business_domains"]:
        for key in vault_keys:
            if "business" in key.lower():
                data["domain_to_vault"][domain] = key
                break

    for domain in data["client_domains"]:
        for key in vault_keys:
            if "client" in key.lower():
                data["domain_to_vault"][domain] = key
                break

    return data


def extract_hostname(address: str) -> str:
    """Read the host, excluding URL credentials, ports, and paths."""
    if not address.startswith("//") and not re.match(r"[a-z][a-z0-9+.-]*://", address, re.IGNORECASE):
        address = "//" + address
    try:
        return urlsplit(address).hostname or ""
    except ValueError:
        return ""


def match_domain(entry_domain: str, known_domains: dict) -> str | None:
    """Check if entry domain matches any known domain (including subdomains)."""
    host = extract_hostname(entry_domain)
    if not host:
        return None
    for domain, vault in known_domains.items():
        if host == domain or host.endswith("." + domain):
            return vault
    return None


def apply_user_rules(entry: dict, user_rules: list) -> str | None:
    """Check if entry matches any user-defined rules."""
    original = entry.get("original_row", {})
    title = csv_columns.first_nonempty_column(original, csv_columns.TITLE_COLUMNS).lower()
    url = csv_columns.first_nonempty_column(original, csv_columns.URL_COLUMNS).lower()
    username = csv_columns.first_nonempty_column(original, csv_columns.USERNAME_COLUMNS).lower()
    domain = entry.get("_parsed_domain", "").lower()

    for rule in user_rules:
        pattern = rule["pattern"]
        # Check if pattern matches title, url, username, or domain
        if pattern in title or pattern in url or pattern in username or pattern in domain:
            return rule["vault"]
    return None


def main():
    parser = argparse.ArgumentParser(description="Apply categorization rules")
    parser.add_argument("--entries", required=True, help="Path to parsed_entries.json")
    parser.add_argument("--intake", required=True, help="Path to intake.md")
    parser.add_argument("--output", required=True, help="Output path for rules_result.json")

    args = parser.parse_args()

    entries_path = Path(args.entries)
    intake_path = Path(args.intake)
    output_path = Path(args.output)

    with open(entries_path, "r", encoding="utf-8") as f:
        parsed = json.load(f)

    intake_data = parse_intake(intake_path)
    entries = parsed["entries"]

    matched = 0
    unmatched = 0
    method_counts = {}

    for entry in entries:
        method = None
        flag = None

        # Priority 1: User-defined rules
        vault = apply_user_rules(entry, intake_data["user_rules"])
        if vault:
            method = "rule:user-defined"
        else:
            email = entry.get("_parsed_email", "").lower()
            domain = entry.get("_parsed_domain", "")
            email_vault = intake_data["email_to_vault"].get(email)
            domain_vault = match_domain(domain, intake_data["domain_to_vault"])

            # Priority 2: Email match
            if email_vault:
                vault = email_vault
                method = "rule:email-match"
                if domain_vault and domain_vault != email_vault:
                    flag = "ambiguous"
            # Priority 3: Domain match
            elif domain_vault:
                vault = domain_vault
                method = "rule:domain-match"

        entry["vault"] = vault
        entry["method"] = method
        entry["confidence"] = "high" if vault else None
        entry["flag"] = flag
        entry["notes"] = None

        if vault:
            matched += 1
            method_counts[method] = method_counts.get(method, 0) + 1
        else:
            unmatched += 1

    result = {
        "stats": parsed["stats"],
        "vault_categories": intake_data["vault_categories"],
        "entries": entries,
        "rule_summary": {
            "matched": matched,
            "unmatched": unmatched,
            "by_method": method_counts,
        },
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print(f"\nRule application complete:")
    print(f"  Matched: {matched}")
    print(f"  Unmatched: {unmatched}")
    print(f"  By method: {method_counts}")
    print(f"  Output: {output_path}")


if __name__ == "__main__":
    main()
