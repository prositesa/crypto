"""Key-permission and account-mode verdicts (multi-venue plan .cache/mv-design/PLAN.md, task MV2).

``judge_binance`` (trader_domain.binance_keys) wraps the Binance key model and must agree with the
preflight's own key checks; ``judge_bybit`` and ``judge_okx`` (trader_domain.venue_keys) follow the
plan's rows for Bybit ``query-api`` and OKX ``account/config``. Every judge is compared with an
oracle written out here, over EVERY combination of its flags (the Binance table whole; the Bybit and
OKX tables over their permission flags and over their account and binding flags, joined by a
property over the full product: the verdict is the worst finding, so the two halves compose). UNKNOWN
is never PASS anywhere.
"""

import itertools
from collections.abc import Iterator
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from trader.sys.preflight.checks import (
    check_key_futures_permission,
    check_key_model,
    check_key_other_trading_permissions,
    check_key_trading_scope,
    check_key_transfer_flags,
)
from trader.sys.preflight.facts import ExchangeFacts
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
    assert worst_verdict([]) is KeyVerdict.PASS
    assert worst_verdict([WARN, UNKNOWN]) is UNKNOWN
    assert worst_verdict([UNKNOWN, FAIL, WARN]) is FAIL
    assert worst_verdict([WARN, KeyVerdict.PASS]) is WARN


def test_every_reason_has_its_scopes_and_verdicts() -> None:
    rules = venue_keys._REASON_RULES
    assert set(rules) == set(KeyReason)
    assert rules[KeyReason.WITHDRAW_ENABLED].scopes == {FUNDS}
    assert rules[KeyReason.WITHDRAW_ENABLED].verdicts == {FAIL}
    assert rules[KeyReason.TRANSFER_ENABLED].verdicts == {FAIL}
    assert rules[KeyReason.NOT_REPORTED].verdicts == {UNKNOWN}
    assert rules[KeyReason.NOT_REPORTED].scopes == set(FindingScope)
    assert all(rule.verdicts and rule.scopes for rule in rules.values())
    assert KeyVerdict.PASS not in set().union(*(rule.verdicts for rule in rules.values()))
    setup = {reason for reason, rule in rules.items() if rule.scopes == {SETUP}}
    assert setup == {KeyReason.POSITION_MODE_SETUP, KeyReason.MARGIN_MODE_SETUP}
    assert all(rules[reason].verdicts == {WARN} for reason in setup)


@pytest.mark.parametrize(
    ("reason", "verdict", "scope"),
    [
        (KeyReason.WITHDRAW_ENABLED, WARN, FUNDS),
        (KeyReason.WITHDRAW_ENABLED, FAIL, KEY),
        (KeyReason.NOT_REPORTED, KeyVerdict.PASS, KEY),
        (KeyReason.IP_NOT_BOUND, FAIL, KEY),
        (KeyReason.POSITION_MODE_SETUP, FAIL, SETUP),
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
        "verdict": KeyVerdict.PASS,
        "reasons": (),
    }
    fields.update(changes)
    return KeyPermissions(**fields)  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["trade", "withdraw", "transfer"])
def test_unknown_is_never_pass(field: str) -> None:
    assert permissions().verdict is KeyVerdict.PASS
    with pytest.raises(ValueError, match="UNKNOWN is never PASS"):
        permissions(**{field: None})


def test_permissions_refuse_a_verdict_that_is_not_the_worst_finding() -> None:
    warn = finding(KeyReason.IP_NOT_BOUND, WARN, KEY, "ip")
    with pytest.raises(ValueError, match="worst"):
        permissions(reasons=(warn,))
    with pytest.raises(ValueError, match="repeats"):
        permissions(verdict=WARN, reasons=(warn, warn))
    with pytest.raises(ValueError, match="FUNDS FAIL"):
        permissions(withdraw=True, verdict=WARN, reasons=(warn,))
    held = permissions(verdict=WARN, reasons=(warn,))
    assert not held.funds_access
    assert held.findings_of(KEY) == (warn,)


def test_a_long_subject_is_cut_not_refused() -> None:
    made = finding(KeyReason.PERMISSION_UNKNOWN, FAIL, KEY, "x" * 500)
    assert made.subject == "x" * SUBJECT_MAX_CHARS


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
FULL: Final = ExchangeKeyModel.SINGLE_KEY_FULL_TRADING
FUTURES_ONLY: Final = ExchangeKeyModel.SINGLE_KEY_FUTURES
SEPARATE: Final = ExchangeKeyModel.SEPARATE_READ_TRADE


def binance_expected(values: dict[str, bool | None], model: ExchangeKeyModel) -> set[Row]:
    """The Binance table, written out from SECURITY SC-D03 and the answer of 2026-10-10."""
    full = model is FULL
    out: set[Row] = set()

    def unsaid(field: str, scope: FindingScope) -> None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, scope, NAME[field]))

    for field, scope, reason in (
        ("enable_withdrawals", FUNDS, KeyReason.WITHDRAW_ENABLED),
        ("enable_internal_transfer", FUNDS, KeyReason.TRANSFER_ENABLED),
        ("enable_portfolio_margin_trading", KEY, KeyReason.PERMISSION_NOT_ALLOWED),
    ):
        if values[field] is None:
            unsaid(field, scope)
        elif values[field]:
            out.add((reason, FAIL, scope, NAME[field]))
    universal = values["permits_universal_transfer"]
    if universal is None:
        unsaid("permits_universal_transfer", FUNDS)
    elif universal:
        out.add(
            (KeyReason.PERMISSION_HELD, WARN, KEY, NAME["permits_universal_transfer"])
            if full
            else (KeyReason.TRANSFER_ENABLED, FAIL, FUNDS, NAME["permits_universal_transfer"])
        )
    for field in ("enable_spot_and_margin_trading", "enable_margin"):
        if values[field] is None:
            unsaid(field, KEY)
        elif values[field]:
            out.add(
                (KeyReason.PERMISSION_HELD, WARN, KEY, NAME[field])
                if full
                else (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, NAME[field])
            )
    futures = values["enable_futures"]
    if futures is None:
        unsaid("enable_futures", KEY)
    elif model is SEPARATE and futures:
        out.add((KeyReason.READ_KEY_CAN_TRADE, FAIL, KEY, NAME["enable_futures"]))
    elif model is not SEPARATE and not futures:
        out.add((KeyReason.TRADE_NOT_ENABLED, WARN, KEY, NAME["enable_futures"]))
    elif full and futures:
        out.add((KeyReason.PERMISSION_HELD, WARN, KEY, NAME["enable_futures"]))
    for field in ("enable_vanilla_options", "enable_fix_api_trade"):
        if values[field]:
            out.add(
                (KeyReason.PERMISSION_UNDECIDED, WARN, KEY, NAME[field])
                if full
                else (KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, NAME[field])
            )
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
        judged = judge_binance(ApiRestrictions(**values, ip_restrict=True), model)  # type: ignore[arg-type]
        expected = binance_expected(values, model)
        assert rows(judged) == expected, values
        assert judged.verdict is verdict_of(expected)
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


OTHER_FIELDS: Final = (
    "enable_spot_and_margin_trading",
    "enable_margin",
    "enable_portfolio_margin_trading",
    "enable_vanilla_options",
    "enable_fix_api_trade",
)


def preflight_verdict(restrictions: ApiRestrictions | None, model: ExchangeKeyModel) -> str:
    facts = ExchangeFacts(
        offset=None,
        account=None,
        balances=None,
        positions=None,
        working_orders=None,
        account_config=None,
        symbol_configs=None,
        restrictions=restrictions,
        margin_scope=(),
    )
    checks = [
        check(facts, model)
        for check in (
            check_key_transfer_flags,
            check_key_trading_scope,
            check_key_futures_permission,
            check_key_other_trading_permissions,
        )
    ]
    ip = None if restrictions is None else restrictions.ip_restrict
    model_check = check_key_model(model, ip_restrict=ip)
    statuses = [c.status.value for c in [*checks, *([model_check] if model_check else [])]]
    return worst_verdict(KeyVerdict(status) for status in statuses).value


@settings(max_examples=400, deadline=None)
@given(
    values=st.fixed_dictionaries({field: st.sampled_from(TRI) for field, _ in BINANCE_FIELDS}),
    model=st.sampled_from(list(ExchangeKeyModel)),
    ip=st.sampled_from(TRI),
)
def test_the_binance_verdict_is_the_preflights(
    values: dict[str, bool | None], model: ExchangeKeyModel, ip: bool | None
) -> None:
    restrictions = ApiRestrictions(**values, ip_restrict=ip)  # type: ignore[arg-type]
    judged = judge_binance(restrictions, model)
    assert judged.verdict.value == preflight_verdict(restrictions, model)
    assert judged.ip_bound is ip


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
def test_the_binance_corner_rows_are_the_preflights(model: ExchangeKeyModel) -> None:
    corners: list[dict[str, bool | None]] = []
    for base in (True, False, None):
        for field, _ in BINANCE_FIELDS:
            for value in TRI:
                row: dict[str, bool | None] = {f: base for f, _ in BINANCE_FIELDS}
                row[field] = value
                corners.append(row)
    for values in corners:
        restrictions = ApiRestrictions(**values)  # type: ignore[arg-type]
        assert judge_binance(restrictions, model).verdict.value == preflight_verdict(
            restrictions, model
        )


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
def test_no_binance_answer_is_unknown(model: ExchangeKeyModel) -> None:
    judged = judge_binance(None, model)
    assert judged.verdict is UNKNOWN
    assert (judged.trade, judged.withdraw, judged.transfer, judged.read_only) == (None,) * 4
    assert (KeyReason.NOT_REPORTED, UNKNOWN, KEY, RESTRICTIONS_READ) in rows(judged)
    assert judged.verdict.value == preflight_verdict(None, model)


def test_the_default_binance_key_is_a_warn_at_best() -> None:
    clean = dict.fromkeys((field for field, _ in BINANCE_FIELDS), False)
    clean["enable_futures"] = True
    judged = judge_binance(ApiRestrictions(**clean), FULL)  # type: ignore[arg-type]
    assert judged.verdict is WARN
    strict = judge_binance(ApiRestrictions(**clean), FUTURES_ONLY)  # type: ignore[arg-type]
    assert strict.verdict is WARN  # the single-key statement nothing silences
    withdraw = dict(clean, enable_withdrawals=True)
    judged = judge_binance(ApiRestrictions(**withdraw), FULL)  # type: ignore[arg-type]
    assert judged.verdict is FAIL
    assert judged.funds_access


# --- Bybit -------------------------------------------------------------------------------------

AS_OF: Final = 1_792_099_620_000
TRADE_GROUPS: Final = {
    "none": (),
    "order only": (PermissionGroup(name="ContractTrade", granted=("Order",)),),
    "contract": (PermissionGroup(name="ContractTrade", granted=("Order", "Position")),),
    "contract plus": (
        PermissionGroup(name="ContractTrade", granted=("Order", "Position", "Other")),
    ),
    "derivatives": (PermissionGroup(name="Derivatives", granted=("DerivativesTrade",)),),
}
TRADING_GROUPS: Final = frozenset({"contract", "contract plus", "derivatives"})
WALLET: Final = ("Withdraw", "AccountTransfer", "SubMemberTransfer")
OTHER_GROUPS: Final = {
    "none": (),
    "spot": (PermissionGroup(name="Spot", granted=("SpotTrade",)),),
    "new group": (PermissionGroup(name="NewGroup", granted=("Thing",)),),
    "empty group": (PermissionGroup(name="Options", granted=()),),
}
EXPIRY: Final = {
    "none": (None, -1),
    "future": (AS_OF + DAY_MS * 30, 89),
    "deadline past": (None, 0),
    "expired": (AS_OF - 1, 5),
}
IPS: Final = {"none bound": (), "any": ("*",), "bound": ("84.8.101.215",), "unsaid": None}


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


def bybit_permission_expected(
    read_only: int | None, groups: str | None, wallet: tuple[str, ...], other: str
) -> set[Row]:
    out: set[Row] = set()
    if read_only not in {0, 1}:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "readOnly"))
    elif read_only == 1:
        out.add((KeyReason.READ_ONLY_KEY, FAIL, KEY, "readOnly"))
    if groups is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "permissions"))
        return out
    if groups not in TRADING_GROUPS:
        out.add(
            (
                KeyReason.TRADE_NOT_ENABLED,
                FAIL,
                KEY,
                "ContractTrade.Order+Position or Derivatives.DerivativesTrade",
            )
        )
    for name in wallet:
        reason = KeyReason.WITHDRAW_ENABLED if name == "Withdraw" else KeyReason.TRANSFER_ENABLED
        out.add((reason, FAIL, FUNDS, f"Wallet.{name}"))
    if other in {"spot", "new group"}:
        group = OTHER_GROUPS[other][0].name
        out.add((KeyReason.PERMISSION_NOT_ALLOWED, FAIL, KEY, group))
    return out


def bybit_groups(groups: str, wallet: tuple[str, ...], other: str) -> tuple[PermissionGroup, ...]:
    found = [*TRADE_GROUPS[groups], *OTHER_GROUPS[other]]
    if wallet:
        found.append(PermissionGroup(name="Wallet", granted=wallet))
    return tuple(found)


def wallets() -> list[tuple[str, ...]]:
    return [
        tuple(name for name, on in zip(WALLET, flags, strict=True) if on)
        for flags in itertools.product((True, False), repeat=3)
    ]


def test_the_bybit_permission_truth_table() -> None:
    for read_only in (0, 1, 2, None):
        cases: list[tuple[str | None, tuple[str, ...], str]] = [(None, (), "none")]
        cases += list(itertools.product(TRADE_GROUPS, wallets(), OTHER_GROUPS))
        for groups, wallet, other in cases:
            facts = bybit_facts(
                read_only=read_only,
                permissions=None if groups is None else bybit_groups(groups, wallet, other),
            )
            judged = judge_bybit(facts)
            expected = bybit_permission_expected(read_only, groups, wallet, other)
            assert rows(judged) == expected, (read_only, groups, wallet, other)
            assert judged.verdict is verdict_of(expected)
            known_read = read_only in {0, 1}
            assert judged.read_only is (read_only == 1 if known_read else None)
            if groups is None:
                assert (judged.trade, judged.withdraw, judged.transfer) == (None, None, None)
                continue
            assert judged.withdraw is ("Withdraw" in wallet)
            assert judged.transfer is any(name != "Withdraw" for name in wallet)
            if read_only == 1 or groups not in TRADING_GROUPS:
                assert judged.trade is False
            else:
                assert judged.trade is (True if read_only == 0 else None)
            assert judged.funds_access is bool(wallet)


def bybit_flag_expected(
    fix: bool | None, uta: int | None, ips: str, expiry: str
) -> tuple[set[Row], bool | None, int | None]:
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
    moments = [m for m in (expired_at, None if deadline < 0 else AS_OF + deadline * DAY_MS) if m]
    expires = min(moments, default=None)
    if expires is not None and expires <= AS_OF:
        out.add((KeyReason.KEY_EXPIRED, FAIL, KEY, "expiredAt"))
    return out, bound, expires


def test_the_bybit_account_and_binding_truth_table() -> None:
    for fix, uta, ips, expiry in itertools.product(TRI, (1, 0, 2, None), IPS, EXPIRY):
        expired_at, deadline = EXPIRY[expiry]
        judged = judge_bybit(
            bybit_facts(
                is_fix_api=fix,
                uta=uta,
                ips=IPS[ips],
                expired_at_ms=expired_at,
                deadline_day=deadline,
            )
        )
        expected, bound, expires = bybit_flag_expected(fix, uta, ips, expiry)
        assert rows(judged) == expected, (fix, uta, ips, expiry)
        assert judged.verdict is verdict_of(expected)
        assert (judged.ip_bound, judged.expires_at_ms) == (bound, expires)


@settings(max_examples=300, deadline=None)
@given(
    read_only=st.sampled_from((0, 1, 2, None)),
    groups=st.sampled_from(list(TRADE_GROUPS)),
    wallet=st.sampled_from(wallets()),
    other=st.sampled_from(list(OTHER_GROUPS)),
    fix=st.sampled_from(TRI),
    uta=st.sampled_from((1, 0, None)),
    ips=st.sampled_from(list(IPS)),
    expiry=st.sampled_from(list(EXPIRY)),
)
def test_the_bybit_halves_compose_over_the_full_product(
    read_only: int | None,
    groups: str,
    wallet: tuple[str, ...],
    other: str,
    fix: bool | None,
    uta: int | None,
    ips: str,
    expiry: str,
) -> None:
    expired_at, deadline = EXPIRY[expiry]
    judged = judge_bybit(
        bybit_facts(
            read_only=read_only,
            permissions=bybit_groups(groups, wallet, other),
            is_fix_api=fix,
            uta=uta,
            ips=IPS[ips],
            expired_at_ms=expired_at,
            deadline_day=deadline,
        )
    )
    expected = bybit_permission_expected(read_only, groups, wallet, other)
    expected |= bybit_flag_expected(fix, uta, ips, expiry)[0]
    assert rows(judged) == expected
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


def test_m2_7_a_read_only_bybit_key_never_trades() -> None:
    judged = judge_bybit(bybit_facts(read_only=1, permissions=bybit_groups("contract", (), "none")))
    assert judged.trade is False
    assert judged.read_only is True
    assert judged.verdict is FAIL
    assert (KeyReason.READ_ONLY_KEY, FAIL, KEY, "readOnly") in rows(judged)


def test_a_clean_bybit_key_passes_and_an_unbound_one_warns() -> None:
    assert judge_bybit(bybit_facts()).verdict is KeyVerdict.PASS
    assert judge_bybit(bybit_facts(permissions=TRADE_GROUPS["derivatives"])).verdict is (
        KeyVerdict.PASS
    )
    assert judge_bybit(bybit_facts(ips=("*",))).verdict is WARN


def test_bybit_permission_groups_must_not_repeat() -> None:
    with pytest.raises(ValueError, match="repeats"):
        bybit_facts(permissions=(*TRADE_GROUPS["contract"], *TRADE_GROUPS["contract"]))


# --- OKX ----------------------------------------------------------------------------------------

TOKENS: Final = ("read_only", "trade", "withdraw", "withdrawx")


def perms() -> list[str | None]:
    found: list[str | None] = [None, "", "trade,,read_only", " trade", "Trade", "no_withdraw"]
    for flags in itertools.product((True, False), repeat=len(TOKENS)):
        found.append(",".join(t for t, on in zip(TOKENS, flags, strict=True) if on))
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


def okx_perm_expected(perm: str | None, ip: str | None) -> set[Row]:
    out: set[Row] = set()
    if perm is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "perm"))
    else:
        tokens = perm.split(",")
        if "trade" not in tokens:
            out.add((KeyReason.TRADE_NOT_ENABLED, FAIL, KEY, "perm"))
        if "withdraw" in tokens:
            out.add((KeyReason.WITHDRAW_ENABLED, FAIL, FUNDS, "perm.withdraw"))
        for token in set(tokens) - {"read_only", "trade", "withdraw"}:
            out.add((KeyReason.PERMISSION_UNKNOWN, FAIL, KEY, f"perm.{token}"))
    if ip is None:
        out.add((KeyReason.NOT_REPORTED, UNKNOWN, KEY, "ip"))
    elif ip == "":
        out.add((KeyReason.IP_NOT_BOUND, WARN, KEY, "ip"))
    return out


def test_the_okx_permission_truth_table() -> None:
    for perm, ip in itertools.product(perms(), ("", "84.8.101.215,1.2.3.4", None)):
        judged = judge_okx(okx_facts(perm=perm, ip=ip))
        expected = okx_perm_expected(perm, ip)
        assert rows(judged) == expected, (perm, ip)
        assert judged.verdict is verdict_of(expected)
        tokens = None if perm is None else perm.split(",")
        assert judged.trade is (None if tokens is None else "trade" in tokens)
        assert judged.withdraw is (None if tokens is None else "withdraw" in tokens)
        assert judged.transfer is (None if tokens is None else False)
        assert judged.ip_bound is (None if ip is None else ip != "")
        assert judged.expires_at_ms is None


def okx_account_expected(
    level: str | None, pos: str | None, iso: str | None, kind: str | None, role: str | None
) -> set[Row]:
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


def test_the_okx_account_truth_table() -> None:
    for level, pos, iso, kind, role in itertools.product(
        LEVELS, POS_MODES, ISO_MODES, KINDS, ROLES
    ):
        judged = judge_okx(
            okx_facts(
                acct_lv=level, pos_mode=pos, ct_iso_mode=iso, account_type=kind, role_type=role
            )
        )
        expected = okx_account_expected(level, pos, iso, kind, role)
        assert rows(judged) == expected, (level, pos, iso, kind, role)
        assert judged.verdict is verdict_of(expected)


@settings(max_examples=300, deadline=None)
@given(
    perm=st.sampled_from(perms()),
    ip=st.sampled_from(("", "1.2.3.4", None)),
    level=st.sampled_from(LEVELS),
    pos=st.sampled_from(POS_MODES),
    iso=st.sampled_from(ISO_MODES),
    kind=st.sampled_from(KINDS),
    role=st.sampled_from(ROLES),
)
def test_the_okx_halves_compose_over_the_full_product(
    perm: str | None,
    ip: str | None,
    level: str | None,
    pos: str | None,
    iso: str | None,
    kind: str | None,
    role: str | None,
) -> None:
    judged = judge_okx(
        OkxConfigFacts(
            perm=perm,
            acct_lv=level,
            pos_mode=pos,
            ct_iso_mode=iso,
            account_type=kind,
            role_type=role,
            ip=ip,
        )
    )
    expected = okx_perm_expected(perm, ip) | okx_account_expected(level, pos, iso, kind, role)
    assert rows(judged) == expected
    assert judged.verdict is verdict_of(expected)


def test_m2_5_okx_withdraw_is_a_token_never_a_substring() -> None:
    for perm in ("read_only,trade,withdrawx", "read_only,trade,no_withdraw", "trade,Withdraw"):
        judged = judge_okx(okx_facts(perm=perm))
        assert judged.withdraw is False
        assert not judged.funds_access
        assert judged.verdict is FAIL
        assert any(f.reason is KeyReason.PERMISSION_UNKNOWN for f in judged.reasons)
    judged = judge_okx(okx_facts(perm="read_only,withdraw,trade"))
    assert judged.withdraw is True
    assert judged.funds_access


def test_a_clean_okx_key_passes_and_a_fresh_account_only_warns() -> None:
    assert judge_okx(okx_facts()).verdict is KeyVerdict.PASS
    fresh = judge_okx(okx_facts(pos_mode="long_short_mode", ct_iso_mode="autonomy"))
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
        judge_okx(nothing_okx),
        judge_bybit(nothing_bybit),
        judge_binance(None, FULL),
        judge_binance(ApiRestrictions(), SEPARATE),
    ):
        assert judged.verdict is UNKNOWN
        assert all(f.verdict is UNKNOWN or f.verdict is WARN for f in judged.reasons)
    only_trade_unknown = judge_okx(okx_facts(perm=None))
    assert only_trade_unknown.verdict is UNKNOWN


# --- account modes --------------------------------------------------------------------------------

UNIFIED: Final = (5, 6, 1, 3, None)
MARGINS: Final = ("ISOLATED_MARGIN", "REGULAR_MARGIN", "PORTFOLIO_MARGIN", "OTHER", None)
INDICES: Final = ((), (0,), (0, 0), (1, 2), (0, 1), (3,), None)


def test_the_bybit_mode_truth_table() -> None:
    for status, margin, indices, locked in itertools.product(UNIFIED, MARGINS, INDICES, TRI):
        check = bybit_account_modes(
            BybitAccountFacts(
                unified_margin_status=status, margin_mode=margin, position_indices=indices
            ),
            trading_locked=locked,
        )
        if not indices or any(i not in {0, 1, 2} for i in indices) and 1 not in indices:
            one_way = None
        elif any(i in {1, 2} for i in indices):
            one_way = False
        else:
            one_way = True
        if status is not None and status not in {5, 6}:
            single: bool | None = False
        elif margin in {"REGULAR_MARGIN", "PORTFOLIO_MARGIN"}:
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
