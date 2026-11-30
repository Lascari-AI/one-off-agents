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
import fcntl
import hashlib
import json
import os
import stat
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


def fingerprint(path):
    info = path.lstat()
    return [info.st_dev, info.st_ino, info.st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest()]


def publish(output_dir, staging, filenames):
    # Keep recovery metadata outside the directory of importable exports.
    manifest = output_dir.with_name(f".{output_dir.name}.vault-export.json")
    owned = {}
    if manifest.is_symlink():
        raise ValueError(f"cannot replace export manifest: {manifest}")
    if manifest.exists():
        record = json.loads(manifest.read_text(encoding="utf-8"))
        if record.get("format") != "vault-export-1":
            raise ValueError(f"unrecognized export manifest: {manifest}")
        owned = record["files"]

    current = {}
    targets = {}
    for name in [*filenames, "summary.md"]:
        dest = output_dir / name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"cannot replace export destination: {dest}")
        source = staging / name
        mode = stat.S_IMODE(dest.stat().st_mode) if dest.exists() else 0o600
        source.chmod(mode & 0o600)
        targets[dest] = source
        if name in filenames:
            current[name] = [fingerprint(source)]

    for name, identities in owned.items():
        if name in current or Path(name).name != name or not name.endswith(".csv"):
            continue
        dest = output_dir / name
        if not dest.is_symlink() and dest.is_file() and fingerprint(dest) in identities:
            targets[dest] = None

    def save_manifest(files):
        with TemporaryDirectory(dir=manifest.parent) as temp:
            path = Path(temp) / "manifest"
            path.write_text(json.dumps({"format": "vault-export-1", "files": files}), encoding="utf-8")
            path.chmod(0o600)
            path.replace(manifest)

    # Record both generations first. A retry can identify a partial export
    # even when the next review assigns different vaults.
    pending = dict(owned)
    for name, identities in current.items():
        pending[name] = owned.get(name, []) + identities
    backups = {}
    for index, dest in enumerate(targets):
        if dest.exists():
            backup = staging / f"backup-{index}"
            os.link(dest, backup)
            backups[dest] = backup
    save_manifest(pending)
    changed = []
    try:
        for dest, source in targets.items():
            if source is None:
                dest.unlink()
            else:
                source.replace(dest)
            changed.append(dest)
        save_manifest(current)
    except OSError:
        for dest in reversed(changed):
            if dest in backups:
                os.replace(backups[dest], dest)
            else:
                dest.unlink(missing_ok=True)
        raise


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
    # Serialize publication and ownership checks for this export directory.
    directory_fd = os.open(output_dir, os.O_RDONLY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        with TemporaryDirectory(dir=output_dir) as staging:
            staging_dir = Path(staging)
            result = build_exports(entries, headers, vault_categories, staging_dir)
            publish(output_dir.resolve(), staging_dir, [entry["file"] for entry in result["files"]])
    finally:
        os.close(directory_fd)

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
        display = " ".join(fw["display_name"].splitlines()).replace("|", r"\|")
        summary_lines.append(f"| {fw['file']} | {display} | {fw['entries']} |")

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
