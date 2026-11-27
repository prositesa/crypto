# FROZEN: invariant
"""No e-mail template carries a field of the pairing or approval tables (task SI7, frozen).

Owner document: .cache/si-design/PLAN.md task SI7 ("a frozen test: no e-mail template contains a
field from the pairing or approval tables"; "Must NOT: put a secret or a code in any mail; send to
anyone but the address in mail_identity"), 4.8 ("Approvals carry no code by e-mail": the mail
shows only the non-secret 8-hex fingerprint) and 4.17 (closed templates; mail.send fields never
carry an address).

What is pinned here holds for every later release (new test functions may be added):
* no template field is named after a column of the approval table or of the pairing tables, nor
  after a code, a cookie, the phrase, a password, a secret, a token or a key;
* no template field would carry an address or a host;
* an approval mail carries the fingerprint as the 8-hex FPR8 kind only, never the full content
  hash, the approval id or the content.
"""

import tomllib
from pathlib import Path

from trader_safebox.approve.fingerprints import APPROVAL_COLUMNS, PAIRING_COLUMNS
from trader_safebox.mail.templates import ADDRESS_NAMES, TEMPLATES_PATH

FORBIDDEN_WORDS = ("code", "cookie", "phrase", "password", "secret", "token", "pair", "content")


def _fields() -> dict[str, dict[str, str]]:
    document = tomllib.loads(Path(TEMPLATES_PATH).read_bytes().decode("utf-8"))
    return {name: dict(row["fields"]) for name, row in document["template"].items()}


def test_no_template_field_comes_from_the_pairing_or_approval_tables() -> None:
    columns = set(APPROVAL_COLUMNS) | set(PAIRING_COLUMNS)
    assert {"approval_id", "content_sha256", "pair_code", "device_cookie_sha256"} <= columns
    for template_id, fields in _fields().items():
        assert columns.isdisjoint(fields), template_id
        for name in fields:
            assert not any(word in name for word in FORBIDDEN_WORDS), (template_id, name)


def test_no_template_field_carries_an_address_or_a_host() -> None:
    assert {"to", "recipient", "host", "smtp_host", "email"} <= ADDRESS_NAMES
    for template_id, fields in _fields().items():
        assert ADDRESS_NAMES.isdisjoint(fields), template_id


def test_an_approval_mail_carries_only_the_8_hex_fingerprint() -> None:
    for template_id in ("APPROVAL_NEEDED", "RECEIPT_APPROVAL"):
        fields = _fields()[template_id]
        assert fields["fingerprint"] == "FPR8"
        assert "SHA256" not in fields.values(), template_id
