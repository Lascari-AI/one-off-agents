"""Characterization tests for the pw-organize scripts.

They pin what init_session.py, parse_csv.py, apply_rules.py,
build_export_csvs.py and validate_export.py do today, at their
command-line boundary.

The intake fixture uses the plain `- Personal Emails: ...` lines and a
Vault Categories separator row with spaces, and no entry has an email
match and a domain match that disagree. Those are the formats the base
regexes parse, so a fix for the bold format, the tight separator row or
the email/domain conflict does not change these pins.
"""

import csv
import json
import re
import shutil

import pytest

from conftest import (FIXTURES, PW_ROOT, PW_SCRIPTS, assert_snapshot,
                      copy_script_tree, run_script, tree)

PW_FIX = FIXTURES / "pw"
INIT = PW_SCRIPTS / "init_session.py"
PARSE = PW_SCRIPTS / "parse_csv.py"
APPLY = PW_SCRIPTS / "apply_rules.py"
BUILD = PW_SCRIPTS / "build_export_csvs.py"
VALIDATE = PW_SCRIPTS / "validate_export.py"

# What the review step decides for the entries that no rule matched.
REVIEW = {
    "Wifi Note": ("personal", "review:manual"),
    "Random Shop": ("_excluded", "review:excluded"),
    "Bank": ("personal", "review:manual"),
}


def proc_dict(proc):
    return {"returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


@pytest.fixture
def session(tmp_path):
    s = tmp_path / "s"
    (s / "source-files").mkdir(parents=True)
    (s / "working").mkdir()
    for f in ("1password-personal.csv", "1password-work.csv"):
        shutil.copy(PW_FIX / f, s / "source-files" / f)
    shutil.copy(PW_FIX / "intake.md", s / "working" / "intake.md")

    steps = {}
    steps["parse"] = run_script(PARSE, "--source-dir", "s/source-files",
                                "--output", "s/working/parsed_entries.json", cwd=tmp_path)
    steps["dir"] = s
    steps["tmp"] = tmp_path
    return steps


@pytest.fixture
def ruled_session(session):
    tmp_path = session["tmp"]
    session["apply"] = run_script(APPLY, "--entries", "s/working/parsed_entries.json",
                                "--intake", "s/working/intake.md",
                                "--output", "s/working/rules_result.json", cwd=tmp_path)

    return session


@pytest.fixture
def export_session(ruled_session):
    s = ruled_session["dir"]
    tmp_path = ruled_session["tmp"]
    reviewed = json.loads((s / "working" / "rules_result.json").read_text(encoding="utf-8"))
    for entry in reviewed["entries"]:
        title = entry["original_row"]["Title"]
        if entry["vault"] is None:
            entry["vault"], entry["method"] = REVIEW[title]
    (s / "working" / "reviewed.json").write_text(
        json.dumps(reviewed, indent=2, ensure_ascii=False), encoding="utf-8")

    ruled_session["build"] = run_script(BUILD, "--reviewed", "s/working/reviewed.json",
                                "--output-dir", "s/output", cwd=tmp_path)
    return ruled_session


def test_init_session(tmp_path):
    # The script finds its project root from its own location, so run a copy.
    proj = copy_script_tree(PW_ROOT, [
        ".claude/skills/pw-organize/scripts/init_session.py",
        ".claude/skills/pw-organize/references/intake-template.md",
    ], tmp_path / "proj")
    script = proj / ".claude/skills/pw-organize/scripts/init_session.py"
    before = set(tree(proj))

    first = run_script(script, "--session", "my-passwords", cwd=tmp_path)
    made = [p for p in tree(proj) if p not in before]
    intake = proj / "my-passwords" / "working" / "intake.md"
    intake_text = intake.read_bytes().decode("utf-8")

    intake.write_text(intake_text.replace("<!-- STATUS: pending -->",
                                          "<!-- STATUS: complete -->", 2))
    second = run_script(script, "--session", "my-passwords", cwd=tmp_path)

    root = str(proj)
    mask = lambda p: {**proc_dict(p), "stdout": p.stdout.replace(root, "<ROOT>")}
    assert_snapshot("pw_init_session", {
        "first": mask(first),
        "created": made,
        "intake_md": re.sub(r"\d{4}-\d{2}-\d{2}", "<DATE>", intake_text),
        "second": mask(second),
    })


def test_parse_csv(session):
    parsed = json.loads((session["dir"] / "working" / "parsed_entries.json").read_text())
    assert_snapshot("pw_parse", {"proc": proc_dict(session["parse"]), "parsed": parsed})


def test_apply_rules(ruled_session):
    result = json.loads((ruled_session["dir"] / "working" / "rules_result.json").read_text())
    assert_snapshot("pw_apply", {"proc": proc_dict(ruled_session["apply"]), "rules_result": result})


def test_build_export_csvs(export_session):
    out = export_session["dir"] / "output"
    files = {p.name: p.read_bytes().decode("utf-8") for p in sorted(out.iterdir())}
    gen = re.compile(r"^> \*\*Generated\*\*: \d{4}-\d{2}-\d{2} \d{2}:\d{2}$", re.M)
    assert len(gen.findall(files["summary.md"])) == 1
    files["summary.md"] = gen.sub("> **Generated**: <DATE>", files["summary.md"])
    assert_snapshot("pw_build", {"proc": proc_dict(export_session["build"]), "files": files})


@pytest.mark.parametrize("business_label", ["Business Emails", "**Business Emails**"],
                         ids=["plain", "bold"])
@pytest.mark.parametrize("reuse_parsed", [False, True], ids=["fresh", "saved"])
def test_blank_business_emails_keep_personal_rows_out_of_business_export(
    tmp_path, run, business_label, reuse_parsed,
):
    (tmp_path / "source.csv").write_text(
        "Title,Url,Username,Password\n"
        "Primary,https://mail.example,primary@home.example,synthetic-primary\n"
        "Family,https://shop.example,family@home.example,synthetic-family\n"
        "Work,https://wiki.work.example,work-user,synthetic-work\n"
    )
    (tmp_path / "intake.md").write_text(f"""\
## Identity
<!-- STATUS: complete -->
- {business_label}:
- Personal Emails: primary@home.example, family@home.example
- Business Domains: work.example

## Vault Categories
<!-- STATUS: complete -->
| Key | Display Name | Description |
| --- | --- | --- |
| personal | Personal | Personal accounts |
| business | Business | Work accounts |
""")

    parsed = run(PARSE, "--source-dir", ".", "--output", "parsed.json")
    assert parsed.returncode == 0, parsed.stderr
    apply_args = ("--entries", "parsed.json", "--intake", "intake.md")
    if reuse_parsed:
        first = run(APPLY, *apply_args, "--output", "previous-rules.json")
        assert first.returncode == 0, first.stderr

    applied = run(APPLY, *apply_args, "--output", "reviewed.json")
    assert applied.returncode == 0, applied.stderr
    exported = run(BUILD, "--reviewed", "reviewed.json", "--output-dir", "output")
    assert exported.returncode == 0, exported.stderr

    with (tmp_path / "output" / "business.csv").open(newline="") as business:
        assert [(row["Username"], row["Password"]) for row in csv.DictReader(business)] == [
            ("work-user", "synthetic-work"),
        ]
    with (tmp_path / "output" / "personal.csv").open(newline="") as personal:
        assert [(row["Username"], row["Password"]) for row in csv.DictReader(personal)] == [
            ("primary@home.example", "synthetic-primary"),
            ("family@home.example", "synthetic-family"),
        ]


def test_validate_export_pass(export_session):
    proc = run_script(VALIDATE, "--reviewed", "s/working/reviewed.json",
                      "--output-dir", "s/output", cwd=export_session["tmp"])
    assert_snapshot("pw_validate_pass", proc_dict(proc))


def test_validate_export_missing_csv(export_session):
    (export_session["dir"] / "output" / "clients.csv").unlink()
    proc = run_script(VALIDATE, "--reviewed", "s/working/reviewed.json",
                      "--output-dir", "s/output", cwd=export_session["tmp"])
    assert_snapshot("pw_validate_missing", proc_dict(proc))
