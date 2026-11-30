"""Exercise the package workflow with synthetic section workers."""

import json
from pathlib import Path

import openpyxl

from conftest import FIXTURES, TAX_SCRIPTS
from test_tax_scripts import stub_soffice

CACHE = TAX_SCRIPTS / "package_sections.py"
MERGE = TAX_SCRIPTS / "merge_sections.py"


def test_package_resume_updates_changed_sources_and_reuses_completed_jobs(run, tmp_path):
    fixture = json.loads((FIXTURES / "tax_full_sections.json").read_text())
    health = fixture["sections"]["health_insurance.json"]
    health["health_insurance"] = health.pop("health_insurance_items")
    final = tmp_path / "final"
    final.mkdir()
    income = final / "Income 2025.md"
    income.write_text("1200\n")
    (final / "Personal Deductions 2025.md").write_text("18000\n")
    (final / "Estimated Taxes 2025.md").write_text("900\n")
    (final / "Expenses Studio 2025.md").write_text("30\n")
    (tmp_path / "intake.md").write_text("Example Filer\n")

    sections = tmp_path / "output" / "sections"

    def cache(action, *args, success=True):
        proc = run(CACHE, "--writeup-dir", tmp_path, "--year", "2025", action, *args)
        assert (proc.returncode == 0) == success, proc.stdout + proc.stderr
        return json.loads(proc.stdout) if proc.stdout else None

    def generate(job, *, omit=None):
        for filename, path in job["outputs"].items():
            if filename == omit:
                continue
            data = fixture["sections"][filename]
            if filename == "income.json":
                source, = job["sources"]
                data["income"]["monthly"][0]["amount"] = int(Path(source).read_text())
            Path(path).write_text(json.dumps(data))

    def complete(job):
        generate(job)
        cache("record", job["attempt"])

    def merge_income(expected):
        cache("verify")
        proc = run(
            MERGE, "--sections-dir", sections, "--filer-json", json.dumps(fixture["filer"]),
            "--year", "2025", "--source-files", "final/Income 2025.md",
            "--output", "output/2025_tax_data.json",
        )
        assert proc.returncode == 0, proc.stderr
        data = json.loads((tmp_path / "output" / "2025_tax_data.json").read_text())
        assert data["income"]["monthly"][0]["amount"] == expected

    # A well-formed old output has no source provenance.
    sections.mkdir(parents=True)
    (sections / "income.json").write_text(json.dumps(fixture["sections"]["income.json"]))
    jobs = cache("prepare")["pending"]
    assert "income" in jobs
    for name, job in jobs.items():
        if name != "estimated_taxes_and_retirement":
            complete(job)
    tax_job = jobs["estimated_taxes_and_retirement"]
    generate(tax_job, omit="retirement.json")
    cache("record", tax_job["attempt"], success=False)
    cache("verify", success=False)

    # Resume after a partial run. Only the unfinished job needs to run.
    jobs = cache("prepare")["pending"]
    assert list(jobs) == ["estimated_taxes_and_retirement"]
    complete(jobs["estimated_taxes_and_retirement"])
    merge_income(1200)
    assert cache("prepare")["pending"] == {}

    # A same-length review correction must reach the merged package.
    income.write_text("1500\n")
    jobs = cache("prepare")["pending"]
    for job in jobs.values():
        complete(job)
    merge_income(1500)
    assert list(jobs) == ["income"]
    assert cache("prepare")["pending"] == {}

    (final / "Personal Deductions 2025.md").write_text("19000\n")
    (final / "Expenses Other 2025.md").write_text("40\n")
    (sections / "retirement.json").write_text('{"retirement": null}')
    jobs = cache("prepare")["pending"]
    assert set(jobs) == {
        "business_expenses", "personal_deductions", "home_office",
        "estimated_taxes_and_retirement",
    }
    for job in jobs.values():
        complete(job)

    # A correction during generation makes that attempt unsafe to publish.
    income.write_text("1600\n")
    job = cache("prepare")["pending"]["income"]
    income.write_text("1650\n")
    generate(job)
    income.write_text("1600\n")
    cache("record", job["attempt"])
    merge_income(1600)

    income.write_text("1650\n")
    job = cache("prepare")["pending"]["income"]
    invalid = Path(job["outputs"]["income.json"])
    invalid.write_text('{"income": {"monthly": "not a row list"}}')
    cache("record", job["attempt"], success=False)
    cache("verify", success=False)
    generate(job)
    income.write_text("1700\n")
    cache("record", job["attempt"], success=False)
    cache("verify", success=False)
    complete(cache("prepare")["pending"]["income"])
    merge_income(1700)

    workbook_path = tmp_path / "output" / "2025 CPA Tax Package.xlsx"
    proc = run(TAX_SCRIPTS / "build_xlsx.py", "output/2025_tax_data.json", workbook_path,
               extra_path=stub_soffice(tmp_path))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    workbook = openpyxl.load_workbook(workbook_path, read_only=True)
    try:
        assert workbook["Income"]["B4"].value == 1700
    finally:
        workbook.close()
