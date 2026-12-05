"""E10 exact grants never follow Sim names into another source home."""

import ast
import pickle
import pickletools

import pytest

from tests.architecture.rules.scope import PHASE_5_GRANTS, apply_grants, scan_scope_law
from trader.adapters.base.transport import ratelimit as legacy_headers
from trader.adapters.binance import budget as legacy_budget
from trader_domain import rate_budget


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


def test_budget_legacy_aliases_and_ten_post_construction_module_identities() -> None:
    budget_names = (
        "Lane",
        "RefusalReason",
        "BudgetRefusal",
        "_RefundReceipt",
        "Ticket",
        "BudgetSnapshot",
    )
    header_names = ("RateLimitKind", "RateLimitReading", "RateLimitHeaders")
    for name in budget_names:
        native = getattr(rate_budget, name)
        assert native is getattr(legacy_budget, name)
        assert native.__module__ == "trader.adapters.binance.budget"
    for name in header_names:
        native = getattr(rate_budget, name)
        assert native is getattr(legacy_headers, name)
        assert native.__module__ == "trader.adapters.base.transport.ratelimit"
    # This private factory was never a facade export; preserve its actual link.
    assert rate_budget._RefundMark.__module__ == "trader.adapters.binance.budget"
    assert not hasattr(legacy_budget, "_RefundMark")
    assert (
        rate_budget._RefundReceipt.__dataclass_fields__["mark"].default_factory
        is rate_budget._RefundMark
    )
    ticket = rate_budget.Ticket(7, rate_budget.Lane.PROTECT, 1, 0)
    headers = rate_budget.RateLimitHeaders(readings=(), malformed=())
    for value, module, name in (
        (ticket, "trader.adapters.binance.budget", "Ticket"),
        (headers, "trader.adapters.base.transport.ratelimit", "RateLimitHeaders"),
    ):
        # Inspect self-produced wire metadata without executing a pickle payload.
        operations = list(pickletools.genops(pickle.dumps(value)))
        strings = [argument for _, argument, _ in operations if type(argument) is str]
        assert module in strings
        assert name in strings
        assert any(opcode.name in {"GLOBAL", "STACK_GLOBAL"} for opcode, _, _ in operations)
        assert "trader_domain.rate_budget" not in strings
