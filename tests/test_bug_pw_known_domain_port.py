import json

import pytest

from conftest import PW_SCRIPTS


@pytest.mark.parametrize("prefix", ["https://", "HTTPS://", "//", None], ids=["https", "uppercase", "relative", "stored-json"])
@pytest.mark.parametrize(("rule", "expected"), [
    ("example.test", "business"),
    ("admin.example.test:8443", "business"),
    ("admin.example.test:9443", None),
])
def test_known_domain_matches_subdomain_with_explicit_port(tmp_path, run, prefix, rule, expected):
    intake = tmp_path / "intake.md"
    intake.write_text(
        "## Vault Categories\n"
        "<!-- STATUS: complete -->\n"
        "| Key | Display Name | Description |\n"
        "|---|---|---|\n"
        "| business | Business | Work accounts |\n"
        "\n"
        "## Identity\n"
        "<!-- STATUS: complete -->\n"
        f"- **Business Domains**: {rule}\n",
        encoding="utf-8",
    )
    parsed = tmp_path / "parsed_entries.json"
    result = tmp_path / "rules_result.json"

    if prefix is None:
        parsed.write_text(json.dumps({
            "stats": {},
            "entries": [{
                "_parsed_domain": "admin.example.test:8443",
                "original_row": {"Title": "Portal", "Username": "local-user"},
            }],
        }), encoding="utf-8")
    else:
        source = tmp_path / "source-files"
        source.mkdir()
        (source / "example.csv").write_text(
            f"Title,Url,Username\nPortal,{prefix}admin.example.test:8443/path,local-user\n",
            encoding="utf-8",
        )
        parse = run(PW_SCRIPTS / "parse_csv.py", "--source-dir", source, "--output", parsed)
        assert parse.returncode == 0, parse.stderr
    apply = run(
        PW_SCRIPTS / "apply_rules.py", "--entries", parsed, "--intake", intake, "--output", result,
    )
    assert apply.returncode == 0, apply.stderr

    entry, = json.loads(result.read_text(encoding="utf-8"))["entries"]
    assert entry["vault"] == expected
    if expected:
        assert entry["method"] == "rule:domain-match"
    if prefix is None:
        assert entry["_parsed_domain"] == "admin.example.test:8443"
