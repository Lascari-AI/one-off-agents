#!/usr/bin/env python3
"""
Validate exported per-vault CSV files against the reviewed data.

Checks that each vault CSV contains the reviewed rows with their
expected multiplicities, and that CSV headers match the original format.

Usage:
    python validate_export.py --reviewed "working/reviewed.json" \
                              --output-dir "output/"
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from io import StringIO
from pathlib import Path

from build_export_csvs import write_vault_csv


def expected_row_counts(headers, entries):
    csv_text = StringIO(newline="")
    write_vault_csv(csv_text, headers, entries)
    csv_text.seek(0)
    reader = csv.reader(csv_text)
    next(reader)  # Skip the header.
    return Counter(tuple(row) for row in reader if row)


def main():
    parser = argparse.ArgumentParser(description="Validate per-vault CSV exports")
    parser.add_argument("--reviewed", required=True, help="Path to reviewed.json")
    parser.add_argument("--output-dir", required=True, help="Directory containing output CSVs")

    args = parser.parse_args()

    reviewed_path = Path(args.reviewed)
    output_dir = Path(args.output_dir)

    with open(reviewed_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    entries = data["entries"]
    expected_headers = data["stats"]["headers"]

    errors = []
    total_checks = 0

    # Group expected entries per vault (excluding _excluded)
    expected_by_vault = defaultdict(list)
    expected_total = 0
    for entry in entries:
        vault = entry.get("vault")
        if vault == "_excluded":
            continue
        expected_by_vault[vault].append(entry)
        expected_total += 1

    # Check each expected vault CSV exists
    actual_total = 0
    for vault_key, expected_entries in expected_by_vault.items():
        csv_path = output_dir / f"{vault_key}.csv"

        # Check file exists
        if not csv_path.exists():
            errors.append({
                "check": "file_exists",
                "vault": vault_key,
                "expected": str(csv_path),
                "actual": "NOT FOUND",
            })
            total_checks += 1
            continue

        # Read the CSV
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            actual_headers = next(reader, [])
            actual_rows = Counter(tuple(row) for row in reader if row)

        # Check headers match
        headers_match = actual_headers == expected_headers
        if not headers_match:
            errors.append({
                "check": "headers_match",
                "vault": vault_key,
                "expected_columns": len(expected_headers),
                "actual_columns": len(actual_headers),
            })
        total_checks += 1

        # Check row count and contents as one check.
        expected_count = len(expected_entries)
        actual_count = sum(actual_rows.values())
        actual_total += actual_count
        if actual_count != expected_count:
            errors.append({
                "check": "row_count",
                "vault": vault_key,
                "expected": expected_count,
                "actual": actual_count,
            })
        elif headers_match:
            expected_rows = expected_row_counts(expected_headers, expected_entries)
            if actual_rows != expected_rows:
                errors.append({
                    "check": "row_contents",
                    "vault": vault_key,
                    "missing": sum((expected_rows - actual_rows).values()),
                    "unexpected": sum((actual_rows - expected_rows).values()),
                })
        total_checks += 1

    # Check no extra CSV files exist that aren't in expected vaults
    csv_files = set(p.stem for p in output_dir.glob("*.csv"))
    expected_files = set(expected_by_vault.keys())
    extra_files = csv_files - expected_files
    if extra_files:
        errors.append({
            "check": "no_extra_files",
            "expected": sorted(expected_files),
            "actual": sorted(csv_files),
            "extra": sorted(extra_files),
        })
    total_checks += 1

    # Check total row count
    if actual_total != expected_total:
        errors.append({
            "check": "total_count",
            "expected": expected_total,
            "actual": actual_total,
        })
    total_checks += 1

    # Check summary.md exists
    summary_path = output_dir / "summary.md"
    if not summary_path.exists():
        errors.append({
            "check": "summary_exists",
            "expected": str(summary_path),
            "actual": "NOT FOUND",
        })
    total_checks += 1

    result = {
        "status": "pass" if not errors else "fail",
        "checks": total_checks,
        "errors": errors,
        "summary": {
            "expected_entries": expected_total,
            "actual_entries": actual_total,
            "vaults": len(expected_by_vault),
        },
    }

    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
