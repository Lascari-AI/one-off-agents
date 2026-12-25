"""Shared helpers for the characterization tests.

Every script runs as a subprocess with the same Python that runs pytest,
with cwd and HOME inside a temp folder, so no test touches real user data.
"""

import difflib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
SNAPSHOTS = TESTS / "snapshots"
FIXTURES = TESTS / "fixtures"

TAX_ROOT = REPO / "tax-prep"
TAX_SCRIPTS = TAX_ROOT / ".claude" / "skills" / "cpa-tax-prep" / "scripts"
PW_ROOT = REPO / "password-organizer"
PW_SCRIPTS = PW_ROOT / ".claude" / "skills" / "pw-organize" / "scripts"

UPDATE = os.environ.get("UPDATE_SNAPSHOTS") == "1"


def run_script(path, *args, cwd, extra_path=None):
    """Run one script with sys.executable. Return the CompletedProcess."""
    cwd = Path(cwd)
    home = cwd / "home"
    home.mkdir(parents=True, exist_ok=True)
    env = {
        "HOME": str(home),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }
    if "TMPDIR" in os.environ:
        env["TMPDIR"] = os.environ["TMPDIR"]
    if extra_path:
        env["PATH"] = f"{extra_path}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [sys.executable, str(path), *[str(a) for a in args]],
        cwd=str(cwd), env=env, capture_output=True, text=True, timeout=120,
    )


@pytest.fixture
def run(tmp_path):
    """run(path, *args) with cwd=tmp_path and HOME=tmp_path/home."""
    def _run(path, *args, **kw):
        return run_script(path, *args, cwd=tmp_path, **kw)
    return _run


def load_apply_rules():
    """Import apply_rules.py by path, because its folder is not a package."""
    spec = importlib.util.spec_from_file_location("apply_rules", PW_SCRIPTS / "apply_rules.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def minimal_tax_data(*, states, payments=(), personal_deductions=()):
    """Smallest tax data that build_xlsx.py accepts, with one month of income."""
    return {
        "meta": {"year": 2025, "generated_at": "2026-02-25T14:30:00", "source_files": []},
        "summary": {
            "filer": {
                "name": "Test Filer",
                "business": "Test LLC",
                "entity": "Single-member LLC",
                "states": states,
                "address": "1 Test St",
            },
            "cpa_questions": [],
            "cpa_notes": [],
        },
        "income": {
            "monthly": [{"month": "January", "amount": 1000.0, "sources": "Test"}],
            "by_source": [],
            "interest": [],
        },
        "business_expenses": {"recurring": [], "one_time": [], "excluded": []},
        "personal_deductions": list(personal_deductions),
        "home_office": {"locations": [], "notes": []},
        "estimated_taxes": {"payments": list(payments), "prior_year_payments": [], "notes": []},
        "health_insurance": [],
        "retirement": {"contributions": [], "notes": []},
    }


def copy_script_tree(src_root, rel_files, dest_root):
    """Copy files (paths relative to src_root) into dest_root, same layout."""
    for rel in rel_files:
        dst = Path(dest_root) / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(src_root) / rel, dst)
    return Path(dest_root)


def tree(root):
    """Sorted list of 'path/' for folders and 'path' for files under root."""
    root = Path(root)
    out = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        out.append(rel + "/" if p.is_dir() else rel)
    return out


def assert_snapshot(name, data):
    """Compare data (JSON-able) with tests/snapshots/<name>.json.

    Set UPDATE_SNAPSHOTS=1 to write the snapshot instead.
    """
    path = SNAPSHOTS / f"{name}.json"
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if UPDATE:
        SNAPSHOTS.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return
    assert path.exists(), f"missing snapshot {path}. Run with UPDATE_SNAPSHOTS=1"
    want = path.read_text(encoding="utf-8")
    if want != text:
        diff = "".join(difflib.unified_diff(
            want.splitlines(True), text.splitlines(True),
            fromfile=f"snapshots/{name}.json", tofile="actual", n=2))
        pytest.fail(f"snapshot {name} differs:\n{diff}", pytrace=False)
