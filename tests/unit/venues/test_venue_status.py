"""The venue card (multi-venue plan .cache/mv-design/PLAN.md section 4.6 and task MV3).

``card_state`` is compared with an oracle written out here over EVERY combination of its facts (the
fifteen machine states, the licence, his switch, the ``lva_``, the ``vau_`` bound, unbound or
absent, the venue latch, the aggregate and the global stop, and a notice that needs him): TRADING
appears only on the all-true row; NEEDS_YOU iff a reason needs him, with exactly one next action
(mutation M3-3: his switch ON while the card needs him gives TRADING); a card that is being built
never offers to connect (mutation M3-4). The Arabic and English goldens pin each card word, every
reason and every action. ``VENUE_LINKS`` is pinned to the three help pages read on 2026-10-23 (U-15)
and Kraken's fail-closed row (Kraken plan KC31); ``anchor_html`` renders only those, with
``rel="noopener noreferrer"``. The FV seam: his per-product switches ride on the card and change
nothing of it.
"""

import itertools
import re
from collections.abc import Iterator
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.venues.venue_state_support import BOUND, LVA, UNBOUND, facts, vau
from trader_domain import key_help_links, venue_status
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_inputs import VenueStateName
from trader_domain.venue_state import KEYED_STATES, VenueFacts, VenueState
from trader_domain.venue_status import (
    CARD_PRIORITY,
    LINKS_READ_ON,
    NOTICE_REASONS,
    VENUE_LINKS,
    CardReason,
    CardState,
    CardView,
    KeyAction,
    Language,
    NextAction,
    ProductLine,
    ReasonKind,
    VenueLink,
    Words,
    anchor_html,
    card_state,
    next_action_of,
    reason_kind,
    words_of,
)
from trader_domain.venues import VenueId

S: Final = VenueState
R: Final = CardReason
C: Final = CardState
AR: Final = Language.AR
EN: Final = Language.EN

DISPLAY_ORDER: Final = (
    R.VENUE_HALTED, R.FUNDS_ALERT_ELSEWHERE, R.PERMISSION_BLOCKED, R.ACCOUNT_CHANGED,
    R.KEY_REJECTED, R.ACCOUNT_MODE_BLOCKED, R.KEY_EXPIRING, R.NOT_BUILT_YET, R.NO_KEY,
    R.CONNECT_IN_PROGRESS, R.GLOBAL_STOP, R.AGGREGATE_STOP, R.SWITCHED_OFF, R.VENUE_LATCHED,
    R.READS_FAILING, R.DRILL_RUNNING, R.AWAITING_ACTIVATION, R.NO_LIVE_CONSENT,
    R.NO_VENUE_AUTHORIZATION,
)  # fmt: skip
STATE_REASON: Final[dict[VenueStateName, CardReason | None]] = {
    S.CODE_LOCKED: R.NOT_BUILT_YET,
    S.NOT_CONNECTED: R.NO_KEY,
    S.KEY_PENDING: R.CONNECT_IN_PROGRESS,
    S.CHECKING: R.CONNECT_IN_PROGRESS,
    S.READY: R.AWAITING_ACTIVATION,
    S.DRILL: R.DRILL_RUNNING,
    S.ACTIVE: None,
    S.PAUSED: R.SWITCHED_OFF,
    S.ENTRY_BLOCKED: R.VENUE_LATCHED,
    S.UNKNOWN: R.READS_FAILING,
    S.BLOCKED_MODE: R.ACCOUNT_MODE_BLOCKED,
    S.BLOCKED_PERMISSION: R.PERMISSION_BLOCKED,
    S.KEY_INVALID: R.KEY_REJECTED,
    S.HALTED: R.VENUE_HALTED,
    S.DISCONNECTED: R.NO_KEY,
}
HUMAN_REASONS: Final = DISPLAY_ORDER[:7]
ACTIONS: Final = {
    R.VENUE_HALTED: NextAction.RESUME_AFTER_REVIEW,
    R.FUNDS_ALERT_ELSEWHERE: NextAction.CONFIRM_OTHER_VENUES,
    R.PERMISSION_BLOCKED: NextAction.REPLACE_KEY,
    R.ACCOUNT_CHANGED: NextAction.APPROVE_ACCOUNT,
    R.KEY_REJECTED: NextAction.RENEW_KEY,
    R.ACCOUNT_MODE_BLOCKED: NextAction.FIX_ACCOUNT_MODE,
    R.KEY_EXPIRING: NextAction.RENEW_KEY,
}
NO_KEY_STORED: Final = {S.NOT_CONNECTED, S.DISCONNECTED, S.KEY_PENDING, S.CHECKING}
VAU_CHOICES: Final = {"bound": BOUND, "unbound": UNBOUND, "absent": None}


# --- the vocabulary and its texts -------------------------------------------------------------


def test_the_card_words_are_his_in_the_plans_priority() -> None:
    assert CARD_PRIORITY == (
        C.NEEDS_YOU, C.NOT_BUILT, C.NOT_CONNECTED, C.STOPPED, C.TRADING, C.CONNECTED,
    )  # fmt: skip
    assert {state: words_of(state).ar for state in CardState} == {
        C.NEEDS_YOU: "تحتاجك",
        C.NOT_BUILT: "قيد البناء",
        C.NOT_CONNECTED: "غير متصلة",
        C.STOPPED: "موقوفة",
        C.TRADING: "تتداول",
        C.CONNECTED: "متصلة",
    }
    assert {state: words_of(state).en for state in CardState} == {
        C.NEEDS_YOU: "Needs you",
        C.NOT_BUILT: "Being built",
        C.NOT_CONNECTED: "Not connected",
        C.STOPPED: "Stopped",
        C.TRADING: "Trading",
        C.CONNECTED: "Connected",
    }
    assert words_of(KeyAction.CONNECT) == Words("ربط", "Connect")
    assert words_of(KeyAction.RENEW) == Words("تجديد", "Renew")


def test_every_reason_has_its_kind_its_texts_and_an_action_exactly_when_it_needs_him() -> None:
    assert tuple(CardReason) == DISPLAY_ORDER
    kinds = {reason: reason_kind(reason) for reason in CardReason}
    assert [reason for reason in DISPLAY_ORDER if kinds[reason] is ReasonKind.HUMAN] == list(
        HUMAN_REASONS
    )
    assert {reason for reason in CardReason if kinds[reason] is ReasonKind.STOP} == {
        R.GLOBAL_STOP, R.AGGREGATE_STOP, R.SWITCHED_OFF, R.VENUE_LATCHED, R.READS_FAILING,
    }  # fmt: skip
    assert {reason: next_action_of(reason) for reason in HUMAN_REASONS} == ACTIONS
    assert all(next_action_of(reason) is None for reason in DISPLAY_ORDER[7:])
    arabic = re.compile("[؀-ۿ]")
    for item in (*CardState, *CardReason, *NextAction, *KeyAction):
        text = words_of(item)
        assert arabic.search(text.ar), item
        assert text.en.isascii(), item
    assert {R.FUNDS_ALERT_ELSEWHERE, R.ACCOUNT_CHANGED, R.KEY_EXPIRING} == NOTICE_REASONS


def test_the_texts_refuse_wrong_kinds() -> None:
    with pytest.raises(TypeError):
        words_of("NEEDS_YOU")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        reason_kind("NO_KEY")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        next_action_of("NO_KEY")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Words("a", "b").in_language("ar")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="both"):
        Words("", "x")
    assert Words("ع", "e").in_language(AR) == "ع"


# --- the pinned links (U-15) and Kraken's fail-closed row (KC31) ----------------------------


def test_the_links_are_the_help_pages_read_on_2026_10_23() -> None:
    assert LINKS_READ_ON == "2026-10-23"
    assert list(VENUE_LINKS) == list(VenueId)
    rows = {
        venue: None if link is None else (link.venue, link.url, link.title, link.updated)
        for venue, link in VENUE_LINKS.items()
    }
    assert rows == {
        VenueId.BINANCE: (
            VenueId.BINANCE,
            "https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072",
            "How to Create API Keys on Binance?",
            "2025-03-20",
        ),
        VenueId.BYBIT: (
            VenueId.BYBIT,
            "https://www.bybit.com/en/help-center/article/How-to-create-your-API-key",
            "How to Create Your API Key?",
            "2025-11-25",
        ),
        VenueId.OKX: (
            VenueId.OKX,
            "https://www.okx.com/help/api-faq",
            "OKX API FAQ",
            "2026-09-28",
        ),
        VenueId.KRAKEN: None,
    }
    assert venue_status.VENUE_LINKS is key_help_links.VENUE_LINKS


@pytest.mark.parametrize(
    "url",
    [
        "http://www.okx.com/help/api-faq",
        "https://",
        "https://www.okx.com/help/api faq",
        'https://www.okx.com/"><script>',
        "https://www.okx.com/help/\u0430pi",
        "https://www.okx.com/help/\u200b",
        "javascript:alert(1)",
    ],
)
def test_a_link_row_refuses_an_address_that_is_not_plain_https(url: str) -> None:
    with pytest.raises(ValueError, match="plain https"):
        VenueLink(VenueId.OKX, url, "OKX API FAQ", "2026-09-28")


def test_a_link_row_refuses_a_missing_title_or_date_and_wrong_types() -> None:
    with pytest.raises(ValueError, match="title"):
        VenueLink(VenueId.OKX, "https://www.okx.com/help/api-faq", " ", "2026-09-28")
    with pytest.raises(ValueError, match="date"):
        VenueLink(VenueId.OKX, "https://www.okx.com/help/api-faq", "OKX API FAQ", "")
    with pytest.raises(TypeError, match="venue"):
        VenueLink("OKX", "https://www.okx.com/help/api-faq", "t", "d")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="text"):
        VenueLink(VenueId.OKX, b"https://x", "t", "d")  # type: ignore[arg-type]


def test_the_anchor_is_the_pinned_address_with_no_opener_and_no_referrer() -> None:
    for venue in (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX):
        link = VENUE_LINKS[venue]
        assert link is not None
        assert anchor_html(venue) == (
            f'<a href="{link.url}" target="_blank" rel="noopener noreferrer">{link.url}</a>'
        )
    assert anchor_html(VenueId.KRAKEN) == ""
    okx = VENUE_LINKS[VenueId.OKX]
    for address in ("https://www.okx.com/help/api-faq", okx, "OKX"):
        with pytest.raises(TypeError, match="never by an address"):
            anchor_html(address)  # type: ignore[arg-type]


def test_kraken_is_being_built_and_offers_nothing_until_its_twin_task() -> None:
    """KC31: the fail-closed Kraken row refuses: "being built", no key button, no link."""
    kraken = vau(VenueId.KRAKEN)
    for state, built in itertools.product(VenueState, (True, False)):
        card = card_state(facts(venue=VenueId.KRAKEN, state=state, venue_authorization=kraken),
                          built=built)  # fmt: skip
        expected = C.NEEDS_YOU if STATE_REASON[state] in HUMAN_REASONS else C.NOT_BUILT
        assert card.state is expected, state
        assert R.NOT_BUILT_YET in card.reasons
        assert card.key_action is None
        assert card.link is None
    card = card_state(facts(venue=VenueId.KRAKEN, venue_authorization=kraken), built=True)
    assert card.state is C.NOT_BUILT
    assert card.reasons == (R.NOT_BUILT_YET,)


# --- the card over the whole truth table ------------------------------------------------------


def expected_reasons(
    state: VenueStateName, row: dict[str, object], *, built: bool, notices: tuple[CardReason, ...]
) -> tuple[CardReason, ...]:
    found = set(notices)
    if (reason := STATE_REASON[state]) is not None:
        found.add(reason)
    if not built:
        found.add(R.NOT_BUILT_YET)
    if state in KEYED_STATES:
        live = row["live_authorization"] is not None
        choice = row["vau"]
        found.update(
            reason
            for reason, applies in (
                (R.SWITCHED_OFF, not row["switch_on"]),
                (R.VENUE_LATCHED, row["venue_latched"]),
                (R.AGGREGATE_STOP, row["aggregate_stop"]),
                (R.GLOBAL_STOP, row["global_stop"]),
                (R.NO_LIVE_CONSENT, not live),
                (R.NO_VENUE_AUTHORIZATION, choice == "absent" or (live and choice != "bound")),
            )
            if applies
        )
    return tuple(reason for reason in DISPLAY_ORDER if reason in found)


def expected_card(reasons: tuple[CardReason, ...], all_true: bool) -> CardState:
    if any(reason in HUMAN_REASONS for reason in reasons):
        return C.NEEDS_YOU
    if R.NOT_BUILT_YET in reasons:
        return C.NOT_BUILT
    if R.NO_KEY in reasons or R.CONNECT_IN_PROGRESS in reasons:
        return C.NOT_CONNECTED
    stops = {R.GLOBAL_STOP, R.AGGREGATE_STOP, R.SWITCHED_OFF, R.VENUE_LATCHED, R.READS_FAILING}
    if stops & set(reasons):
        return C.STOPPED
    return C.TRADING if all_true else C.CONNECTED


def card_rows() -> Iterator[tuple[dict[str, object], bool, tuple[CardReason, ...]]]:
    flags = (True, False)
    for state, built, switch, live, choice, latched, aggregate, stop, notices in itertools.product(
        VenueState, flags, flags, flags, VAU_CHOICES, flags, flags, flags,
        ((), (R.FUNDS_ALERT_ELSEWHERE,), (R.KEY_EXPIRING, R.ACCOUNT_CHANGED)),
    ):  # fmt: skip
        row: dict[str, object] = {
            "state": state,
            "switch_on": switch,
            "live_authorization": LVA if live else None,
            "vau": choice,
            "venue_latched": latched,
            "aggregate_stop": aggregate,
            "global_stop": stop,
        }
        yield row, built, notices


def _facts_of(row: dict[str, object]) -> VenueFacts:
    fields = {key: value for key, value in row.items() if key != "vau"}
    return facts(**fields, venue_authorization=VAU_CHOICES[str(row["vau"])])


def test_the_card_follows_the_oracle_on_every_row() -> None:
    trading_rows = 0
    for row, built, notices in card_rows():
        state = row["state"]
        assert isinstance(state, VenueStateName)
        card = card_state(_facts_of(row), built=built, notices=notices)
        reasons = expected_reasons(state, row, built=built, notices=notices)
        all_true = (
            built
            and not notices
            and state is S.ACTIVE
            and row["switch_on"] is True
            and row["live_authorization"] is not None
            and row["vau"] == "bound"
            and not (row["venue_latched"] or row["aggregate_stop"] or row["global_stop"])
        )
        assert card.reasons == reasons, (row, built, notices)
        assert card.state is expected_card(reasons, all_true), (row, built, notices)
        trading_rows += card.state is C.TRADING
        human = [reason for reason in reasons if reason in HUMAN_REASONS]
        assert card.next_action is (ACTIONS[human[0]] if human else None)
        if not built:
            key_action = None
        elif state in {S.NOT_CONNECTED, S.DISCONNECTED, S.KEY_PENDING}:
            key_action = KeyAction.CONNECT
        elif state in KEYED_STATES:
            key_action = KeyAction.RENEW
        else:
            key_action = None
        assert card.key_action is key_action, (row, built)
        assert card.link is (None if key_action is None else VENUE_LINKS[VenueId.BYBIT])
        assert card.venue is VenueId.BYBIT
        assert card.products == ()
    assert trading_rows == 1


def test_trading_only_on_the_all_true_row_and_never_while_the_card_needs_him() -> None:
    """Mutation M3-3: his switch ON while the card needs him gives TRADING."""
    assert card_state(facts(), built=True).state is C.TRADING
    for notice in sorted(NOTICE_REASONS):
        card = card_state(facts(), built=True, notices=[notice])
        assert card.state is C.NEEDS_YOU
        assert card.next_action is ACTIONS[notice]
    for state in (S.HALTED, S.BLOCKED_PERMISSION, S.KEY_INVALID, S.BLOCKED_MODE):
        assert card_state(facts(state=state), built=True).state is C.NEEDS_YOU


def test_a_card_that_is_being_built_never_offers_to_connect() -> None:
    """Mutation M3-4: NOT_BUILT offers connect."""
    for state in VenueState:
        card = card_state(facts(state=state), built=False)
        assert card.key_action is None, state
        assert card.link is None, state
    card = card_state(facts(state=S.NOT_CONNECTED), built=False)
    assert card.state is C.NOT_BUILT
    card = card_state(facts(state=S.NOT_CONNECTED), built=True)
    assert (card.state, card.key_action) == (C.NOT_CONNECTED, KeyAction.CONNECT)
    assert card.link is VENUE_LINKS[VenueId.BYBIT]


def test_the_most_urgent_reason_names_the_one_action() -> None:
    card = card_state(
        facts(state=S.HALTED, switch_on=False, global_stop=True),
        built=True,
        notices=(R.KEY_EXPIRING, R.FUNDS_ALERT_ELSEWHERE),
    )
    assert card.state is C.NEEDS_YOU
    assert card.reasons == (
        R.VENUE_HALTED, R.FUNDS_ALERT_ELSEWHERE, R.KEY_EXPIRING, R.GLOBAL_STOP, R.SWITCHED_OFF,
    )  # fmt: skip
    assert card.next_action is NextAction.RESUME_AFTER_REVIEW


def test_a_withdrawal_permission_on_one_venue_asks_him_on_the_others_too() -> None:
    """Plan C26 and campaign C-MV-04: the venue that showed it is HALTED; another venue, paused
    by the same alert, asks for his one tap "the other exchanges are fine"."""
    halted = card_state(facts(state=S.HALTED), built=True)
    other = card_state(
        facts(state=S.ENTRY_BLOCKED, venue_latched=True),
        built=True,
        notices=[R.FUNDS_ALERT_ELSEWHERE],
    )
    assert (halted.state, halted.next_action) == (C.NEEDS_YOU, NextAction.RESUME_AFTER_REVIEW)
    assert (other.state, other.next_action) == (C.NEEDS_YOU, NextAction.CONFIRM_OTHER_VENUES)
    assert other.reasons == (R.FUNDS_ALERT_ELSEWHERE, R.VENUE_LATCHED)


def test_notices_are_only_the_notice_reasons() -> None:
    with pytest.raises(ValueError, match="not a notice"):
        card_state(facts(), built=True, notices=[R.VENUE_HALTED])
    with pytest.raises(TypeError, match="card reason"):
        card_state(facts(), built=True, notices=["KEY_EXPIRING"])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="built"):
        card_state(facts(), built=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="venue facts"):
        card_state(object(), built=True)  # type: ignore[arg-type]


# --- the goldens, Arabic and English ----------------------------------------------------------

GOLDENS: Final = [
    (
        facts(state=S.HALTED),
        True,
        C.NEEDS_YOU,
        (
            "تحتاجك",
            "أوقف إيقاف أمان التداول على هذه المنصة، ولا يستأنفه إلا أنت.",
            "اقرأ سبب الإيقاف، ثم استأنف هذه المنصة من صفحة الصندوق الآمن.",
        ),
        (
            "Needs you",
            "A safety stop halted trading on this exchange; only you can resume it.",
            "Read why it stopped, then resume this exchange on the safe-box page.",
        ),
    ),
    (
        facts(state=S.CODE_LOCKED),
        False,
        C.NOT_BUILT,
        ("قيد البناء", "برمجة هذه المنصة لم تكتمل ولم تُفحص بعد."),
        ("Being built", "The code for this exchange is not finished and checked yet."),
    ),
    (
        facts(state=S.NOT_CONNECTED),
        True,
        C.NOT_CONNECTED,
        ("غير متصلة", "لا يوجد مفتاح مربوط."),
        ("Not connected", "No key is connected."),
    ),
    (
        facts(switch_on=False),
        True,
        C.STOPPED,
        ("موقوفة", "أنت أوقفت التداول على هذه المنصة."),
        ("Stopped", "You stopped trading on this exchange."),
    ),
    (facts(), True, C.TRADING, ("تتداول",), ("Trading",)),
    (
        facts(state=S.READY, venue_authorization=None),
        True,
        C.CONNECTED,
        ("متصلة", "بانتظار الفحوص التلقائية قبل التداول.", "بانتظار تفويض هذه المنصة للتداول."),
        (
            "Connected",
            "Waiting for the automatic checks before trading.",
            "Waiting for this exchange's authorization to trade.",
        ),
    ),
]


def test_there_is_one_golden_per_card_state() -> None:
    assert [golden[2] for golden in GOLDENS] == list(CardState)


@pytest.mark.parametrize(("venue_facts", "built", "state", "arabic", "english"), GOLDENS)
def test_the_card_reads_in_arabic_and_english(
    venue_facts: VenueFacts,
    built: bool,
    state: CardState,
    arabic: tuple[str, ...],
    english: tuple[str, ...],
) -> None:
    card = card_state(venue_facts, built=built)
    assert card.state is state
    assert card.lines(AR) == arabic
    assert card.lines(EN) == english


def test_every_reason_and_action_reads_in_both_languages() -> None:
    assert {reason: words_of(reason) for reason in CardReason} == {
        R.VENUE_HALTED: Words(
            "أوقف إيقاف أمان التداول على هذه المنصة، ولا يستأنفه إلا أنت.",
            "A safety stop halted trading on this exchange; only you can resume it.",
        ),
        R.FUNDS_ALERT_ELSEWHERE: Words(
            "الصفقات الجديدة متوقفة لأن منصة أخرى ظهرت فيها صلاحية سحب أو تحويل.",
            "New entries are paused: another exchange showed a withdrawal or transfer permission.",
        ),
        R.PERMISSION_BLOCKED: Words(
            "المفتاح فيه صلاحية لا يجوز للبوت أن يملكها، أو تنقصه صلاحية تداول العقود.",
            "The key has a permission the bot must not have, or lacks futures trading.",
        ),
        R.ACCOUNT_CHANGED: Words(
            "المفتاح أو الحساب يختلف عن الذي وافقت عليه.",
            "The key or the account differs from the one you approved.",
        ),
        R.KEY_REJECTED: Words(
            "المنصة ترفض المفتاح: محذوف أو منتهٍ أو محجوب بقائمة عناوين IP.",
            "The exchange rejects the key: deleted, expired or blocked by its IP list.",
        ),
        R.ACCOUNT_MODE_BLOCKED: Words(
            "الحساب في وضع لا يتداول فيه البوت.",
            "The account is in a mode the bot does not trade in.",
        ),
        R.KEY_EXPIRING: Words("المفتاح ينتهي قريباً.", "The key expires soon."),
        R.NOT_BUILT_YET: Words(
            "برمجة هذه المنصة لم تكتمل ولم تُفحص بعد.",
            "The code for this exchange is not finished and checked yet.",
        ),
        R.NO_KEY: Words("لا يوجد مفتاح مربوط.", "No key is connected."),
        R.CONNECT_IN_PROGRESS: Words("يجري ربط مفتاح.", "A key is being connected."),
        R.GLOBAL_STOP: Words(
            "التداول متوقف على كل المنصات.", "Trading is stopped on every exchange."
        ),
        R.AGGREGATE_STOP: Words(
            "حد على مجموع المنصات أوقف الصفقات الجديدة.",
            "A limit on all exchanges together stopped new entries.",
        ),
        R.SWITCHED_OFF: Words(
            "أنت أوقفت التداول على هذه المنصة.", "You stopped trading on this exchange."
        ),
        R.VENUE_LATCHED: Words(
            "قاعدة أمان تلقائية أوقفت الصفقات الجديدة هنا مؤقتاً.",
            "An automatic safety rule paused new entries here.",
        ),
        R.READS_FAILING: Words(
            "المنصة لا تجيب؛ الصفقات المفتوحة تبقى محمية.",
            "The exchange does not answer; open positions stay protected.",
        ),
        R.DRILL_RUNNING: Words(
            "صفقة الاختبار الصغيرة التلقائية جارية.", "The small automatic test trade is running."
        ),
        R.AWAITING_ACTIVATION: Words(
            "بانتظار الفحوص التلقائية قبل التداول.",
            "Waiting for the automatic checks before trading.",
        ),
        R.NO_LIVE_CONSENT: Words(
            "بانتظار ضغطك على زر بدء التداول الحقيقي.", "Waiting for your GO LIVE press."
        ),
        R.NO_VENUE_AUTHORIZATION: Words(
            "بانتظار تفويض هذه المنصة للتداول.",
            "Waiting for this exchange's authorization to trade.",
        ),
    }
    assert {action: words_of(action) for action in NextAction} == {
        NextAction.RESUME_AFTER_REVIEW: Words(
            "اقرأ سبب الإيقاف، ثم استأنف هذه المنصة من صفحة الصندوق الآمن.",
            "Read why it stopped, then resume this exchange on the safe-box page.",
        ),
        NextAction.CONFIRM_OTHER_VENUES: Words(
            "بعد مراجعة التنبيه أكّد في صفحة الصندوق الآمن أن المنصات الأخرى سليمة.",
            "After checking the alert, confirm on the safe-box page that the others are fine.",
        ),
        NextAction.REPLACE_KEY: Words(
            "أنشئ مفتاحاً جديداً بصلاحية القراءة وتداول العقود فقط، ثم اربطه.",
            "Make a new key with reading and futures trading only, then connect it.",
        ),
        NextAction.APPROVE_ACCOUNT: Words(
            "تحقق من الحساب ووافق على التغيير في صفحة الصندوق الآمن، أو اربط المفتاح الصحيح.",
            "Check the account and approve it on the safe-box page, or connect the right key.",
        ),
        NextAction.RENEW_KEY: Words("جدّد المفتاح.", "Renew the key."),
        NextAction.FIX_ACCOUNT_MODE: Words(
            "اضبط وضع الحساب الذي يذكره الفحص، ثم اطلب فحصاً جديداً.",
            "Set the account mode the check names, then ask for a new check.",
        ),
    }


# --- the card's own invariants ----------------------------------------------------------------


def test_a_card_whose_parts_contradict_each_other_is_refused() -> None:
    good = card_state(facts(state=S.HALTED), built=True)
    with pytest.raises(ValueError, match="one next action"):
        replace(good, next_action=None)
    with pytest.raises(ValueError, match="first reason"):
        replace(good, next_action=NextAction.RENEW_KEY)
    with pytest.raises(ValueError, match="first reason"):
        replace(good, reasons=())
    with pytest.raises(ValueError, match="first reason"):
        replace(good, reasons=(R.GLOBAL_STOP,))
    with pytest.raises(ValueError, match="display order"):
        replace(good, reasons=(R.GLOBAL_STOP, R.VENUE_HALTED))
    with pytest.raises(ValueError, match="display order"):
        replace(good, reasons=(R.VENUE_HALTED, R.VENUE_HALTED))
    trading = card_state(facts(), built=True)
    with pytest.raises(ValueError, match="one next action"):
        replace(trading, next_action=NextAction.RENEW_KEY)
    with pytest.raises(ValueError, match="being built"):
        replace(trading, state=C.NOT_BUILT, key_action=KeyAction.CONNECT)
    with pytest.raises(ValueError, match="being built"):
        replace(trading, reasons=(R.NOT_BUILT_YET,), key_action=KeyAction.CONNECT)
    pinned = VENUE_LINKS[VenueId.BYBIT]
    assert pinned is not None
    assert trading.link is pinned
    with pytest.raises(ValueError, match="pinned link"):
        replace(trading, link=replace(pinned))  # an equal copy is not the pinned row
    with pytest.raises(ValueError, match="pinned link"):
        replace(trading, link=VENUE_LINKS[VenueId.OKX])


# --- the FV seam: his per-product switches ----------------------------------------------------


def test_product_switches_ride_on_the_card_and_change_nothing_of_it() -> None:
    lines = (
        ProductLine(ContractFamily.TRADIFI_PERPETUAL, switch_on=False),
        ProductLine(ContractFamily.CRYPTO_PERPETUAL, switch_on=True),
    )
    order = tuple(ContractFamily)
    for venue_facts, built, *_ in GOLDENS:
        bare = card_state(venue_facts, built=built)
        card = card_state(venue_facts, built=built, products=lines)
        assert replace(card, products=()) == bare
        assert card.products == tuple(sorted(lines, key=lambda line: order.index(line.family)))
    everything_off = [ProductLine(family, switch_on=False) for family in ContractFamily]
    assert card_state(facts(), built=True, products=everything_off).state is C.TRADING


def test_product_lines_are_one_per_family_and_typed() -> None:
    line = ProductLine(ContractFamily.CRYPTO_PERPETUAL, switch_on=True)
    with pytest.raises(ValueError, match="one product line per family"):
        card_state(facts(), built=True, products=[line, line])
    with pytest.raises(TypeError, match="ProductLine"):
        card_state(facts(), built=True, products=["CRYPTO_PERPETUAL"])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="contract family"):
        ProductLine("CRYPTO_PERPETUAL", switch_on=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="contract family"):
        ProductLine(ContractFamily.CRYPTO_PERPETUAL, switch_on=1)  # type: ignore[arg-type]


def test_the_module_exports_the_plans_names() -> None:
    assert set(venue_status.__all__) >= {"CardState", "CardView", "card_state", "VENUE_LINKS"}
    assert isinstance(card_state(facts(), built=True), CardView)
