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

    vault_keys = [category["key"] for category in data["vault_categories"]]
    # Preserve intake order for distinct keys and every assignment to a repeated key.
    for kind, groups in (
        ("email", ("personal", "business", "client")),
        ("domain", ("business", "client")),
    ):
        assignments = {}
        for group in groups:
            vault = next((key for key in vault_keys if group in key.lower()), None)
            if vault:
                for value in data[f"{group}_{kind}s"]:
                    assignments.setdefault(value, []).append(vault)
        data[f"{kind}_vault_candidates"] = assignments
        data[f"{kind}_to_vault"] = {
            value: candidates[-1] for value, candidates in assignments.items()
        }

    return data


def matching_domain_vaults(entry_domain: str, known_domains: dict[str, list[str]]) -> list[str]:
    """Return matching vaults, preserving existing port-specific assignments."""
    address = entry_domain.strip()
    if not address.startswith("//") and not re.match(r"[a-z][a-z0-9+.-]*://", address, re.IGNORECASE):
        address = "//" + address
    try:
        parsed = urlsplit(address)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return []
    if not host:
        return []

    # A saved port-specific rule previously won before bare hosts could match.
    hosts = [host]
    if port is not None:
        literal = f"[{host}]" if ":" in host else host
        hosts.insert(0, f"{literal}:{port}")
    return [
        vault
        for candidate in hosts
        for domain, vaults in known_domains.items()
        if candidate == domain or candidate.endswith("." + domain)
        for vault in reversed(vaults)
    ]


def matching_user_rule_vaults(entry: dict, user_rules: list) -> list[str]:
    """Return the targets of matching user-defined rules in rule order."""
    original = entry.get("original_row", {})
    title = csv_columns.first_nonempty_column(original, csv_columns.TITLE_COLUMNS).lower()
    url = csv_columns.first_nonempty_column(original, csv_columns.URL_COLUMNS).lower()
    username = csv_columns.first_nonempty_column(original, csv_columns.USERNAME_COLUMNS).lower()
    domain = entry.get("_parsed_domain", "").lower()

    vaults = []
    for rule in user_rules:
        pattern = rule["pattern"]
        # Check if pattern matches title, url, username, or domain
        if pattern in title or pattern in url or pattern in username or pattern in domain:
            vaults.append(rule["vault"])
    return vaults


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
        vault = None
        method = None

        # Priority 1: User-defined rules
        candidates = matching_user_rule_vaults(entry, intake_data["user_rules"])
        if candidates:
            vault = candidates[0]
            method = "rule:user-defined"
        else:
            email = entry.get("_parsed_email", "").lower()
            domain = entry.get("_parsed_domain", "")
            email_vaults = intake_data["email_vault_candidates"].get(email, [])
            domain_vaults = matching_domain_vaults(domain, intake_data["domain_vault_candidates"])
            candidates = email_vaults + domain_vaults

            # Priority 2: Email match
            if email_vaults:
                vault = email_vaults[-1]
                method = "rule:email-match"
            # Priority 3: Domain match
            elif domain_vaults:
                vault = domain_vaults[0]
                method = "rule:domain-match"

        entry["vault"] = vault
        entry["method"] = method
        entry["confidence"] = "high" if vault else None
        entry["flag"] = "ambiguous" if any(candidate != vault for candidate in candidates) else None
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
