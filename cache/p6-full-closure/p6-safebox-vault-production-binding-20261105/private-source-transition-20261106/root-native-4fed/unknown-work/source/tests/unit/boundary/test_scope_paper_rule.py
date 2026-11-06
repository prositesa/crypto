"""E15 exact keyless Paper declarations and expiry DATA cannot follow a copied home."""

import ast

import pytest

from tests.architecture.rules.scope import PHASE_5_GRANTS, apply_grants, scan_scope_law


def test_paper_has_exact_five_declarations_two_expiry_data_and_no_later_class() -> None:
    assert {(r.path, r.rule, r.detail) for r in PHASE_5_GRANTS if "/paper/" in r.path} == {
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines amend_order"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines cancel_order"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines set_leverage"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines set_margin_type"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-TRADE", "defines submit_order"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "identifier ListenKeyExpired"),
        ("src/trader/adapters/paper/venue.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    }
    # the 49 other Phase 5 rows, the two E11 engine rows (PR #52), the one E12 Guard row (PR #58),
    # the one E13 Recon row (PR #67), the two E17 rows (AdminApi, the ctl core client) and exactly
    # the seven Paper rows above (test_tripwires.py: 62)
    assert len(PHASE_5_GRANTS) == 49 + 2 + 1 + 1 + 2 + 7


@pytest.mark.parametrize(
    "snippet",
    [
        "def submit_order(): pass",
        "def cancel_order(): pass",
        "def amend_order(): pass",
        "def set_leverage(): pass",
        "def set_margin_type(): pass",
        'ListenKeyExpired(kind="listenKeyExpired", stamp=None)',
        "class PaperBroker: pass",
        'connect("wss://example.invalid/private")',
    ],
)
def test_paper_metadata_never_authorizes_a_copied_home_or_real_private_stream(snippet: str) -> None:
    findings = scan_scope_law(ast.parse(snippet), "src/trader/adapters/paper/foreign.py")
    assert findings
    assert apply_grants(findings, PHASE_5_GRANTS) == findings
