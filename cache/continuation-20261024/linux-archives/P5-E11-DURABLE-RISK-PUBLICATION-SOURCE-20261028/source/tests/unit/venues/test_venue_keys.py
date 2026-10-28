"""Key-permission and account-mode verdicts (multi-venue plan .cache/mv-design/PLAN.md, task MV2).

``judge_binance`` (trader_domain.binance_keys) wraps the Binance key model; ``judge_bybit`` and
``judge_okx`` (trader_domain.venue_keys) follow the plan's rows for Bybit ``query-api`` and OKX
``account/config``, as amended by the MV AMENDMENT FV (H-FV4: OKX Transfer, Loan and Earn) and the
lane D verification of 2026-10-23 (MV-06: Bybit ContractTrade is required, Derivatives is set by
Bybit). Every judge is compared with an oracle written out here, over EVERY combination of its
flags: the Binance table whole; the Bybit and OKX tables over their permission flags and over
their account and binding flags, then the two halves crossed (each half whole against the other
half's covering rows), because the verdict is the worst finding and the findings of the halves must
simply add up. UNKNOWN is never PASS anywhere. The equality with the preflight's own Binance key
checks is tests/unit/venues/test_binance_key_preflight.py (it imports the Linux-only Store).
"""

import itertools
from collections.abc import Iterator, Sequence
from typing import Final

import pytest

from trader_domain import venue_keys
from trader_domain.binance_keys import RESTRICTIONS_READ, judge_binance
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.risk_inputs import AccountModes
from trader_domain.venue_keys import (
    DAY_MS,
    SUBJECT_MAX_CHARS,
    AccountModeCheck,
    BybitAccountFacts,
    BybitKeyFacts,
    FindingScope,
    KeyFinding,
    KeyPermissions,
    KeyReason,
    KeyVerdict,
    ModeSetting,
    OkxConfigFacts,
    PermissionGroup,
    bybit_account_modes,
    finding,
    judge_bybit,
    judge_okx,
    okx_account_modes,
    worst_verdict,
)
from trader_domain.venues import VenueId

type Row = tuple[KeyReason, KeyVerdict, FindingScope, str]

PASS: Final = KeyVerdict.PASS
FAIL: Final = KeyVerdict.FAIL
WARN: Final = KeyVerdict.WARN
UNKNOWN: Final = KeyVerdict.UNKNOWN
KEY: Final = FindingScope.KEY
FUNDS: Final = FindingScope.FUNDS
ACCOUNT: Final = FindingScope.ACCOUNT
SETUP: Final = FindingScope.SETUP
TRI: Final = (True, False, None)


def rows(permissions: KeyPermissions) -> set[Row]:
    return {(f.reason, f.verdict, f.scope, f.subject) for f in permissions.reasons}


def verdict_of(expected: set[Row]) -> KeyVerdict:
    return worst_verdict(row[1] for row in expected)


# --- the vocabulary ---------------------------------------------------------------------------


def test_the_worst_finding_wins_in_the_preflights_order() -> None:
    assert worst_verdict([]) is PASS
    assert worst_verdict([WARN, UNKNOWN]) is UNKNOWN
    assert worst_verdict([UNKNOWN, FAIL, WARN]) is FAIL
    assert worst_verdict([WARN, PASS]) is WARN


REASON_TABLE: Final[dict[KeyReason, tuple[set[FindingScope], set[KeyVerdict]]]] = {
    KeyReason.WITHDRAW_ENABLED: ({FUNDS}, {FAIL}),
    KeyReason.TRANSFER_ENABLED: ({FUNDS}, {FAIL}),
    KeyReason.TRADE_NOT_ENABLED: ({KEY}, {FAIL, WARN}),
    KeyReason.READ_ONLY_KEY: ({KEY}, {FAIL}),
    KeyReason.PERMISSION_NOT_ALLOWED: ({KEY}, {FAIL}),
    KeyReason.PERMISSION_HELD: ({KEY}, {WARN}),
    KeyReason.PERMISSION_UNDECIDED: ({KEY}, {WARN}),
    KeyReason.PERMISSION_UNKNOWN: ({KEY}, {FAIL}),
    KeyReason.READ_KEY_CAN_TRADE: ({KEY}, {FAIL}),
    KeyReason.SINGLE_KEY_MODEL: ({KEY}, {WARN}),
    KeyReason.FIX_API_KEY: ({KEY}, {FAIL}),
    KeyReason.IP_NOT_BOUND: ({KEY}, {WARN}),
    KeyReason.KEY_EXPIRED: ({KEY}, {FAIL}),
    KeyReason.ACCOUNT_NOT_UNIFIED: ({ACCOUNT}, {FAIL}),
    KeyReason.ACCOUNT_LEVEL_UNSUPPORTED: ({ACCOUNT}, {FAIL}),
    KeyReason.ACCOUNT_TYPE_UNSUPPORTED: ({ACCOUNT}, {FAIL}),
    KeyReason.ACCOUNT_ROLE_UNSUPPORTED: ({ACCOUNT}, {FAIL}),
    KeyReason.POSITION_MODE_SETUP: ({SETUP}, {WARN}),
    KeyReason.MARGIN_MODE_SETUP: ({SETUP}, {WARN}),
    KeyReason.NOT_REPORTED: (set(FindingScope), {UNKNOWN}),
}
"""Every reason's scopes and verdicts, written out: the table is the defence for findings built
outside the judges (the adapters of tasks MV9, MV10 and MV22), so it is pinned row for row."""


def test_every_reason_has_its_scopes_and_verdicts() -> None:
    rules = venue_keys._REASON_RULES
    assert {
        reason: (set(rule.scopes), set(rule.verdicts)) for reason, rule in rules.items()
    } == REASON_TABLE
    assert set(rules) == set(KeyReason)
    assert all(rule.verdicts and rule.scopes for rule in rules.values())
    assert PASS not in set().union(*(rule.verdicts for rule in rules.values()))
    funds = {reason for reason, rule in rules.items() if FUNDS in rule.scopes}
    assert funds == {KeyReason.WITHDRAW_ENABLED, KeyReason.TRANSFER_ENABLED, KeyReason.NOT_REPORTED}
    setup = {reason for reason, rule in rules.items() if rule.scopes == {SETUP}}
    assert setup == {KeyReason.POSITION_MODE_SETUP, KeyReason.MARGIN_MODE_SETUP}
    assert all(rules[reason].verdicts == {WARN} for reason in setup)


@pytest.mark.parametrize(
    ("reason", "verdict", "scope"),
    [
        (KeyReason.WITHDRAW_ENABLED, WARN, FUNDS),
        (KeyReason.WITHDRAW_ENABLED, FAIL, KEY),
        (KeyReason.TRANSFER_ENABLED, FAIL, KEY),
        (KeyReason.NOT_REPORTED, PASS, KEY),
        (KeyReason.NOT_REPORTED, WARN, FUNDS),
        (KeyReason.IP_NOT_BOUND, FAIL, KEY),
        (KeyReason.POSITION_MODE_SETUP, FAIL, SETUP),
        (KeyReason.ACCOUNT_NOT_UNIFIED, FAIL, KEY),
    ],
)
def test_a_finding_refuses_a_scope_or_verdict_its_reason_does_not_take(
    reason: KeyReason, verdict: KeyVerdict, scope: FindingScope
) -> None:
    with pytest.raises(ValueError, match="does not take"):
        KeyFinding(reason=reason, verdict=verdict, scope=scope, subject="x")


def permissions(**changes: object) -> KeyPermissions:
    fields: dict[str, object] = {
        "venue": VenueId.OKX,
        "trade": True,
        "read_only": False,
        "withdraw": False,
        "transfer": False,
        "other_groups": (),
        "ip_bound": True,
        "expires_at_ms": None,
        "verdict": PASS,
        "reasons": (),
    }
    fields.update(changes)
    return KeyPermissions(**fields)  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["trade", "withdraw", "transfer"])
def test_m2_6_unknown_is_never_pass(field: str) -> None:
    assert permissions().verdict is PASS
    with pytest.raises(ValueError, match="UNKNOWN is never PASS"):
        permissions(**{field: None})


def test_permissions_refuse_a_verdict_that_is_not_the_worst_finding() -> None:
    warn = finding(KeyReason.IP_NOT_BOUND, WARN, KEY, "ip")
    with pytest.raises(ValueError, match="worst"):
        permissions(reasons=(warn,))
    with pytest.raises(ValueError, match="worst"):
        permissions(verdict=FAIL, reasons=(warn,))
    with pytest.raises(ValueError, match="repeats"):
        permissions(verdict=WARN, reasons=(warn, warn))
    with pytest.raises(ValueError, match="repeats"):
        permissions(other_groups=("Spot", "Spot"))
    with pytest.raises(ValueError, match="FUNDS FAIL"):
        permissions(withdraw=True, verdict=WARN, reasons=(warn,))
    held = permissions(verdict=WARN, reasons=(warn,))
    assert not held.funds_access
    assert held.findings_of(KEY) == (warn,)
    assert held.findings_of(FUNDS) == ()


def test_a_long_subject_is_cut_not_refused() -> None:
    made = finding(KeyReason.PERMISSION_UNKNOWN, FAIL, KEY, "x" * 500)
    assert made.subject == "x" * SUBJECT_MAX_CHARS
    with pytest.raises(ValueError, match="at most"):
        KeyFinding(reason=KeyReason.PERMISSION_UNKNOWN, verdict=FAIL, scope=KEY, subject="x" * 97)


# --- Binance: the key model, flag for flag ------------------------------------------------------

BINANCE_FIELDS: Final = (
    ("enable_withdrawals", "enableWithdrawals"),
    ("enable_internal_transfer", "enableInternalTransfer"),
    ("permits_universal_transfer", "permitsUniversalTransfer"),
    ("enable_spot_and_margin_trading", "enableSpotAndMarginTrading"),
    ("enable_margin", "enableMargin"),
    ("enable_portfolio_margin_trading", "enablePortfolioMarginTrading"),
    ("enable_futures", "enableFutures"),
    ("enable_vanilla_options", "enableVanillaOptions"),
    ("enable_fix_api_trade", "enableFixApiTrade"),
)
NAME: Final = dict(BINANCE_FIELDS)
OTHER_FIELDS: Final = (
    "enable_spot_and_margin_trading",
    "enable_margin",
    "enable_portfolio_margin_trading",
    "enable_vanilla_options",
    "enable_fix_api_trade",
)
FULL: Final = ExchangeKeyModel.SINGLE_KEY_FULL_TRADING
FUTURES_ONLY: Final = ExchangeKeyModel.SINGLE_KEY_FUTURES
SEPARATE: Final = ExchangeKeyModel.SEPARATE_READ_TRADE


type FlagRow = tuple[KeyReason, KeyVerdict, FindingScope]

HELD: Final[FlagRow] = (KeyReason.PERMISSION_HELD, WARN, KEY)
NOT_ALLOWED: Final[FlagRow] = (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY)
UNDECIDED: Final[FlagRow] = (KeyReason.PERMISSION_UNDECIDED, WARN, KEY)
WITHDRAW_FAIL: Final[FlagRow] = (KeyReason.WITHDRAW_ENABLED, FAIL, FUNDS)
TRANSFER_FAIL: Final[FlagRow] = (KeyReason.TRANSFER_ENABLED, FAIL, FUNDS)
NO_FUTURES: Final[FlagRow] = (KeyReason.TRADE_NOT_ENABLED, WARN, KEY)
STRICT_ON: Final[dict[str, FlagRow | None]] = {
    "enable_withdrawals": WITHDRAW_FAIL,
    "enable_internal_transfer": TRANSFER_FAIL,
    "permits_universal_transfer": TRANSFER_FAIL,
    "enable_spot_and_margin_trading": NOT_ALLOWED,
    "enable_margin": NOT_ALLOWED,
    "enable_portfolio_margin_trading": NOT_ALLOWED,
    "enable_futures": (KeyReason.READ_KEY_CAN_TRADE, FAIL, KEY),
    "enable_vanilla_options": NOT_ALLOWED,
    "enable_fix_api_trade": NOT_ALLOWED,
}
BINANCE_ON: Final[dict[ExchangeKeyModel, dict[str, FlagRow | None]]] = {
    SEPARATE: STRICT_ON,
    FUTURES_ONLY: {**STRICT_ON, "enable_futures": None},
    FULL: {
        "enable_withdrawals": WITHDRAW_FAIL,
        "enable_internal_transfer": TRANSFER_FAIL,
        "permits_universal_transfer": HELD,
        "enable_spot_and_margin_trading": HELD,
        "enable_margin": HELD,
        "enable_portfolio_margin_trading": NOT_ALLOWED,
        "enable_futures": HELD,
        "enable_vanilla_options": UNDECIDED,
        "enable_fix_api_trade": UNDECIDED,
    },
}
"""What a flag that is ON gives, model by model: SECURITY SC-D03 (the READ key reads only, the
single futures key may trade futures only) and the answer of 2026-10-10 (the full-trading key
holds universal transfer, spot and margin trading, margin and futures; options and FIX trading
are named by no decision); withdrawals, internal transfer and portfolio margin FAIL under every
model."""
BINANCE_OFF: Final[dict[ExchangeKeyModel, dict[str, FlagRow | None]]] = {
    model: {
        field: NO_FUTURES if field == "enable_futures" and model.is_single_key else None
        for field, _ in BINANCE_FIELDS
    }
    for model in ExchangeKeyModel
}
"""What a flag that is OFF gives: nothing, except futures OFF on a single key (a WARN: the product
trades futures only)."""
BINANCE_UNSAID: Final[dict[str, FindingScope | None]] = {
    "enable_withdrawals": FUNDS,
    "enable_internal_transfer": FUNDS,
    "permits_universal_transfer": FUNDS,
    "enable_spot_and_margin_trading": KEY,
    "enable_margin": KEY,
    "enable_portfolio_margin_trading": KEY,
    "enable_futures": KEY,
    "enable_vanilla_options": None,
    "enable_fix_api_trade": None,
}
"""The scope of a flag the exchange did not send (UNKNOWN); options and FIX trading are outside
the core set, so an unsaid one is information only (None), as in the preflight."""


def binance_expected(values: dict[str, bool | None], model: ExchangeKeyModel) -> set[Row]:
    """The Binance table, written out above, flag by flag."""
    out: set[Row] = set()
    for field, value in values.items():
        if value is None:
            scope = BINANCE_UNSAID[field]
            row = None if scope is None else (KeyReason.NOT_REPORTED, UNKNOWN, scope)
        else:
            row = (BINANCE_ON if value else BINANCE_OFF)[model][field]
        if row is not None:
            out.add((*row, NAME[field]))
    if model.is_single_key:
        out.add((KeyReason.SINGLE_KEY_MODEL, WARN, KEY, model.value))
    return out


def binance_combinations() -> Iterator[dict[str, bool | None]]:
    for values in itertools.product(TRI, repeat=len(BINANCE_FIELDS)):
        yield dict(zip((field for field, _ in BINANCE_FIELDS), values, strict=True))


def tri_any(*values: bool | None) -> bool | None:
    if True in values:
        return True
    return False if all(v is False for v in values) else None


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
def test_the_binance_truth_table_over_every_flag(model: ExchangeKeyModel) -> None:
    for values in binance_combinations():
        judged = judge_binance(ApiRestrictions(**values, ip_restrict=True), model)
        expected = binance_expected(values, model)
        assert rows(judged) == expected, values
        assert judged.verdict is verdict_of(expected)
        assert judged.venue is VenueId.BINANCE
        assert judged.trade is values["enable_futures"]
        assert judged.withdraw is values["enable_withdrawals"]
        assert judged.transfer is tri_any(
            values["enable_internal_transfer"], values["permits_universal_transfer"]
        )
        trading = tri_any(*(values[f] for f, _ in BINANCE_FIELDS[3:]))
        assert judged.read_only is (None if trading is None else not trading)
        assert judged.other_groups == tuple(
            NAME[f] for f, _ in BINANCE_FIELDS if f in OTHER_FIELDS and values[f] is True
        )
        assert judged.funds_access is any(row[2] is FUNDS and row[1] is FAIL for row in expected)


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
@pytest.mark.parametrize("ip", TRI)
def test_the_binance_binding_is_the_exchanges_ip_restriction(
    model: ExchangeKeyModel, ip: bool | None
) -> None:
    judged = judge_binance(ApiRestrictions(ip_restrict=ip), model)
    assert judged.ip_bound is ip
    assert judged.expires_at_ms is None


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
def test_no_binance_answer_is_unknown(model: ExchangeKeyModel) -> None:
    judged = judge_binance(None, model)
    assert judged.verdict is UNKNOWN
    assert (judged.trade, judged.withdraw, judged.transfer, judged.read_only) == (None,) * 4
    expected = {(KeyReason.NOT_REPORTED, UNKNOWN, KEY, RESTRICTIONS_READ)}
    if model.is_single_key:
        expected.add((KeyReason.SINGLE_KEY_MODEL, WARN, KEY, model.value))
    assert rows(judged) == expected


def test_the_default_binance_key_is_a_warn_at_best() -> None:
    clean = dict.fromkeys((field for field, _ in BINANCE_FIELDS), False)
    clean["enable_futures"] = True
    judged = judge_binance(ApiRestrictions(**clean), FULL)
    assert judged.verdict is WARN
    strict = judge_binance(ApiRestrictions(**clean), FUTURES_ONLY)
    assert strict.verdict is WARN  # the single-key statement nothing silences
    read_key = dict(clean, enable_futures=False)
    assert judge_binance(ApiRestrictions(**read_key), SEPARATE).verdict is PASS
    withdraw = dict(clean, enable_withdrawals=True)
    judged = judge_binance(ApiRestrictions(**withdraw), FULL)
    assert judged.verdict is FAIL
    assert judged.funds_access


# --- Bybit -------------------------------------------------------------------------------------

AS_OF: Final = 1_792_099_620_000


def group(name: str, *granted: str) -> PermissionGroup:
    return PermissionGroup(name=name, granted=granted)


CONTRACT: Final = group("ContractTrade", "Order", "Position")
TRADE_GROUPS: Final = {
    "none": (),
    "order only": (group("ContractTrade", "Order"),),
    "position only": (group("ContractTrade", "Position"),),
    "contract": (CONTRACT,),
    "contract plus": (group("ContractTrade", "Order", "Position", "Other"),),
    "derivatives only": (group("Derivatives", "DerivativesTrade"),),
    "contract and derivatives": (CONTRACT, group("Derivatives", "DerivativesTrade")),
    "contract and odd derivatives": (CONTRACT, group("Derivatives", "Something")),
}
TRADING_GROUPS: Final = frozenset(
    {"contract", "contract plus", "contract and derivatives", "contract and odd derivatives"}
)
"""ContractTrade {Order, Position} is required; Derivatives alone is not trading (lane D MV-06)."""
WALLET: Final = ("Withdraw", "AccountTransfer", "SubMemberTransfer", "NewWalletRight")
"""The funds group's names, and one no document lists: ANY entry of ``Wallet`` is a FUNDS FAIL."""
OTHER_GROUPS: Final = {
    "none": (),
    "spot": (group("Spot", "SpotTrade"),),
    "earn": (group("Earn", "Earn"),),
    "exchange": (group("Exchange", "ExchangeHistory"),),
    "new group": (group("NewGroup", "Thing"),),
    "empty group": (group("Options"),),
}
REFUSED_OTHERS: Final = frozenset({"spot", "earn", "exchange", "new group"})
EXPIRY: Final[dict[str, tuple[int | None, int | None]]] = {
    "none": (None, -1),
    "unsaid": (None, None),
    "future": (AS_OF + DAY_MS * 30, 89),
    "deadline sooner": (AS_OF + DAY_MS * 30, 2),
    "deadline only": (None, 89),
    "expiredAt only": (AS_OF + DAY_MS * 10, None),
    "deadline past": (None, 0),
    "expired": (AS_OF - 1, 5),
}
IPS: Final = {"none bound": (), "any": ("*",), "bound": ("84.8.101.215",), "unsaid": None}
READ_ONLY_VALUES: Final = (0, 1, 2, None)
UTA_VALUES: Final = (1, 0, 2, None)


def bybit_facts(**changes: object) -> BybitKeyFacts:
    fields: dict[str, object] = {
        "read_only": 0,
        "permissions": TRADE_GROUPS["contract"],
        "ips": IPS["bound"],
        "is_fix_api": False,
        "uta": 1,
        "expired_at_ms": None,
        "deadline_day": -1,
        "as_of_ms": AS_OF,
    }
    fields.update(changes)
    return BybitKeyFacts(**fields)  # type: ignore[arg-type]


def bybit_groups(groups: str, wallet: tuple[str, ...], other: str) -> tuple[PermissionGroup, ...]:
    found = [*TRADE_GROUPS[groups], *OTHER_GROUPS[other]]
    if wallet:
        found.append(PermissionGroup(name="Wallet", granted=wallet))
    return tuple(found)


def wallets() -> list[tuple[str, ...]]:
    return [
        tuple(name for name, on in zip(WALLET, flags, strict=True) if on)
        for flags in itertools.product((True, False), repeat=len(WALLET))
    ]


type BybitPermissionCase = tuple[int | None, str | None, tuple[str, ...], str]
type BybitFlagCase = tuple[bool | None, int | None, str, str]


def bybit_permission_cases() -> list[BybitPermissionCase]:
    cases: list[BybitPermissionCase] = []
    for read_only in READ_ONLY_VALUES:
        cases.append((read_only, None, (), "none"))
        cases.extend(
            (read_only, groups, wallet, other)
            for groups, wallet, other in itertools.product(TRADE_GROUPS, wallets(), OTHER_GROUPS)
        )
    return cases


def bybit_flag_cases() -> list[BybitFlagCase]:
    return list(itertools.product(TRI, UTA_VALUES, IPS, EXPIRY))


def bybit_permission_expected(case: BybitPermissionCase) -> set[Row]:
    read_only, groups, wallet, other = case
    out: set[Row] = set()
    if read_only not in {0, 1}:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "readOnly"))
    elif read_only == 1:
        out.add((KeyReason.READ_ONLY_KEY, FAIL, KEY, "readOnly"))
    if groups is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "permissions"))
        return out
    if groups not in TRADING_GROUPS:
        out.add((KeyReason.TRADE_NOT_ENABLED, FAIL, KEY, "ContractTrade.Order+Position"))
    for name in wallet:
        reason = KeyReason.WITHDRAW_ENABLED if name == "Withdraw" else KeyReason.TRANSFER_ENABLED
        out.add((reason, FAIL, FUNDS, f"Wallet.{name}"))
    if other in REFUSED_OTHERS:
        out.add((KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, OTHER_GROUPS[other][0].name))
    return out


def bybit_flag_expected(case: BybitFlagCase) -> tuple[set[Row], bool | None, int | None]:
    fix, uta, ips, expiry = case
    out: set[Row] = set()
    if fix is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "isFixApi"))
    elif fix:
        out.add((KeyReason.FIX_API_KEY, FAIL, KEY, "isFixApi"))
    if uta is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, ACCOUNT, "uta"))
    elif uta != 1:
        out.add((KeyReason.ACCOUNT_NOT_UNIFIED, FAIL, ACCOUNT, "uta"))
    bound: bool | None = None
    if ips == "unsaid":
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "ips"))
    else:
        bound = ips == "bound"
        if not bound:
            out.add((KeyReason.IP_NOT_BOUND, WARN, KEY, "ips"))
    expired_at, deadline = EXPIRY[expiry]
    by_days = None if deadline is None or deadline < 0 else AS_OF + deadline * DAY_MS
    expires = min((m for m in (expired_at, by_days) if m is not None), default=None)
    if expires is None and bound is False:
        # an unbound key expires after 90 days and Bybit reports it (lane D MV-13): not "none"
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "expiredAt"))
    elif expires is not None and expires <= AS_OF:
        out.add((KeyReason.KEY_EXPIRED, FAIL, KEY, "expiredAt"))
    return out, bound, expires


def judge_bybit_case(permission: BybitPermissionCase, flags: BybitFlagCase) -> KeyPermissions:
    read_only, groups, wallet, other = permission
    fix, uta, ips, expiry = flags
    expired_at, deadline = EXPIRY[expiry]
    return judge_bybit(
        bybit_facts(
            read_only=read_only,
            permissions=None if groups is None else bybit_groups(groups, wallet, other),
            is_fix_api=fix,
            uta=uta,
            ips=IPS[ips],
            expired_at_ms=expired_at,
            deadline_day=deadline,
        )
    )


CLEAN_BYBIT_FLAGS: Final[BybitFlagCase] = (False, 1, "bound", "none")
CLEAN_BYBIT_PERMISSION: Final[BybitPermissionCase] = (0, "contract", (), "none")


def test_the_bybit_permission_truth_table() -> None:
    for case in bybit_permission_cases():
        read_only, groups, wallet, _ = case
        judged = judge_bybit_case(case, CLEAN_BYBIT_FLAGS)
        expected = bybit_permission_expected(case)
        assert rows(judged) == expected, case
        assert judged.verdict is verdict_of(expected)
        assert judged.read_only is (read_only == 1 if read_only in {0, 1} else None)
        if groups is None:
            assert (judged.trade, judged.withdraw, judged.transfer) == (None, None, None)
            assert judged.other_groups == ()
            continue
        assert judged.withdraw is ("Withdraw" in wallet)
        assert judged.transfer is any(name != "Withdraw" for name in wallet)
        if read_only == 1 or groups not in TRADING_GROUPS:
            assert judged.trade is False
        else:
            assert judged.trade is (True if read_only == 0 else None)
        assert judged.funds_access is bool(wallet)
        other = case[3]
        assert judged.other_groups == (
            (OTHER_GROUPS[other][0].name,) if other in REFUSED_OTHERS else ()
        )


def test_the_bybit_account_and_binding_truth_table() -> None:
    for case in bybit_flag_cases():
        judged = judge_bybit_case(CLEAN_BYBIT_PERMISSION, case)
        expected, bound, expires = bybit_flag_expected(case)
        assert rows(judged) == expected, case
        assert judged.verdict is verdict_of(expected)
        assert (judged.ip_bound, judged.expires_at_ms) == (bound, expires)


def covering[T](cases: Sequence[T], expected: dict[T, set[Row]]) -> list[T]:
    """Cases that together show every finding row the whole half can show, the clean one first."""
    chosen: list[T] = [cases[0]]
    seen: set[Row] = set(expected[cases[0]])
    for case in cases:
        if not expected[case] <= seen:
            chosen.append(case)
            seen |= expected[case]
    return chosen


def test_the_bybit_halves_add_up() -> None:
    permission_cases = [CLEAN_BYBIT_PERMISSION, *bybit_permission_cases()]
    flag_cases = [CLEAN_BYBIT_FLAGS, *bybit_flag_cases()]
    permission_rows = {case: bybit_permission_expected(case) for case in permission_cases}
    flag_rows = {case: bybit_flag_expected(case)[0] for case in flag_cases}
    crossed = [
        *itertools.product(permission_cases, covering(flag_cases, flag_rows)),
        *itertools.product(covering(permission_cases, permission_rows), flag_cases),
    ]
    for permission, flags in crossed:
        expected = permission_rows[permission] | flag_rows[flags]
        judged = judge_bybit_case(permission, flags)
        assert rows(judged) == expected, (permission, flags)
        assert judged.verdict is verdict_of(expected)


def test_m2_4_a_bybit_transfer_permission_is_a_funds_fail() -> None:
    judged = judge_bybit(
        bybit_facts(permissions=bybit_groups("contract", ("AccountTransfer",), "none"))
    )
    assert judged.verdict is FAIL
    assert judged.funds_access
    assert judged.transfer is True
    assert judged.withdraw is False
    assert judged.findings_of(FUNDS) == (
        finding(KeyReason.TRANSFER_ENABLED, FAIL, FUNDS, "Wallet.AccountTransfer"),
    )


def test_any_other_wallet_entry_is_a_transfer_fail_listed_in_name_order() -> None:
    """Plan MV2 ("any Wallet group ... is FAIL"): a Wallet entry no document names can move funds
    too, so it is a FUNDS FAIL and the key's ``transfer`` is True; the findings are in name order
    whatever order the venue sent."""
    lone = judge_bybit(bybit_facts(permissions=(CONTRACT, group("Wallet", "NewWalletRight"))))
    assert lone.verdict is FAIL
    assert lone.funds_access
    assert (lone.withdraw, lone.transfer) == (False, True)
    assert lone.findings_of(FUNDS) == (
        finding(KeyReason.TRANSFER_ENABLED, FAIL, FUNDS, "Wallet.NewWalletRight"),
    )
    every = judge_bybit(bybit_facts(permissions=(CONTRACT, group("Wallet", *reversed(WALLET)))))
    assert [item.subject for item in every.findings_of(FUNDS)] == [
        f"Wallet.{name}" for name in sorted(WALLET)
    ]


def test_m2_7_a_read_only_bybit_key_never_trades() -> None:
    judged = judge_bybit(bybit_facts(read_only=1, permissions=bybit_groups("contract", (), "none")))
    assert judged.trade is False
    assert judged.read_only is True
    assert judged.verdict is FAIL
    assert (KeyReason.READ_ONLY_KEY, FAIL, KEY, "readOnly") in rows(judged)


def test_mv06_bybit_needs_contract_trade_and_tolerates_derivatives() -> None:
    """Lane D MV-06: ContractTrade {Order, Position} is the requestable permission; Bybit sets
    Derivatives by itself, so Derivatives alone is not trading and never a FAIL beside it."""
    alone = judge_bybit(bybit_facts(permissions=TRADE_GROUPS["derivatives only"]))
    assert alone.trade is False
    assert alone.verdict is FAIL
    assert rows(alone) == {
        (KeyReason.TRADE_NOT_ENABLED, FAIL, KEY, "ContractTrade.Order+Position"),
    }
    for name in ("contract and derivatives", "contract and odd derivatives"):
        both = judge_bybit(bybit_facts(permissions=TRADE_GROUPS[name]))
        assert both.verdict is PASS, name
        assert both.trade is True
        assert both.other_groups == ()


def test_a_clean_bybit_key_passes_and_an_unbound_one_warns() -> None:
    clean = judge_bybit(bybit_facts())
    assert clean.verdict is PASS
    assert (clean.trade, clean.read_only, clean.withdraw, clean.transfer) == (
        True,
        False,
        False,
        False,
    )
    assert clean.venue is VenueId.BYBIT
    assert judge_bybit(bybit_facts(ips=("*",), deadline_day=89)).verdict is WARN
    assert judge_bybit(bybit_facts(ips=("84.8.101.215", "*"), deadline_day=89)).verdict is WARN


@pytest.mark.parametrize("ips", [(), ("*",), ("84.8.101.215", "*")])
@pytest.mark.parametrize("deadline", [None, -1])
def test_mv13_an_unbound_bybit_key_without_its_expiry_is_unknown(
    ips: tuple[str, ...], deadline: int | None
) -> None:
    """Lane D MV-13: a Bybit key with no bound IP expires after 90 days and query-api reports its
    expiredAt and deadlineDay, so a read that gives no expiry moment for it is NOT_REPORTED (the
    countdown of task MV22 must start), never "no expiry"; a bound key reports none."""
    unbound = judge_bybit(bybit_facts(ips=ips, expired_at_ms=None, deadline_day=deadline))
    assert unbound.verdict is UNKNOWN
    assert unbound.expires_at_ms is None
    assert rows(unbound) == {
        (KeyReason.IP_NOT_BOUND, WARN, KEY, "ips"),
        (KeyReason.NOT_REPORTED, UNKNOWN, KEY, "expiredAt"),
    }
    known = judge_bybit(bybit_facts(ips=ips, expired_at_ms=AS_OF + DAY_MS, deadline_day=deadline))
    assert known.verdict is WARN
    assert known.expires_at_ms == AS_OF + DAY_MS
    bound = judge_bybit(bybit_facts(expired_at_ms=None, deadline_day=deadline))
    assert bound.verdict is PASS
    assert bound.expires_at_ms is None
    unsaid = judge_bybit(bybit_facts(ips=None, expired_at_ms=None, deadline_day=deadline))
    assert rows(unsaid) == {(KeyReason.NOT_REPORTED, UNKNOWN, KEY, "ips")}


def test_bybit_permission_groups_must_not_repeat() -> None:
    with pytest.raises(ValueError, match="repeats"):
        bybit_facts(permissions=(CONTRACT, CONTRACT))


# --- OKX ----------------------------------------------------------------------------------------

TOKENS: Final = ("read_only", "trade", "withdraw", "transfer", "loan", "earn", "withdrawx")
KNOWN_TOKENS: Final = frozenset({"read_only", "trade", "withdraw", "transfer", "loan", "earn"})
ODD_PERMS: Final = (
    None,
    "",
    "trade,,read_only",
    " trade",
    "Trade",
    "no_withdraw",
    "read_only,trade,Transfer",
    "read_only,trade,transfers",
    "trade,trade,read_only",
)
IP_VALUES: Final = ("", "84.8.101.215,1.2.3.4", None)
CONFIRMED: Final = (False, True)


def perms() -> list[str | None]:
    found: list[str | None] = list(ODD_PERMS)
    found.extend(
        ",".join(t for t, on in zip(TOKENS, flags, strict=True) if on)
        for flags in itertools.product((True, False), repeat=len(TOKENS))
    )
    return found


def okx_facts(**changes: object) -> OkxConfigFacts:
    fields: dict[str, object] = {
        "perm": "read_only,trade",
        "acct_lv": "2",
        "pos_mode": "net_mode",
        "ct_iso_mode": "automatic",
        "account_type": "0",
        "role_type": "0",
        "ip": "84.8.101.215",
    }
    fields.update(changes)
    return OkxConfigFacts(**fields)  # type: ignore[arg-type]


type OkxPermissionCase = tuple[str | None, str | None, bool]
type OkxAccountCase = tuple[str | None, str | None, str | None, str | None, str | None]


def okx_confirmation_stands(tokens: set[str], *, confirmed: bool) -> bool:
    """His confirmation stands in for the new tokens only while no unknown token is there: an
    unknown token may be one of them under another spelling (U-OKX-1)."""
    return confirmed and not tokens - KNOWN_TOKENS


def okx_token_rows(tokens: set[str], *, confirmed: bool) -> set[Row]:
    """The findings of a reported ``perm``: trade needed; withdraw and transfer FUNDS FAILs; loan
    and earn FAILs (H-FV4); an absent new token unknown unless his confirmation stands; any other
    token a FAIL."""
    out: set[Row] = set()
    if "trade" not in tokens:
        out.add((KeyReason.TRADE_NOT_ENABLED, FAIL, KEY, "perm"))
    for token, row in (("withdraw", WITHDRAW_FAIL), ("transfer", TRANSFER_FAIL)):
        if token in tokens:
            out.add((*row, f"perm.{token}"))
    out.update(
        (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, f"perm.{token}")
        for token in ("loan", "earn")
        if token in tokens
    )
    if not okx_confirmation_stands(tokens, confirmed=confirmed):
        out.update(
            (KeyReason.NOT_REPORTED, UNKNOWN, scope, f"perm.{token}")
            for token, scope in (("transfer", FUNDS), ("loan", KEY), ("earn", KEY))
            if token not in tokens
        )
    out.update(
        (KeyReason.PERMISSION_UNKNOWN, FAIL, KEY, f"perm.{token}")
        for token in tokens - KNOWN_TOKENS
    )
    return out


def okx_perm_expected(case: OkxPermissionCase) -> set[Row]:
    perm, ip, confirmed = case
    out: set[Row] = (
        {(KeyReason.NOT_REPORTED, UNKNOWN, KEY, "perm")}
        if perm is None
        else okx_token_rows(set(perm.split(",")), confirmed=confirmed)
    )
    if ip is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "ip"))
    elif ip == "":
        out.add((KeyReason.IP_NOT_BOUND, WARN, KEY, "ip"))
    return out


def okx_account_expected(case: OkxAccountCase) -> set[Row]:
    level, pos, iso, kind, role = case
    out: set[Row] = set()
    for value, subject, reason, allowed in (
        (level, "acctLv", KeyReason.ACCOUNT_LEVEL_UNSUPPORTED, {"2"}),
        (kind, "type", KeyReason.ACCOUNT_TYPE_UNSUPPORTED, {"0", "1"}),
        (role, "roleType", KeyReason.ACCOUNT_ROLE_UNSUPPORTED, {"0"}),
    ):
        if value is None:
            out.add((KeyReason.NOT_REPORTED, UNKNOWN, ACCOUNT, subject))
        elif value not in allowed:
            out.add((reason, FAIL, ACCOUNT, subject))
    for value, subject, reason, wanted in (
        (pos, "posMode", KeyReason.POSITION_MODE_SETUP, "net_mode"),
        (iso, "ctIsoMode", KeyReason.MARGIN_MODE_SETUP, "automatic"),
    ):
        if value is None:
            out.add((KeyReason.NOT_REPORTED, UNKNOWN, SETUP, subject))
        elif value != wanted:
            out.add((reason, WARN, SETUP, subject))
    return out


LEVELS: Final = ("1", "2", "3", "4", None)
POS_MODES: Final = ("net_mode", "long_short_mode", None)
ISO_MODES: Final = ("automatic", "autonomy", None)
KINDS: Final = ("0", "1", "2", "5", None)
ROLES: Final = ("0", "1", "2", None)
CLEAN_OKX_PERMISSION: Final[OkxPermissionCase] = ("read_only,trade", "84.8.101.215", True)
CLEAN_OKX_ACCOUNT: Final[OkxAccountCase] = ("2", "net_mode", "automatic", "0", "0")


def okx_permission_cases() -> list[OkxPermissionCase]:
    return list(itertools.product(perms(), IP_VALUES, CONFIRMED))


def okx_account_cases() -> list[OkxAccountCase]:
    return list(itertools.product(LEVELS, POS_MODES, ISO_MODES, KINDS, ROLES))


def judge_okx_case(permission: OkxPermissionCase, account: OkxAccountCase) -> KeyPermissions:
    perm, ip, confirmed = permission
    level, pos, iso, kind, role = account
    facts = OkxConfigFacts(
        perm=perm,
        acct_lv=level,
        pos_mode=pos,
        ct_iso_mode=iso,
        account_type=kind,
        role_type=role,
        ip=ip,
    )
    return judge_okx(facts, confirmed_read_trade_only=confirmed)


def test_the_okx_permission_truth_table() -> None:
    for case in okx_permission_cases():
        perm, ip, confirmed = case
        judged = judge_okx_case(case, CLEAN_OKX_ACCOUNT)
        expected = okx_perm_expected(case)
        assert rows(judged) == expected, case
        assert judged.verdict is verdict_of(expected)
        assert judged.venue is VenueId.OKX
        tokens = None if perm is None else set(perm.split(","))
        assert judged.trade is (None if tokens is None else "trade" in tokens)
        assert judged.read_only is (None if tokens is None else "trade" not in tokens)
        assert judged.withdraw is (None if tokens is None else "withdraw" in tokens)
        if tokens is None:
            assert judged.transfer is None
        elif "transfer" in tokens:
            assert judged.transfer is True
        else:
            stands = okx_confirmation_stands(tokens, confirmed=confirmed)
            assert judged.transfer is (False if stands else None)
        assert judged.other_groups == (
            ()
            if tokens is None
            else tuple(sorted(tokens - {"read_only", "trade", "withdraw", "transfer"}))
        )
        assert judged.ip_bound is (None if ip is None else ip != "")
        assert judged.expires_at_ms is None


def test_the_okx_account_truth_table() -> None:
    for case in okx_account_cases():
        judged = judge_okx_case(CLEAN_OKX_PERMISSION, case)
        expected = okx_account_expected(case)
        assert rows(judged) == expected, case
        assert judged.verdict is verdict_of(expected)


def test_the_okx_halves_add_up() -> None:
    permission_cases = [CLEAN_OKX_PERMISSION, *okx_permission_cases()]
    account_cases = [CLEAN_OKX_ACCOUNT, *okx_account_cases()]
    permission_rows = {case: okx_perm_expected(case) for case in permission_cases}
    account_rows = {case: okx_account_expected(case) for case in account_cases}
    crossed = [
        *itertools.product(permission_cases, covering(account_cases, account_rows)),
        *itertools.product(covering(permission_cases, permission_rows), account_cases),
    ]
    for permission, account in crossed:
        expected = permission_rows[permission] | account_rows[account]
        judged = judge_okx_case(permission, account)
        assert rows(judged) == expected, (permission, account)
        assert judged.verdict is verdict_of(expected)


def test_m2_5_okx_withdraw_is_a_token_never_a_substring() -> None:
    for perm in ("read_only,trade,withdrawx", "read_only,trade,no_withdraw", "trade,Withdraw"):
        judged = judge_okx(okx_facts(perm=perm), confirmed_read_trade_only=True)
        assert judged.withdraw is False
        assert not judged.funds_access
        assert judged.verdict is FAIL
        assert any(f.reason is KeyReason.PERMISSION_UNKNOWN for f in judged.reasons)
    judged = judge_okx(okx_facts(perm="read_only,withdraw,trade"), confirmed_read_trade_only=True)
    assert judged.withdraw is True
    assert judged.funds_access


@pytest.mark.parametrize("confirmed", CONFIRMED)
def test_h_fv4_okx_transfer_loan_and_earn_fail_even_when_he_confirmed(confirmed: bool) -> None:
    """MV AMENDMENT FV, H-FV4: OKX turned Transfer, Loan and Earn on by itself for every key that
    had Trade; a token that is there FAILs whatever he confirmed (Transfer is a FUNDS FAIL)."""
    transfer = judge_okx(
        okx_facts(perm="read_only,trade,transfer"), confirmed_read_trade_only=confirmed
    )
    assert transfer.verdict is FAIL
    assert transfer.transfer is True
    assert transfer.funds_access
    assert (KeyReason.TRANSFER_ENABLED, FAIL, FUNDS, "perm.transfer") in rows(transfer)
    for token in ("loan", "earn"):
        judged = judge_okx(
            okx_facts(perm=f"read_only,trade,{token}"), confirmed_read_trade_only=confirmed
        )
        assert judged.verdict is FAIL, token
        assert not judged.funds_access
        assert (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, f"perm.{token}") in rows(judged)
        assert judged.other_groups == (token,)


def test_h_fv4_an_absent_okx_token_proves_nothing_without_his_confirmation() -> None:
    """U-OKX-1: whether ``perm`` reports the new permissions is UNVERIFIED, so without his
    confirmation a Read and Trade key is UNKNOWN (never PASS), and its transfer right unknown."""
    unconfirmed = judge_okx(okx_facts(), confirmed_read_trade_only=False)
    assert unconfirmed.verdict is UNKNOWN
    assert unconfirmed.transfer is None
    assert rows(unconfirmed) == {
        (KeyReason.NOT_REPORTED, UNKNOWN, FUNDS, "perm.transfer"),
        (KeyReason.NOT_REPORTED, UNKNOWN, KEY, "perm.loan"),
        (KeyReason.NOT_REPORTED, UNKNOWN, KEY, "perm.earn"),
    }
    confirmed = judge_okx(okx_facts(), confirmed_read_trade_only=True)
    assert confirmed.verdict is PASS
    assert confirmed.transfer is False
    with pytest.raises(TypeError, match="True or False"):
        judge_okx(okx_facts(), confirmed_read_trade_only="no")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="True or False"):
        judge_okx(okx_facts(), confirmed_read_trade_only=1)  # type: ignore[arg-type]


@pytest.mark.parametrize("odd", ["Transfer", "transfers", "fund_transfer", "TRANSFER"])
def test_u_okx_1_an_unknown_okx_token_voids_his_confirmation(odd: str) -> None:
    """U-OKX-1: the new tokens' spellings are UNVERIFIED, so a token this code does not know may
    be the transfer permission itself. His confirmation then says nothing: ``transfer`` is not
    known (a FUNDS NOT_REPORTED beside the KEY FAIL of the unknown token), never "cannot
    transfer"."""
    judged = judge_okx(okx_facts(perm=f"read_only,trade,{odd}"), confirmed_read_trade_only=True)
    assert judged.verdict is FAIL
    assert judged.transfer is None
    assert not judged.funds_access
    assert rows(judged) == {
        (KeyReason.PERMISSION_UNKNOWN, FAIL, KEY, f"perm.{odd}"),
        (KeyReason.NOT_REPORTED, UNKNOWN, FUNDS, "perm.transfer"),
        (KeyReason.NOT_REPORTED, UNKNOWN, KEY, "perm.loan"),
        (KeyReason.NOT_REPORTED, UNKNOWN, KEY, "perm.earn"),
    }
    assert judged.other_groups == (odd,)


def test_the_okx_report_flag_stays_off_until_its_evidence_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plan law 13: the capability flag defaults to the conservative branch; with the evidence of
    U-OKX-1 an absent token would mean "off" without his confirmation, and a token still FAILs."""
    assert venue_keys.OKX_PERM_REPORTS_NEW_PERMISSIONS is False
    monkeypatch.setattr(venue_keys, "OKX_PERM_REPORTS_NEW_PERMISSIONS", True)
    judged = judge_okx(okx_facts(), confirmed_read_trade_only=False)
    assert judged.verdict is PASS
    assert judged.transfer is False
    loan = judge_okx(okx_facts(perm="read_only,trade,loan"), confirmed_read_trade_only=False)
    assert rows(loan) == {(KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, "perm.loan")}
    # with the spellings proved, an unknown token is not one of the three: it FAILs alone
    odd = judge_okx(okx_facts(perm="read_only,trade,Transfer"), confirmed_read_trade_only=False)
    assert odd.transfer is False
    assert rows(odd) == {(KeyReason.PERMISSION_UNKNOWN, FAIL, KEY, "perm.Transfer")}


def test_a_clean_okx_key_passes_and_a_fresh_account_only_warns() -> None:
    assert judge_okx(okx_facts(), confirmed_read_trade_only=True).verdict is PASS
    fresh = judge_okx(
        okx_facts(pos_mode="long_short_mode", ct_iso_mode="autonomy"),
        confirmed_read_trade_only=True,
    )
    assert fresh.verdict is WARN
    assert {f.reason for f in fresh.findings_of(SETUP)} == {
        KeyReason.POSITION_MODE_SETUP,
        KeyReason.MARGIN_MODE_SETUP,
    }


def test_m2_6_unknown_never_passes_on_any_venue() -> None:
    nothing_okx = OkxConfigFacts(
        perm=None,
        acct_lv=None,
        pos_mode=None,
        ct_iso_mode=None,
        account_type=None,
        role_type=None,
        ip=None,
    )
    nothing_bybit = BybitKeyFacts(
        read_only=None,
        permissions=None,
        ips=None,
        is_fix_api=None,
        uta=None,
        expired_at_ms=None,
        deadline_day=None,
        as_of_ms=AS_OF,
    )
    for judged in (
        judge_okx(nothing_okx, confirmed_read_trade_only=True),
        judge_bybit(nothing_bybit),
        judge_binance(None, FULL),
        judge_binance(ApiRestrictions(), SEPARATE),
    ):
        assert judged.verdict is UNKNOWN
        assert all(f.verdict in {UNKNOWN, WARN} for f in judged.reasons)
    for judged in (
        judge_okx(okx_facts(perm=None), confirmed_read_trade_only=True),
        judge_okx(okx_facts(ip=None), confirmed_read_trade_only=True),
        judge_bybit(bybit_facts(read_only=None)),
        judge_bybit(bybit_facts(permissions=None)),
    ):
        assert judged.verdict is UNKNOWN


# --- account modes --------------------------------------------------------------------------------

UNIFIED: Final = (5, 6, 1, 3, None)
MARGINS: Final = ("ISOLATED_MARGIN", "REGULAR_MARGIN", "PORTFOLIO_MARGIN", "OTHER", None)
INDICES: Final = ((), (0,), (0, 0), (1, 2), (0, 1), (2,), (3,), (0, 3), None)


def bybit_one_way(indices: tuple[int, ...] | None) -> bool | None:
    """One-way only when every row says 0; hedge when any row says 1 or 2; else unknown."""
    if not indices:
        return None
    if set(indices) & {1, 2}:
        return False
    return True if set(indices) == {0} else None


def test_the_bybit_mode_truth_table() -> None:
    for status, margin, indices, locked in itertools.product(UNIFIED, MARGINS, INDICES, TRI):
        check = bybit_account_modes(
            BybitAccountFacts(
                unified_margin_status=status, margin_mode=margin, position_indices=indices
            ),
            trading_locked=locked,
        )
        one_way = bybit_one_way(indices)
        single: bool | None
        if (status is not None and status not in {5, 6}) or margin in {
            "REGULAR_MARGIN",
            "PORTFOLIO_MARGIN",
        }:
            single = False
        elif status is None or margin != "ISOLATED_MARGIN":
            single = None
        else:
            single = True
        setup = []
        if one_way is not True:
            setup.append(ModeSetting.ONE_WAY_POSITIONS)
        if margin != "ISOLATED_MARGIN":
            setup.append(ModeSetting.ISOLATED_MARGIN)
        assert check == AccountModeCheck(
            venue=VenueId.BYBIT,
            modes=AccountModes(one_way=one_way, single_asset_ok=single, trading_locked=locked),
            setup=tuple(setup),
        ), (status, margin, indices, locked)


def test_the_okx_mode_truth_table() -> None:
    for level, pos, iso, locked in itertools.product(
        ("1", "2", "3", "4", "9", None), ("net_mode", "long_short_mode", "x", None), ISO_MODES, TRI
    ):
        check = okx_account_modes(
            okx_facts(acct_lv=level, pos_mode=pos, ct_iso_mode=iso), trading_locked=locked
        )
        one_way = {"net_mode": True, "long_short_mode": False}.get(pos or "")
        single = {"1": False, "2": True, "3": False, "4": False}.get(level or "")
        setup = []
        if pos != "net_mode":
            setup.append(ModeSetting.ONE_WAY_POSITIONS)
        if iso != "automatic":
            setup.append(ModeSetting.AUTOMATIC_ISOLATED_TRANSFERS)
        assert check == AccountModeCheck(
            venue=VenueId.OKX,
            modes=AccountModes(one_way=one_way, single_asset_ok=single, trading_locked=locked),
            setup=tuple(setup),
        ), (level, pos, iso, locked)


def test_a_mode_check_lists_a_setup_item_once() -> None:
    modes = AccountModes(one_way=True, single_asset_ok=True, trading_locked=False)
    with pytest.raises(ValueError, match="repeats"):
        AccountModeCheck(
            venue=VenueId.OKX,
            modes=modes,
            setup=(ModeSetting.ONE_WAY_POSITIONS, ModeSetting.ONE_WAY_POSITIONS),
        )
