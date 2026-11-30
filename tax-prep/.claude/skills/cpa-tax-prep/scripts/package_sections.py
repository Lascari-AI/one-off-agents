#!/usr/bin/env python3
"""Prepare, record, and verify independently resumable tax package jobs."""

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

from merge_sections import EXPECTED_SECTIONS, load_section, validate_currency_values


# Each job owns all of its outputs, including the two written by the tax job.
JOBS = {
    "income": ("Income {year}.md", ("income",)),
    "business_expenses": ("Expenses * {year}.md", ("business_expenses",)),
    "personal_deductions": ("Personal Deductions {year}.md", ("personal_deductions",)),
    "home_office": ("Personal Deductions {year}.md", ("home_office",)),
    "estimated_taxes_and_retirement": ("Estimated Taxes {year}.md", ("estimated_taxes", "retirement")),
    "health_insurance": ("Health Insurance {year}.md", ("health_insurance",)),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def job_inputs(writeup, year, job, snapshot=None):
    pattern, _ = JOBS[job]
    intake = writeup / "intake.md"
    sources = sorted(path for path in (writeup / "final").glob(pattern.format(year=year)) if path.is_file())
    if job == "home_office":
        sources.append(intake)

    # Every worker sees intake context, even if only home_office reads the file.
    inputs = {}
    for path in set(sources) | {intake}:
        relative = path.relative_to(writeup)
        content = path.read_bytes()
        inputs[str(relative)] = hashlib.sha256(content).hexdigest()
        if snapshot is not None:
            target = snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    if snapshot is not None:
        sources = [snapshot / path.relative_to(writeup) for path in sources]
    return sources, {"year": year, "files": inputs}


# Required row fields read by the workbook builder. Missing collections are empty.
ROW_FIELDS = {
    "income": {"monthly": "month amount", "interest": "source amount", "by_source": "source annual_total"},
    "business_expenses": {
        "recurring": "vendor monthly_amount months_charged annual_total category",
        "one_time": "date vendor amount category", "excluded": "date payee amount",
    },
    "personal_deductions": {None: "type vendor annual_total"},
    "home_office": {"locations": "description months office_sqft home_sqft office_pct monthly_rent monthly_deduction months_count subtotal"},
    "estimated_taxes": {"payments": "authority quarter date_paid amount", "prior_year_payments": "authority date_paid amount"},
    "health_insurance": {None: "provider monthly_premium start_month end_month months annual_total"},
    "retirement": {"contributions": "account_type institution amount date tax_year"},
}


def valid_rows(key, data):
    for group, fields in ROW_FIELDS[key].items():
        rows = data if group is None else data.get(group, [])
        if not isinstance(rows, list):
            return False
        for row in rows:
            if not isinstance(row, dict) or not all(field in row for field in fields.split()):
                return False
            for field in ("annual_total", "amount", "subtotal"):
                if field in row and type(row[field]) not in (float, int):
                    return False
    return True


def valid_output_hashes(directory, job):
    outputs = {}
    for key in JOBS[job][1]:
        filename = EXPECTED_SECTIONS[key]
        section = load_section(directory, filename)
        expected_type = list if key in {"personal_deductions", "health_insurance"} else dict
        notes = section.get("_cpa_items", [])
        if (not isinstance(section.get(key), expected_type)
                or not valid_rows(key, section[key])
                or not isinstance(notes, list)
                or not all(isinstance(note, str) for note in notes)
                or validate_currency_values(section[key])):
            raise ValueError(f"Invalid section output: {filename}")
        outputs[filename] = digest(directory / filename)
    return outputs


def reusable(sections, job, inputs):
    try:
        record = json.loads((sections / f".{job}.json").read_text(encoding="utf-8"))
        return record == {"inputs": inputs, "outputs": valid_output_hashes(sections, job)}
    except (OSError, ValueError):
        return False


def plan(writeup, year, sections, jobs, *, prepare):
    reused = []
    pending = {}
    for job in jobs:
        sources, inputs = job_inputs(writeup, year, job)
        if reusable(sections, job, inputs):
            reused.append(job)
            continue

        pending[job] = {}
        if prepare:
            attempt = Path(tempfile.mkdtemp(prefix=".package-", dir=sections))
            sources, inputs = job_inputs(writeup, year, job, attempt / "snapshot")
            (attempt / "inputs.json").write_text(
                json.dumps({"job": job, "inputs": inputs}), encoding="utf-8"
            )
            pending[job] = {
                "attempt": str(attempt),
                "intake": str(attempt / "snapshot" / "intake.md"),
                "sources": [str(path) for path in sources],
                "outputs": {
                    EXPECTED_SECTIONS[key]: str(attempt / EXPECTED_SECTIONS[key])
                    for key in JOBS[job][1]
                },
            }
    return {"reused": reused, "pending": pending}


def record_job(writeup, year, sections, attempt):
    attempt = attempt.resolve()
    if attempt.parent != sections or not attempt.name.startswith(".package-"):
        raise ValueError("Use an attempt directory returned by prepare")

    snapshot_path = attempt / "inputs.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    job = snapshot["job"]
    _, inputs = job_inputs(writeup, year, job)
    _, worker_inputs = job_inputs(attempt / "snapshot", year, job)
    if snapshot["inputs"] != inputs or worker_inputs != inputs:
        raise ValueError(f"{job}: source inputs changed during generation")

    outputs = valid_output_hashes(attempt, job)
    record_path = attempt / "record.json"
    record_path.write_text(json.dumps({"inputs": inputs, "outputs": outputs}), encoding="utf-8")
    for filename in outputs:
        (attempt / filename).replace(sections / filename)
    record_path.replace(sections / f".{job}.json")
    shutil.rmtree(attempt / "snapshot")
    snapshot_path.unlink()
    attempt.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--writeup-dir", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("prepare").add_argument("--job", choices=JOBS)
    commands.add_parser("record").add_argument("attempt", type=Path)
    commands.add_parser("verify")
    args = parser.parse_args()

    writeup = args.writeup_dir.resolve()
    sections = writeup / "output" / "sections"
    try:
        if args.action == "record":
            record_job(writeup, args.year, sections, args.attempt)
        else:
            prepare = args.action == "prepare"
            if prepare:
                sections.mkdir(parents=True, exist_ok=True)
            jobs = (args.job,) if prepare and args.job else JOBS
            result = plan(writeup, args.year, sections, jobs, prepare=prepare)
            print(json.dumps(result, indent=2))
            if not prepare and result["pending"]:
                return 1
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
