"""The closed set of reason codes (Phase 4 plan, task R2): tests C1 to C10.

``RiskCode`` is pinned here, value by value, in catalogue order (C2, C3): a code that is removed,
renamed, re-spelled or moved fails, and a new one must be appended to the pin. The GLOSSARY 2.12
text is read and compared with the code in both directions (C6 to C8): every member is documented
with its kind, every Phase 4 line of the GLOSSARY is a member, and every RISK code the GLOSSARY
lists is either a member or named as not given by the Phase 4 engine.
"""

import re
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.market_quality import NoTradeCode
from trader_domain.risk_codes import (
    CODE_KINDS,
    CodeDomain,
    CodeKind,
    RiskCode,
    catalogue_order,
    code_kind,
)

PINNED: Final = (
    "NTC.STALE_MARKET_DATA",
    "NTC.INVALID_PRICE",
    "NTC.MISSING_ORDER_BOOK",
    "NTC.ABNORMAL_LATENCY",
    "NTC.EXCHANGE_INCONSISTENT",
    "NTC.EXCHANGE_DEGRADED",
    "NTC.NETWORK_DOWN",
    "NTC.RECONCILIATION_PENDING",
    "NTC.RECONCILIATION_FAILED",
    "NTC.UNKNOWN_POSITION_STATE",
    "NTC.SYMBOL_REDUCE_ONLY",
    "NTC.CLOCK_SKEW",
    "NTC.DB_CORRUPTION",
    "NTC.AUDIT_UNWRITABLE",
    "NTC.WITHDRAWAL_PERMISSION_DETECTED",
    "NTC.AI_UNAVAILABLE",
    "NTC.MALFORMED_AI_RESPONSE",
    "NTC.LIVE_NOT_AUTHORIZED",
    "RISK.LIMIT_LEVERAGE",
    "RISK.LIMIT_POSITION_NOTIONAL",
    "RISK.LIMIT_ACCOUNT_EXPOSURE",
    "RISK.LIMIT_RISK_PER_TRADE",
    "RISK.LIMIT_DAILY_LOSS",
    "RISK.LIMIT_DRAWDOWN",
    "RISK.LIMIT_OPEN_POSITIONS",
    "RISK.LIMIT_CORRELATION",
    "RISK.LIMIT_LIQUIDATION_BUFFER",
    "RISK.LIMIT_OPEN_RISK",
    "RISK.LIMIT_STAGE_ALLOCATION",
    "RISK.INSUFFICIENT_MARGIN",
    "RISK.POSITION_CONFLICT",
    "RISK.STOP_ALREADY_CROSSED",
    "RISK.NO_STOP",
    "RISK.STOP_WRONG_SIDE",
    "RISK.STOP_BEYOND_LIQUIDATION",
    "RISK.REDUCE_ONLY_REQUIRED",
    "RISK.SYMBOL_NOT_ACTIVE",
    "RISK.SIZE_BELOW_MINIMUM",
    "RISK.SIZE_CLIPPED",
    "RISK.INV_NO_MARTINGALE",
    "RISK.INV_LOSS_CHASING",
    "RISK.DUPLICATE_INTENT",
    "RISK.STALE_INTENT",
    "RISK.CALC_FAILURE",
    "RISK.LIMIT_CVAR",
    "RISK.LIMIT_STRESS_LOSS",
    "RISK.LIMIT_FAMILY",
    "RISK.LIMIT_SECTOR",
    "RISK.LIMIT_UNDERLYING",
    "RISK.LIMIT_MARGIN_BUDGET",
    "RISK.LIMIT_LOSS_VELOCITY",
    "RISK.LIMIT_CONSECUTIVE_LOSSES",
    "RISK.STOP_TOO_TIGHT",
    "RISK.STATS_UNAVAILABLE",
    "RISK.KELLY_NO_EDGE",
    "RISK.KILL_SWITCH_ACTIVE",
    "RISK.DELIVERY_TOO_CLOSE",
    "RISK.SESSION_CLOSED",
    "RISK.FAMILY_NOT_ALLOWED",
    "RISK.ACCOUNT_MODE_UNSUPPORTED",
    "RISK.STATE_NOT_RESTORED",
    "RISK.PRICE_OUT_OF_BAND",
    "RISK.TAKE_PROFIT_WRONG_SIDE",
    "RISK.LIQUIDITY_UNKNOWN",
    "RISK.VOLUME_TOO_LOW",
    "RISK.SPREAD_TOO_WIDE",
    "RISK.DEPTH_TOO_THIN",
    "RISK.LISTING_COOLDOWN",
    "RISK.NO_BRAIN_AUTHORITY",
    "MODE.STAGE_NOT_ELIGIBLE",
    "MODE.BOOK_DISABLED",
    "SYS.INTERNAL_FAULT",
    "SYS.CONFIG_INVALID",
    "SYS.CLASS_VIOLATION",
    "SYS.AUDIT_WRITE_FAILED",
    # multi-venue task MV1 (2026-10-16), appended after SYS whatever their domain
    "RISK.UNDERLYING_HELD_ON_OTHER_VENUE",
    "RISK.VENUE_NOT_ACTIVE",
    "RISK.VENUE_HALTED",
    "RISK.VENUE_MISMATCH",
    "RISK.INSTRUMENT_UNMAPPED",
    "RISK.ROUTE_NO_ELIGIBLE_VENUE",
    "RISK.ROUTE_DISLOCATED",
    "NTC.VENUE_STATE_UNKNOWN",
    # Phase 4 plan amendments 8 and 9 (2026-10-18).
    "NTC.GUARD_UNAVAILABLE",
    "NTC.GUARD_BLOCKED",
    "RISK.CEILING_HEADROOM",
    "RISK.LIMIT_COIN_COLLATERAL",
    # Kraken task KR1 (P4 amendment 10), appended without changing any earlier member.
    "RISK.SETTLEMENT_BASIS_EXTREME",
    "NTC.SETTLEMENT_FX_UNKNOWN",
    "NTC.SETTLEMENT_BASIS_TWO_LEG",
    "RISK.INSTRUMENT_DISLOCATED",
    "RISK.VENUE_POSITION_CAP",
    "RISK.SYMBOL_LOCKED_MANUAL",
    "RISK.STOP_LOOSENING_REFUSED",
    "NTC.MISSING_PROTECTION",
    "NTC.SYMBOL_FROZEN",
    "NTC.STOP_LIVE_ACTIVE",
    "NTC.EMERGENCY_ACTIVE",
    "NTC.EXCESSIVE_SLIPPAGE",
    "EXCH.REJECTED_FILTER",
    "EXCH.REJECTED_MARGIN",
    "EXCH.REJECTED_REDUCE_ONLY",
    "EXCH.REJECTED_OTHER",
    "EXCH.RETRYABLE_FAILURE",
    "EXCH.RATE_LIMITED",
    "EXCH.AUTH_OR_CLOCK",
    "EXCH.STATE_CONFLICT",
    "EXCH.INDETERMINATE",
    "EXCH.SYMBOL_RESTRICTED",
    "EXCH.ACCOUNT_RESTRICTED",
    "MODE.WIND_DOWN_REDUCE_ONLY",
    "EXCH.GATE_REFUSED",
    "NTC.GATE_DOWN",
    "NTC.SAFEBOX_KEY_MISSING",
    "NTC.GUARD_BACKSTOP",
    "NTC.RELAY_PATH",
    "RISK.FAST_POSITIONS_MAX",
    "RISK.FAST_DAILY_LOSS",
)
"""The catalogue as of task R2 (2026-10-15) and the multi-venue task MV1 (2026-10-16), with the
later appends (P4 amendments 8 to 10, Phase 5 E1, Phase 10 OP2).
Append-only: a later phase adds at the end."""
MV1_CODES: Final = PINNED[
    PINNED.index("RISK.UNDERLYING_HELD_ON_OTHER_VENUE") : PINNED.index("NTC.GUARD_UNAVAILABLE")
]

CODE_RE: Final = re.compile(r"^(RISK|NTC|MODE|SYS|EXCH)\.[A-Z][A-Z0-9_]*$")
GLOSSARY: Final = PROJECT_ROOT / "docs" / "GLOSSARY.md"
SECTION_START: Final = "### 2.12 Reason codes, tool statuses, outcome classes"
SECTION_END: Final = "### 2.13 Id formats"
NOT_GIVEN_START: Final = "Not given by the Phase 4 engine:"
NOT_GIVEN_END: Final = "The verdicts are"
_ROW_CODE: Final = re.compile(r"`([A-Z][A-Z0-9_]*)`(?: \(([^)]*)\))?")
_PHASE_4_ROW: Final = re.compile(r"^\| `(RISK\.[A-Z][A-Z0-9_]*)` \| ([^|]+) \|", re.MULTILINE)
_NTC: Final = re.compile(r"`(NTC\.[A-Z][A-Z0-9_]*)`")
_RISK: Final = re.compile(r"`(RISK\.[A-Z][A-Z0-9_]*)`")
_KIND_LETTER: Final = re.compile(r"\b([RCI])\b")
_MESSAGE_FORBIDDEN: Final = re.compile(r"[0-9{}%`$]")
MESSAGE_MAX_CHARS: Final = 100
REJECT: Final = frozenset({CodeKind.R})


def _section() -> str:
    text = GLOSSARY.read_text(encoding="utf-8")
    start = text.index(SECTION_START)
    return text[start : text.index(SECTION_END, start)]


def _row(domain: str) -> str:
    prefix = f"| `{domain}` |"
    return next(line for line in _section().splitlines() if line.startswith(prefix))


def _kinds(text: str) -> frozenset[CodeKind]:
    """``R/C`` -> {R, C}; ``R in LIVE, I in the other books`` -> {R, I}."""
    return frozenset(CodeKind(letter) for letter in _KIND_LETTER.findall(text))


def _row_codes(domain: str) -> dict[str, frozenset[CodeKind] | None]:
    """The codes of one "Other domains" row with the kind written before the first comma."""
    cells = _row(domain).split("|")[2]
    codes: dict[str, frozenset[CodeKind] | None] = {}
    for code, kind in _ROW_CODE.findall(cells):
        codes[f"{domain}.{code}"] = _kinds(kind.split(",", 1)[0]) if kind else None
    return codes


def _phase_4_rows() -> dict[str, frozenset[CodeKind]]:
    return {code: _kinds(kind) for code, kind in _PHASE_4_ROW.findall(_section())}


def _not_given() -> set[str]:
    section = _section()
    start = section.index(NOT_GIVEN_START)
    return set(_RISK.findall(section[start : section.index(NOT_GIVEN_END, start)]))


def _documented() -> set[str]:
    return {
        *_NTC.findall(_section()),
        *_row_codes("RISK"),
        *_row_codes("MODE"),
        *_row_codes("SYS"),
        *_row_codes("EXCH"),
        *_phase_4_rows(),
    }


# --- C1 to C5: the set itself --------------------------------------------------------------------


@pytest.mark.parametrize("code", list(RiskCode), ids=[code.value for code in RiskCode])
def test_c1_every_value_is_domain_dot_code(code: RiskCode) -> None:
    assert CODE_RE.fullmatch(code.value)
    assert code.domain is CodeDomain(code.value.split(".")[0])
    assert code.name == code.value.split(".", 1)[1]


def test_c2_the_catalogue_keeps_every_pinned_code_in_its_place() -> None:
    """Nothing is removed, renamed, re-spelled or moved (GLOSSARY 2.12: append-only)."""
    assert tuple(code.value for code in RiskCode)[: len(PINNED)] == PINNED


def test_c3_a_new_code_is_appended_and_pinned() -> None:
    assert len(RiskCode) == len(PINNED)
    assert len(set(PINNED)) == len(PINNED)


def test_c4_the_market_data_codes_take_their_values_from_no_trade_code() -> None:
    from_market = {code.value for code in NoTradeCode}
    assert {code.value for code in RiskCode if code.value in from_market} == from_market
    for code in NoTradeCode:
        assert RiskCode(code.value).name == code.name
        assert RiskCode[code.name].value == code.value


def test_c5_the_order_is_deterministic() -> None:
    every = list(RiskCode)
    assert [code.catalogue_index for code in every] == list(range(len(every)))
    shuffled = [*reversed(every), *every[::3], RiskCode.NO_STOP]
    assert catalogue_order(shuffled) == tuple(every)
    assert catalogue_order([RiskCode.SIZE_CLIPPED, RiskCode.LIMIT_LEVERAGE]) == (
        RiskCode.LIMIT_LEVERAGE,
        RiskCode.SIZE_CLIPPED,
    )
    assert catalogue_order([]) == ()


def test_c5_the_multi_venue_codes_follow_the_sys_codes_and_reject() -> None:
    """Multi-venue task MV1: eight codes appended after ``SYS.AUDIT_WRITE_FAILED`` (the NTC one
    too: the catalogue is never re-sorted), each a rejection; ``ACCOUNT_MODE_UNSUPPORTED``, which
    the plan lists as well, keeps its place of task R2."""
    values = [code.value for code in RiskCode]
    start = values.index("SYS.AUDIT_WRITE_FAILED") + 1
    assert tuple(values[start : start + len(MV1_CODES)]) == MV1_CODES
    for value in MV1_CODES:
        assert CODE_KINDS[RiskCode(value)] == REJECT, value
    assert values.index("RISK.ACCOUNT_MODE_UNSUPPORTED") < values.index("MODE.STAGE_NOT_ELIGIBLE")
    assert catalogue_order([RiskCode.VENUE_STATE_UNKNOWN, RiskCode.STALE_MARKET_DATA]) == (
        RiskCode.STALE_MARKET_DATA,
        RiskCode.VENUE_STATE_UNKNOWN,
    )


def test_c5_a_plain_string_is_not_a_reason_code() -> None:
    with pytest.raises(TypeError):
        catalogue_order(["RISK.NO_STOP"])  # type: ignore[list-item]


def test_guard_and_collateral_codes_append_with_their_required_kinds() -> None:
    start = tuple(RiskCode).index(RiskCode.GUARD_UNAVAILABLE)
    assert tuple(RiskCode)[start : start + 4] == (
        RiskCode.GUARD_UNAVAILABLE,
        RiskCode.GUARD_BLOCKED,
        RiskCode.CEILING_HEADROOM,
        RiskCode.LIMIT_COIN_COLLATERAL,
    )
    assert CODE_KINDS[RiskCode.GUARD_UNAVAILABLE] == REJECT
    assert CODE_KINDS[RiskCode.GUARD_BLOCKED] == REJECT
    for code in (RiskCode.CEILING_HEADROOM, RiskCode.LIMIT_COIN_COLLATERAL):
        assert CODE_KINDS[code] == frozenset({CodeKind.R, CodeKind.C})


def test_kr1_codes_append_with_their_required_kinds_and_keep_older_meanings() -> None:
    codes = tuple(RiskCode)
    start = codes.index(RiskCode.SETTLEMENT_BASIS_EXTREME)
    assert codes[start : start + 5] == (
        RiskCode.SETTLEMENT_BASIS_EXTREME,
        RiskCode.SETTLEMENT_FX_UNKNOWN,
        RiskCode.SETTLEMENT_BASIS_TWO_LEG,
        RiskCode.INSTRUMENT_DISLOCATED,
        RiskCode.VENUE_POSITION_CAP,
    )
    for code in codes[start : start + 4]:
        assert CODE_KINDS[code] == REJECT
    assert CODE_KINDS[RiskCode.VENUE_POSITION_CAP] == frozenset({CodeKind.R, CodeKind.C})
    assert CODE_KINDS[RiskCode.ACCOUNT_MODE_UNSUPPORTED] == REJECT


def test_e1_codes_append_after_kr1_without_reinterpreting_prior_catalogues() -> None:
    codes = tuple(RiskCode)
    start = codes.index(RiskCode.SYMBOL_LOCKED_MANUAL)
    expected = (
        "RISK.SYMBOL_LOCKED_MANUAL",
        "RISK.STOP_LOOSENING_REFUSED",
        "NTC.MISSING_PROTECTION",
        "NTC.SYMBOL_FROZEN",
        "NTC.STOP_LIVE_ACTIVE",
        "NTC.EMERGENCY_ACTIVE",
        "NTC.EXCESSIVE_SLIPPAGE",
        "EXCH.REJECTED_FILTER",
        "EXCH.REJECTED_MARGIN",
        "EXCH.REJECTED_REDUCE_ONLY",
        "EXCH.REJECTED_OTHER",
        "EXCH.RETRYABLE_FAILURE",
        "EXCH.RATE_LIMITED",
        "EXCH.AUTH_OR_CLOCK",
        "EXCH.STATE_CONFLICT",
        "EXCH.INDETERMINATE",
        "EXCH.SYMBOL_RESTRICTED",
        "EXCH.ACCOUNT_RESTRICTED",
        "MODE.WIND_DOWN_REDUCE_ONLY",
        "EXCH.GATE_REFUSED",
        "NTC.GATE_DOWN",
        "NTC.SAFEBOX_KEY_MISSING",
        "NTC.GUARD_BACKSTOP",
        "NTC.RELAY_PATH",
    )
    assert codes[start - 1] is RiskCode.VENUE_POSITION_CAP
    assert tuple(code.value for code in codes[start : start + len(expected)]) == expected
    for code in codes[start : start + len(expected)]:
        assert CODE_KINDS[code] == REJECT
    assert tuple(domain.value for domain in CodeDomain) == ("NTC", "RISK", "MODE", "SYS", "EXCH")


def test_op2_codes_append_after_e1_as_rejections_with_fixed_messages() -> None:
    """Phase 10 task OP2 item 4: two codes appended after the Phase 5 E1 codes, in the order of
    the plan, each a rejection; the older daily-loss and open-positions codes keep their kinds."""
    codes = tuple(RiskCode)
    start = codes.index(RiskCode.FAST_POSITIONS_MAX)
    assert codes[start - 1] is RiskCode.RELAY_PATH
    assert codes[start:] == (RiskCode.FAST_POSITIONS_MAX, RiskCode.FAST_DAILY_LOSS)
    for code in codes[start:]:
        assert CODE_KINDS[code] == REJECT
        assert code.domain is CodeDomain.RISK
    assert CODE_KINDS[RiskCode.LIMIT_DAILY_LOSS] == REJECT
    assert CODE_KINDS[RiskCode.LIMIT_OPEN_POSITIONS] == REJECT
    assert RiskCode.FAST_DAILY_LOSS.message != RiskCode.LIMIT_DAILY_LOSS.message


# --- C6 to C8: GLOSSARY 2.12 in both directions --------------------------------------------------


def test_c6_every_phase_4_line_of_the_glossary_is_a_code_with_its_kind() -> None:
    rows = _phase_4_rows()
    assert rows, "the Phase 4 table of GLOSSARY 2.12 was not found"
    for value, kinds in rows.items():
        assert value in {code.value for code in RiskCode}, value
        assert CODE_KINDS[RiskCode(value)] == kinds, value


def test_c6_the_phase_4_lines_are_exactly_the_risk_codes_the_older_row_lacks() -> None:
    older = set(_row_codes("RISK"))
    added = {code.value for code in RiskCode if code.domain is CodeDomain.RISK} - older
    assert set(_phase_4_rows()) == added
    assert not set(_phase_4_rows()) & older


def test_c7_every_code_is_documented_in_glossary_2_12() -> None:
    missing = [code.value for code in RiskCode if code.value not in _documented()]
    assert missing == []


def test_c7_every_glossary_risk_code_is_a_member_or_named_as_not_given() -> None:
    members = {code.value for code in RiskCode}
    not_given = _not_given()
    assert not_given, "the 'not given' sentence of GLOSSARY 2.12 was not found"
    assert not not_given & members
    assert set(_row_codes("RISK")) <= members | not_given
    assert not_given <= set(_row_codes("RISK"))


def test_c8_the_glossary_kind_of_every_older_risk_code_is_its_kind() -> None:
    for value, kinds in _row_codes("RISK").items():
        if value in _not_given():
            continue
        assert kinds is not None, value
        assert CODE_KINDS[RiskCode(value)] == kinds, value


def test_c8_no_trade_mode_and_sys_codes_reject() -> None:
    for code in RiskCode:
        if code.domain is not CodeDomain.RISK:
            assert CODE_KINDS[code] == REJECT, code


# --- C9 and C10: kinds by book, and messages -----------------------------------------------------


def test_c9_only_kelly_no_edge_depends_on_the_book() -> None:
    assert code_kind(RiskCode.KELLY_NO_EDGE, live=True) == REJECT
    assert code_kind(RiskCode.KELLY_NO_EDGE, live=False) == frozenset({CodeKind.I})
    assert CODE_KINDS[RiskCode.KELLY_NO_EDGE] == frozenset({CodeKind.R, CodeKind.I})
    for code in RiskCode:
        if code is not RiskCode.KELLY_NO_EDGE:
            assert code_kind(code, live=True) == code_kind(code, live=False) == CODE_KINDS[code]


def test_c9_the_information_codes_are_exactly_size_clipped_and_duplicate_intent() -> None:
    information = {code for code in RiskCode if CodeKind.I in CODE_KINDS[code]}
    assert information == {
        RiskCode.SIZE_CLIPPED,
        RiskCode.DUPLICATE_INTENT,
        RiskCode.KELLY_NO_EDGE,
    }
    assert all(CODE_KINDS[code] for code in RiskCode)


@pytest.mark.parametrize("code", list(RiskCode), ids=[code.value for code in RiskCode])
def test_c10_every_message_is_a_fixed_sentence_without_a_value(code: RiskCode) -> None:
    message = code.message
    assert message
    assert message.isascii()
    assert message.isprintable()
    assert message[0].isupper()
    assert message.endswith(".")
    assert len(message) <= MESSAGE_MAX_CHARS
    assert _MESSAGE_FORBIDDEN.search(message) is None, message
