"""SM-s1-1: the bold intake format documented in intake.md must parse.

password-organizer/.claude/commands/pw-organize/intake.md tells the agent to
save identity lines as `- **Personal Emails**: ...`. parse_intake must read
emails and domains from that exact format.
"""

from conftest import load_apply_rules

INTAKE = """# Intake

## Identity
<!-- STATUS: complete -->
- **Name**: Pat Example
- **Personal Emails**: me@gmail.com
- **Business Emails**: pat@acme.com
- **Business Name**: Acme
- **Business Domains**: acme.com

## Past Clients
<!-- STATUS: complete -->
- **Has Client Accounts**: Yes
- **Client Names**: Globex
- **Client Domains**: globex.com
- **Client Emails**: pat@globex.com

## Vault Categories
<!-- STATUS: complete -->
| Key | Display Name | Description |
| --- | --- | --- |
| personal | Personal | Personal accounts |
| business | Business | Business tools |
| clients | Clients | Past client accounts |
| unknown | Unknown | Manual sorting |
"""


def test_bold_documented_intake_format_yields_email_and_domain_maps(tmp_path):
    intake = tmp_path / "intake.md"
    intake.write_text(INTAKE)

    data = load_apply_rules().parse_intake(intake)

    assert data["email_to_vault"] == {
        "me@gmail.com": "personal",
        "pat@acme.com": "business",
        "pat@globex.com": "clients",
    }
    assert data["domain_to_vault"] == {"acme.com": "business", "globex.com": "clients"}
    assert data["personal_emails"] == ["me@gmail.com"]
    assert data["business_emails"] == ["pat@acme.com"]
    assert data["business_domains"] == ["acme.com"]
    assert data["client_emails"] == ["pat@globex.com"]
    assert data["client_domains"] == ["globex.com"]
