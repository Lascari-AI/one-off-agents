"""Characterization tests for the cpa-tax-prep scripts.

They pin what merge_sections.py, build_xlsx.py, validate_xlsx.py and
init-session.py do today, at their command-line boundary.

LibreOffice: build_xlsx.py calls recalc.py, which runs `soffice`. A real
LibreOffice would rewrite the workbook. The tests put a failing `soffice`
and a Linux `timeout` stub first on PATH.
test_recalc_without_libreoffice pins what happens with no soffice at all.
"""

import json
import re
from pathlib import Path

import openpyxl
import pytest

from conftest import (FIXTURES, TAX_ROOT, TAX_SCRIPTS, assert_snapshot,
                      copy_script_tree, run_script, tree)

MERGE = TAX_SCRIPTS / "merge_sections.py"
BUILD = TAX_SCRIPTS / "build_xlsx.py"
VALIDATE = TAX_SCRIPTS / "validate_xlsx.py"
INIT = TAX_SCRIPTS / "init-session.py"


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def stub_soffice(tmp_path):
    """Stub soffice and the Linux wrapper that invokes it."""
    bindir = tmp_path / "stub-bin"
    bindir.mkdir(exist_ok=True)
    stub = bindir / "soffice"
    stub.write_text("#!/bin/sh\nexit 1\n")
    stub.chmod(0o755)
    timeout_stub = bindir / "timeout"
    timeout_stub.write_text('#!/bin/sh\nshift\nexec "$@"\n')
    timeout_stub.chmod(0o755)
    return bindir


def workbook_snapshot(path):
    """Sheet order, then one line per non-empty cell:
    `Sheet!A1 = <value as JSON> [number_format]`. The JSON value keeps the
    type, so 3350 and "3350" differ, and formula text is kept as a string."""
    wb = openpyxl.load_workbook(path)
    out = {"sheets": wb.sheetnames, "cells": []}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    out["cells"].append(
                        f"{ws.title}!{c.coordinate} = "
                        f"{json.dumps(c.value, ensure_ascii=False)} [{c.number_format}]")
    wb.close()
    return out


def write_sections(tmp_path, fixture):
    sections = tmp_path / "sections"
    sections.mkdir()
    for filename, body in fixture["sections"].items():
        (sections / filename).write_text(json.dumps(body, indent=2), encoding="utf-8")
    return sections


def run_merge(tmp_path, fixture):
    write_sections(tmp_path, fixture)
    return run_script(
        MERGE, "--sections-dir", "sections",
        "--filer-json", json.dumps(fixture["filer"]),
        "--year", str(fixture["year"]),
        "--source-files", fixture["source_files"],
        "--output", "out/2025_tax_data.json",
        cwd=tmp_path)


def run_build(tmp_path, json_rel, xlsx_rel):
    return run_script(BUILD, json_rel, xlsx_rel, cwd=tmp_path,
                      extra_path=stub_soffice(tmp_path))


def single_case(tmp_path):
    """One location, IRS-only payments, no retirement contributions."""
    data = load_fixture("tax_single.json")
    (tmp_path / "single.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def full_data(tmp_path):
    proc = run_merge(tmp_path, load_fixture("tax_full_sections.json"))
    assert proc.returncode == 0, proc.stderr
    return json.loads((tmp_path / "out" / "2025_tax_data.json").read_text())


# ── merge_sections.py ───────────────────────────────────────────────────────

def test_merge_sections_output(tmp_path):
    proc = run_merge(tmp_path, load_fixture("tax_full_sections.json"))
    merged = json.loads((tmp_path / "out" / "2025_tax_data.json").read_text())
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", merged["meta"]["generated_at"])
    merged["meta"]["generated_at"] = "<MASKED>"
    assert_snapshot("tax_merge", {
        "returncode": proc.returncode,
        "stdout": json.loads(proc.stdout),
        "stderr": proc.stderr,
        "merged": merged,
    })


def test_merge_sections_missing_file(tmp_path):
    fixture = load_fixture("tax_full_sections.json")
    del fixture["sections"]["retirement.json"]
    proc = run_merge(tmp_path, fixture)
    assert (proc.returncode, proc.stdout, proc.stderr) == (
        1, "", "ERROR: Missing section files: retirement.json\n")
    assert not (tmp_path / "out").exists()


# ── build_xlsx.py ───────────────────────────────────────────────────────────

def build_and_snapshot(tmp_path, json_rel, name):
    proc = run_build(tmp_path, json_rel, "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr
    assert_snapshot(f"{name}_build", {
        "returncode": proc.returncode,
        "stdout": json.loads(proc.stdout),
        "stderr": proc.stderr,
    })
    assert_snapshot(f"{name}_workbook", workbook_snapshot(tmp_path / "pkg.xlsx"))


def test_build_full_workbook(tmp_path, full_data):
    build_and_snapshot(tmp_path, "out/2025_tax_data.json", "tax_full")


def test_build_single_location_no_retirement(tmp_path):
    single_case(tmp_path)
    build_and_snapshot(tmp_path, "single.json", "tax_single")


def test_recalc_without_libreoffice(tmp_path, monkeypatch):
    """With no soffice on PATH, recalc.py crashes and the build still succeeds."""
    empty_path = tmp_path / "empty-bin"
    empty_path.mkdir()
    monkeypatch.setenv("PATH", str(empty_path))
    single_case(tmp_path)
    proc = run_script(BUILD, "single.json", "pkg.xlsx", cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["status"] == "success"
    assert list(out["recalc"]) == ["error"]
    assert "FileNotFoundError" in out["recalc"]["error"]
    assert "'soffice'" in out["recalc"]["error"]
    # The workbook is the same as with the stub: nothing recalculated it.
    assert workbook_snapshot(tmp_path / "pkg.xlsx") == json.loads(
        (Path(__file__).parent / "snapshots" / "tax_single_workbook.json").read_text())


# ── validate_xlsx.py ────────────────────────────────────────────────────────

def validate(tmp_path, json_rel):
    proc = run_build(tmp_path, json_rel, "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr
    return run_script(VALIDATE, json_rel, "pkg.xlsx", cwd=tmp_path)


def test_validate_full(tmp_path, full_data):
    proc = validate(tmp_path, "out/2025_tax_data.json")
    assert_snapshot("tax_full_validate", {
        "returncode": proc.returncode, "stdout": json.loads(proc.stdout), "stderr": proc.stderr})


def test_validate_single(tmp_path):
    single_case(tmp_path)
    proc = validate(tmp_path, "single.json")
    assert_snapshot("tax_single_validate", {
        "returncode": proc.returncode, "stdout": json.loads(proc.stdout), "stderr": proc.stderr})


def test_validate_reports_changed_income_amount(tmp_path):
    single_case(tmp_path)
    proc = run_build(tmp_path, "single.json", "pkg.xlsx")
    assert proc.returncode == 0, proc.stderr

    path = tmp_path / "pkg.xlsx"
    wb = openpyxl.load_workbook(path)
    wb["Income"]["B4"] = 999
    wb.save(path)
    wb.close()

    proc = run_script(VALIDATE, "single.json", "pkg.xlsx", cwd=tmp_path)
    assert proc.returncode == 1, proc.stdout
    assert json.loads(proc.stdout) == {
        "status": "fail",
        "checks": 30,
        "errors": [{"tab": "Income", "cell": "B4", "field": "monthly[0].amount",
                    "expected": 1000, "actual": 999}],
    }


# ── init-session.py ─────────────────────────────────────────────────────────

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def test_init_session(tmp_path):
    # The script finds its project root from its own location, so run a copy.
    proj = copy_script_tree(TAX_ROOT, [
        ".claude/skills/cpa-tax-prep/scripts/init-session.py",
        ".claude/skills/cpa-tax-prep/references/intake-template.md",
    ], tmp_path / "proj")
    script = proj / ".claude/skills/cpa-tax-prep/scripts/init-session.py"
    before = set(tree(proj))

    first = run_script(script, "--year", "2025", "--name", "Example Tax Filer", cwd=tmp_path)
    made = [p for p in tree(proj) if p not in before]
    intake = proj / "2025 Taxes" / "2025 taxes write up" / "intake.md"
    intake_text = intake.read_bytes().decode("utf-8")

    # Mark one section complete, then run again to pin the resume report.
    intake.write_text(intake_text.replace("<!-- STATUS: pending -->",
                                          "<!-- STATUS: complete -->", 1))
    second = run_script(script, "--year", "2025", "--name", "Example Tax Filer", cwd=tmp_path)

    root = str(proj)
    assert_snapshot("tax_init_session", {
        "first": {"returncode": first.returncode,
                  "stdout": first.stdout.replace(root, "<ROOT>"), "stderr": first.stderr},
        "created": made,
        "intake_md": DATE_RE.sub("<DATE>", intake_text),
        "second": {"returncode": second.returncode,
                   "stdout": second.stdout.replace(root, "<ROOT>"), "stderr": second.stderr},
    })
