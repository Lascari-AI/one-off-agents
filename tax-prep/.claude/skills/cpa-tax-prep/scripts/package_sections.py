#!/usr/bin/env python3
"""Prepare, record, and verify independently resumable tax package jobs."""

import argparse
import hashlib
import json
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


def job_inputs(writeup, year, job):
    pattern, _ = JOBS[job]
    intake = writeup / "intake.md"
    sources = sorted(path for path in (writeup / "final").glob(pattern.format(year=year)) if path.is_file())
    if job == "home_office":
        sources.append(intake)

    # Every worker sees intake context, even if only home_office reads the file.
    inputs = {str(path.relative_to(writeup)): digest(path) for path in set(sources) | {intake}}
    return sources, {"year": year, "files": inputs}


def valid_output_hashes(directory, job):
    outputs = {}
    for key in JOBS[job][1]:
        filename = EXPECTED_SECTIONS[key]
        section = load_section(directory, filename)
        expected_type = list if key in {"personal_deductions", "health_insurance"} else dict
        notes = section.get("_cpa_items", [])
        if (not isinstance(section.get(key), expected_type)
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
            (attempt / "inputs.json").write_text(
                json.dumps({"job": job, "inputs": inputs}), encoding="utf-8"
            )
            pending[job] = {
                "attempt": str(attempt),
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
    if snapshot["inputs"] != inputs:
        raise ValueError(f"{job}: source inputs changed during generation")

    outputs = valid_output_hashes(attempt, job)
    record_path = attempt / "record.json"
    record_path.write_text(json.dumps({"inputs": inputs, "outputs": outputs}), encoding="utf-8")
    for filename in outputs:
        (attempt / filename).replace(sections / filename)
    record_path.replace(sections / f".{job}.json")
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
