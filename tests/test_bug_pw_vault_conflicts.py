import json

import pytest

from conftest import PW_SCRIPTS


INTAKE = """## Vault Categories
<!-- STATUS: complete -->
| Key | Display Name | Description |
|---|---|---|
| personal | Personal | Home accounts |
| business | Business | Work accounts |
| clients | Clients | Client accounts |

## Identity
<!-- STATUS: complete -->
- Personal Emails: personal@example.test, shared@example.test
- Business Emails: work@example.test
- Business Domains: example.test, same.example.test, duplicate.test

## Past Clients
<!-- STATUS: complete -->
- Client Emails: shared@example.test
- Client Domains: tenant.example.test, duplicate.test

## Categorization Rules
<!-- STATUS: complete -->
{rules}
"""


@pytest.mark.parametrize(
    "rules, email, domain, expected_vault, expected_method, expected_flag",
    [
        pytest.param(
            "- example.org → PERSONAL\n- operator → clients",
            "", "unlisted.test", "PERSONAL", "user-defined", "ambiguous",
            id="explicit-targets-disagree",
        ),
        pytest.param(
            "- Portal → business\n- example.org → business",
            "personal@example.test", "tenant.example.test",
            "business", "user-defined", None,
            id="agreeing-explicit-rules-suppress-lower-tiers",
        ),
        pytest.param(
            "", "", "admin.tenant.example.test:8443", "business", "domain-match", "ambiguous",
            id="overlapping-domains-in-stored-entry",
        ),
        pytest.param(
            "", "work@example.test", "tenant.example.test", "business", "email-match", "ambiguous",
            id="email-agrees-with-first-domain-only",
        ),
        pytest.param(
            "", "", "admin.same.example.test", "business", "domain-match", None,
            id="agreeing-domains",
        ),
        pytest.param(
            "", "", "duplicate.test", "clients", "domain-match", "ambiguous",
            id="identical-domain-keeps-last-assignment",
        ),
        pytest.param(
            "", "shared@example.test", "unlisted.test", "clients", "email-match", "ambiguous",
            id="identical-email-keeps-last-assignment",
        ),
        pytest.param(
            "", "", "unlisted.test", None, None, None,
            id="no-rules-match",
        ),
        pytest.param(
            "- Portal → missing",
            "personal@example.test", "tenant.example.test", "missing", "user-defined", None,
            id="explicit-target-is-used-as-written",
        ),
    ],
)
def test_vault_conflicts_preserve_selection(
    tmp_path, run, rules, email, domain, expected_vault, expected_method, expected_flag,
):
    intake = tmp_path / "intake.md"
    intake.write_text(INTAKE.format(rules=rules), encoding="utf-8")
    parsed = tmp_path / "parsed_entries.json"
    parsed.write_text(json.dumps({
        "stats": {},
        "entries": [{
            "_parsed_email": email,
            "_parsed_domain": domain,
            "original_row": {
                "Title": "Portal",
                "Url": "https://unlisted.test/path/example.org",
                "Username": email or "operator",
            },
        }],
    }), encoding="utf-8")
    output = tmp_path / "rules_result.json"

    result = run(
        PW_SCRIPTS / "apply_rules.py", "--entries", parsed, "--intake", intake, "--output", output,
    )
    assert result.returncode == 0, result.stderr

    entry, = json.loads(output.read_text(encoding="utf-8"))["entries"]
    assert entry["vault"] == expected_vault
    assert entry["method"] == (f"rule:{expected_method}" if expected_method else None)
    assert entry["confidence"] == ("high" if expected_vault else None)
    assert entry["flag"] == expected_flag
