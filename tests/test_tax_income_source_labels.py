import json

from test_tax_scripts import full_data, validate


def test_validate_accepts_same_source_label_in_both_income_sections(tmp_path, full_data):
    income = full_data["income"]
    income["interest"][0]["source"] = income["by_source"][0]["source"]
    json_path = tmp_path / "tax.json"
    json_path.write_text(json.dumps(full_data), encoding="utf-8")

    proc = validate(tmp_path, json_path.name)

    assert proc.returncode == 0, proc.stdout
