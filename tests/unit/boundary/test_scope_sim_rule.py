"""E10 exact grants never follow Sim names into another source home."""

import ast

import pytest

from tests.architecture.rules.scope import PHASE_5_GRANTS, apply_grants, scan_scope_law


@pytest.mark.parametrize(
    "snippet",
    [
        "class SimExchange: pass",
        "def submit_order(): pass",
        "def cancel_order(): pass",
        "def amend_order(): pass",
        "def set_leverage(): pass",
        "def set_margin_type(): pass",
        'ListenKeyExpired(kind="listenKeyExpired", stamp=None)',
        'LISTENKEY_EXPIRE = "LISTENKEY_EXPIRE"',
    ],
)
def test_exact_sim_grants_do_not_follow_copied_source(snippet: str) -> None:
    findings = scan_scope_law(ast.parse(snippet), "src/trader/adapters/sim/foreign.py")
    assert findings
    assert apply_grants(findings, PHASE_5_GRANTS) == findings


def test_sim_metadata_has_only_exact_literal_class_write_and_expiry_data_rows() -> None:
    rows = {(row.path, row.rule, row.detail) for row in PHASE_5_GRANTS if "/sim/" in row.path}
    exchange = "src/trader/adapters/sim/exchange.py"
    scripts = "src/trader/adapters/sim/scripts.py"
    assert rows == {
        (exchange, "SCOPE-LATER", "class SimExchange"),
        (exchange, "SCOPE-TRADE", "defines submit_order"),
        (exchange, "SCOPE-TRADE", "defines cancel_order"),
        (exchange, "SCOPE-TRADE", "defines amend_order"),
        (exchange, "SCOPE-TRADE", "defines set_leverage"),
        (exchange, "SCOPE-TRADE", "defines set_margin_type"),
        (exchange, "SCOPE-STREAM", "identifier ListenKeyExpired"),
        (exchange, "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
        (exchange, "SCOPE-STREAM", "literal 'listenKeyExpired'"),
        (scripts, "SCOPE-STREAM", "identifier LISTENKEY_EXPIRE"),
        (scripts, "SCOPE-STREAM", "literal 'LISTENKEY_EXPIRE'"),
    }
