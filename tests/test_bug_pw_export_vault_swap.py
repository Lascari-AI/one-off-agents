import json

from conftest import PW_SCRIPTS


def test_validate_rejects_stale_export_after_vault_swap(tmp_path, run):
    reviewed = tmp_path / "reviewed.json"
    data = {
        "stats": {"headers": ["Title"]},
        "entries": [
            {"vault": "business", "original_row": {"Title": "Billing Portal"}},
            {"vault": "clients", "original_row": {"Title": "Design Portal"}},
        ],
    }
    args = ("--reviewed", reviewed, "--output-dir", tmp_path / "output")
    reviewed.write_text(json.dumps(data), encoding="utf-8")

    built = run(PW_SCRIPTS / "build_export_csvs.py", *args)
    assert built.returncode == 0, built.stderr
    validator = PW_SCRIPTS / "validate_export.py"
    fresh = run(validator, *args)
    assert json.loads(fresh.stdout)["status"] == "pass"

    data["entries"][0]["vault"] = "clients"
    data["entries"][1]["vault"] = "business"
    reviewed.write_text(json.dumps(data), encoding="utf-8")

    stale = run(validator, *args)
    assert json.loads(stale.stdout)["status"] == "fail"
    assert stale.returncode == 1
