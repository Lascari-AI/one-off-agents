#!/usr/bin/env python3
"""
Build per-vault CSV files from reviewed password entries.

Reads the reviewed JSON and produces one CSV per vault category,
preserving the original 1Password CSV format exactly.

Usage:
    python build_export_csvs.py --reviewed "working/reviewed.json" \
                                --output-dir "output/"
"""

import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory


SUMMARY_TITLE = "# Password Organization Summary"
VAULT_TABLE = (
    "## Per-Vault Breakdown",
    "",
    "| File | Vault | Entries |",
    "|------|-------|---------|",
)


def previous_vault_files(summary_path):
    """Read the list of CSVs recorded by the previous export, including older versions."""
    if summary_path.is_symlink() or not summary_path.is_file():
        return set()

    try:
        summary = summary_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return set()
    if not summary.startswith(f"{SUMMARY_TITLE}\n"):
        return set()
    _, _, table = summary.partition("\n" + "\n".join(VAULT_TABLE) + "\n")

    filenames = set()
    for line in table.split("\n"):
        match = re.fullmatch(r"\| ([^|\x00]+\.csv) \| .* \| [0-9]+ \|", line)
        if not match or Path(match[1]).name != match[1]:
            break
        filenames.add(match[1])
    return filenames


def write_vault_csv(file, headers, entries):
    writer = csv.DictWriter(file, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for entry in entries:
        row = entry["original_row"]
        if not isinstance(row, dict):
            raise ValueError("each exportable entry must have an original_row object")
        writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description="Build per-vault CSV exports")
    parser.add_argument("--reviewed", required=True, help="Path to reviewed.json")
    parser.add_argument("--output-dir", required=True, help="Output directory for CSVs")

    args = parser.parse_args()

    reviewed_path = Path(args.reviewed)
    output_dir = Path(args.output_dir)
    with open(reviewed_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    entries = data["entries"]
    headers = data["stats"]["headers"]
    vault_categories = {vc["key"]: vc for vc in data.get("vault_categories", [])}

    if not isinstance(entries, list):
        parser.error("reviewed entries must be a list")
    if (
        not isinstance(headers, list)
        or not headers
        or not all(isinstance(header, str) for header in headers)
    ):
        parser.error("reviewed headers must be a non-empty list of strings")

    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "summary.md"
    previous_files = previous_vault_files(summary_path)

    # Finish building every output before changing any existing export.
    with TemporaryDirectory(dir=output_dir) as staging:
        staging_dir = Path(staging)
        result = build_exports(entries, headers, vault_categories, staging_dir)
        current_files = [entry["file"] for entry in result["files"]]

        for filename in [*current_files, summary_path.name]:
            destination = output_dir / filename
            if destination.is_symlink() or (destination.exists() and not destination.is_file()):
                parser.error(f"cannot replace export destination: {destination}")

        # Keep the old summary until cleanup succeeds so a retry can find stale files.
        for filename in sorted(previous_files.difference(current_files)):
            stale = output_dir / filename
            if not stale.is_symlink() and stale.is_file():
                stale.unlink(missing_ok=True)

        for filename in current_files:
            (staging_dir / filename).replace(output_dir / filename)
        (staging_dir / summary_path.name).replace(summary_path)

    for entry in result["files"]:
        print(f"Written: {entry['file']} ({entry['entries']} entries)")
    print(f"\nSummary: {summary_path}")
    print(f"\nResult: {json.dumps(result)}")


def build_exports(entries, headers, vault_categories, staging_dir):
    # Group entries by vault
    vaults = {}
    excluded = []

    for entry in entries:
        vault = entry.get("vault")
        if (
            not isinstance(vault, str)
            or not vault
            or Path(f"{vault}.csv").name != f"{vault}.csv"
            or any(char in vault for char in "|\r\n\x00")
        ):
            raise ValueError("each reviewed entry must have a vault key that forms a filename")
        if vault == "_excluded":
            excluded.append(entry)
            continue
        if vault not in vaults:
            vaults[vault] = []
        vaults[vault].append(entry)

    # Write one CSV per vault
    files_written = []
    total_rows = 0

    for vault_key, vault_entries in sorted(vaults.items()):
        csv_path = staging_dir / f"{vault_key}.csv"

        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            write_vault_csv(f, headers, vault_entries)

        count = len(vault_entries)
        total_rows += count
        display_name = vault_categories.get(vault_key, {}).get("display_name", vault_key)
        files_written.append({
            "file": csv_path.name,
            "vault_key": vault_key,
            "display_name": display_name,
            "entries": count,
        })

    # Write summary report
    today = datetime.now().strftime("%Y-%m-%d %H:%M")

    summary_lines = [
        SUMMARY_TITLE,
        "",
        f"> **Generated**: {today}",
        f"> **Total Entries**: {total_rows}",
        f"> **Vaults**: {len(files_written)}",
        "",
        *VAULT_TABLE,
    ]

    method_counts = {}
    for entry in entries:
        m = entry.get("method", "unknown")
        method_counts[m] = method_counts.get(m, 0) + 1

    for fw in files_written:
        summary_lines.append(f"| {fw['file']} | {fw['display_name']} | {fw['entries']} |")

    summary_lines.extend([
        "",
        "## Classification Methods",
        "",
        "| Method | Count |",
        "|--------|-------|",
    ])
    for method, count in sorted(method_counts.items()):
        summary_lines.append(f"| {method} | {count} |")

    if excluded:
        summary_lines.extend([
            "",
            f"## Excluded Entries: {len(excluded)}",
            "",
        ])
        for entry in excluded:
            title = entry.get("original_row", {}).get("Title", "Unknown")
            summary_lines.append(f"- {title}")

    summary_lines.extend([
        "",
        "## How to Import into 1Password",
        "",
        "1. Open 1Password",
        "2. Create a vault for each category (if not already existing)",
        "3. For each CSV file above:",
        "   - Go to **File → Import**",
        "   - Select **CSV** as the format",
        "   - Choose the CSV file",
        "   - Select the target vault",
        "4. Verify the imported entries look correct",
        "",
    ])

    (staging_dir / "summary.md").write_text("\n".join(summary_lines), encoding="utf-8")

    return {
        "files": files_written,
        "total_rows": total_rows,
        "excluded": len(excluded),
    }


if __name__ == "__main__":
    main()
