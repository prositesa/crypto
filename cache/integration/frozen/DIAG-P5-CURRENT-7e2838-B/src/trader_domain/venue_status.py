"""The venue card of the multi-venue build (L0): the user's words for the state of one exchange,
why it is in that state, the one thing he must do when it needs him, and the pinned links.

"What does the card of this exchange say, and what does it ask of him?" The card is a pure
projection of the venue state machine (``venue_state``) and of the facts the risk engine reads, onto
the five words the user chose for the Exchanges page (readme row "Per-exchange trading switches and
easy key connect and renewal in the portal": not connected / connected / trading / stopped / needs
you), plus "being built" while a venue's code is not licensed yet (plan 4.6).

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.6,
    conflicts C11, C25 and C26, task MV3 (card_state, CardView, VENUE_LINKS), task MV28 (the
    Exchanges page that renders the card)), the MV ADDENDUM (SAFE BOX) of 2026-10-16 (the KEY button
    and every switch ON open the safe-box page), the MV AMENDMENT FV of 2026-10-23 (each venue links
    to the safe-box product matrix; his per-product switch states feed this card later) and the
    Kraken plan's rule KC31 (a fail-closed Kraken row: "being built").
Filled in: multi-venue task MV3.

The card's state is the FIRST that applies, in the plan's priority: NEEDS_YOU (a reason only he
can remove), NOT_BUILT (no venue licence, or no pinned link: the KC31 placeholder of a venue whose
Kraken twin task has not run), NOT_CONNECTED (no key stored), STOPPED (his switch OFF, a latch, an
aggregate or global stop, or reads failing), TRADING (``venue_state.entries_allowed``: the one row
on which every condition holds), and CONNECTED (a working key, not trading yet: before GO LIVE,
before the drill, or while the ``vau_`` is not bound).

``reasons`` are every ``CardReason`` that applies, in the enum's order (the reasons that need him
first, then building, connection, stops and waits), each with its Arabic and English line. A card
that NEEDS_YOU names exactly ONE next action: that of its first reason (his most urgent act). The
reasons that need him come from the state (HALTED, BLOCKED_PERMISSION, KEY_INVALID, BLOCKED_MODE)
or are notices the caller passes (``NOTICE_REASONS``): entries paused because another venue showed
a withdrawal or transfer permission (plan C26); a key or account that differs from the one he
approved; a key that expires soon (the KEY_EXPIRING flag of 4.6); and the findings of his key's
last check (a blocked permission, a rejected key, an account mode the bot does not trade), which
stand while the state shows a stronger stop (a SYSTEM HALT moves a BLOCKED_PERMISSION venue to
HALTED: a stop never weakens), so the card keeps their line. A notice that says entries cannot
open (``STOP_NOTICES``) must already have reached the facts (a venue latch, an aggregate stop, the
venue state): a card never says entries are paused while ``entries_allowed`` lets them open.
Kraken's own card lines (fees above the cap, the unified-wallet confirmation) are appended by its
tasks; each must sort before NOT_BUILT_YET (a test of the KR task that appends it).

The KEY button (``KeyAction``: CONNECT "ربط" or RENEW "تجديد") is offered only by a built venue with
a pinned row, so a card that says "being built" never offers to connect (mutation M3-4). The link
is the venue's row of ``VENUE_LINKS`` (``trader_domain.key_help_links``, re-exported here): his
API-management page and the venue's help page, pinned per venue and rendered by ``anchor_html`` as
text plus an anchor with ``rel="noopener noreferrer"``; a link never comes from data or e-mail
(``anchor_html`` takes a venue and a ``LinkPage``, never an address).

FV seam: ``products`` carries his per-product switch states (one ``ProductLine`` per family the
venue offers, FV-L1) onto the card, in ``ContractFamily`` order. Today they change nothing of the
card's state, its reasons, its next action or ``entries_allowed``: a product switch stops that
product's entries only, and the venue's STOP stops every product (FV-L1). The FV tasks (FV4, FV27)
fill it, and decide what the card says of a venue whose every product is OFF (law 12: the portal
never says "trading" when nothing can trade).

No I/O, no clock, no configuration value.
"""

import html
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.contract_family import ContractFamily
from trader_domain.key_help_links import LINKS_READ_ON, VENUE_LINKS, LinkPage, VenueLink
from trader_domain.venue_state import (
    KEYED_STATES,
    VenueFacts,
    VenueState,
    entries_allowed,
)
from trader_domain.venues import VenueId

__all__ = [
    "CARD_PRIORITY",
    "LINKS_READ_ON",
    "NOTICE_REASONS",
    "STOP_NOTICES",
    "VENUE_LINKS",
    "CardReason",
    "CardState",
    "CardView",
    "KeyAction",
    "Language",
    "LinkPage",
    "NextAction",
    "ProductLine",
    "ReasonKind",
    "VenueLink",
    "Words",
    "anchor_html",
    "card_state",
    "next_action_of",
    "reason_kind",
    "words_of",
]


class Language(StrEnum):
    """The languages of the card: Arabic (his) and English."""

    AR = "ar"
    EN = "en"


@dataclass(frozen=True, slots=True)
class Words:
    """One text in both languages."""

    ar: str
    en: str

    def __post_init__(self) -> None:
        """Refuse an empty or non-text side."""
        sides: tuple[object, ...] = (self.ar, self.en)
        if not all(isinstance(text, str) and text.strip() for text in sides):
            raise ValueError("a text has both an Arabic and an English side")

    def in_language(self, language: Language) -> str:
        """The text in ``language``."""
        if not isinstance(language, Language):
            raise TypeError("not a language")
        return self.ar if language is Language.AR else self.en


# ---------------------------------------------------------------------------------------------
# The card's state, its reasons and the one action
# ---------------------------------------------------------------------------------------------


class CardState(StrEnum):
    """What the card says, in the plan's priority order (the first that applies wins)."""

    NEEDS_YOU = "NEEDS_YOU"
    NOT_BUILT = "NOT_BUILT"
    NOT_CONNECTED = "NOT_CONNECTED"
    STOPPED = "STOPPED"
    TRADING = "TRADING"
    CONNECTED = "CONNECTED"


CARD_PRIORITY: Final[tuple[CardState, ...]] = tuple(CardState)
"""NEEDS_YOU > NOT_BUILT > NOT_CONNECTED > STOPPED > TRADING > CONNECTED (plan MV3)."""


class ReasonKind(StrEnum):
    """What a reason does to the card: HUMAN makes it NEEDS_YOU, BUILD NOT_BUILT, CONNECTION
    NOT_CONNECTED, STOP STOPPED; WAIT only explains why a connected venue does not trade yet."""

    HUMAN = "HUMAN"
    BUILD = "BUILD"
    CONNECTION = "CONNECTION"
    STOP = "STOP"
    WAIT = "WAIT"


class CardReason(StrEnum):
    """Why the card says what it says, in display order (appended reasons keep their kind's
    place through ``_REASON_ORDER``, never by their position in the enum alone).

    HUMAN: VENUE_HALTED (a HUMAN-only stop of this venue); FUNDS_ALERT_ELSEWHERE (entries paused
    here because another venue showed a withdrawal or transfer permission, plan C26);
    PERMISSION_BLOCKED (the key has a permission it must not have, or lacks futures trading);
    ACCOUNT_CHANGED (the key or account differs from the one he approved); KEY_REJECTED (the venue
    rejects the key); ACCOUNT_MODE_BLOCKED (the account is in a mode the program does not trade);
    KEY_EXPIRING (the key's countdown reached its notice window). BUILD: NOT_BUILT_YET. CONNECTION:
    NO_KEY, CONNECT_IN_PROGRESS. STOP: GLOBAL_STOP, AGGREGATE_STOP, SWITCHED_OFF, VENUE_LATCHED,
    READS_FAILING. WAIT: DRILL_RUNNING, AWAITING_ACTIVATION, NO_LIVE_CONSENT,
    NO_VENUE_AUTHORIZATION.
    """

    VENUE_HALTED = "VENUE_HALTED"
    FUNDS_ALERT_ELSEWHERE = "FUNDS_ALERT_ELSEWHERE"
    PERMISSION_BLOCKED = "PERMISSION_BLOCKED"
    ACCOUNT_CHANGED = "ACCOUNT_CHANGED"
    KEY_REJECTED = "KEY_REJECTED"
    ACCOUNT_MODE_BLOCKED = "ACCOUNT_MODE_BLOCKED"
    KEY_EXPIRING = "KEY_EXPIRING"
    NOT_BUILT_YET = "NOT_BUILT_YET"
    NO_KEY = "NO_KEY"
    CONNECT_IN_PROGRESS = "CONNECT_IN_PROGRESS"
    GLOBAL_STOP = "GLOBAL_STOP"
    AGGREGATE_STOP = "AGGREGATE_STOP"
    SWITCHED_OFF = "SWITCHED_OFF"
    VENUE_LATCHED = "VENUE_LATCHED"
    READS_FAILING = "READS_FAILING"
    DRILL_RUNNING = "DRILL_RUNNING"
    AWAITING_ACTIVATION = "AWAITING_ACTIVATION"
    NO_LIVE_CONSENT = "NO_LIVE_CONSENT"
    NO_VENUE_AUTHORIZATION = "NO_VENUE_AUTHORIZATION"


class NextAction(StrEnum):
    """The one thing he must do on a card that needs him."""

    RESUME_AFTER_REVIEW = "RESUME_AFTER_REVIEW"
    CONFIRM_OTHER_VENUES = "CONFIRM_OTHER_VENUES"
    REPLACE_KEY = "REPLACE_KEY"
    APPROVE_ACCOUNT = "APPROVE_ACCOUNT"
    RENEW_KEY = "RENEW_KEY"
    FIX_ACCOUNT_MODE = "FIX_ACCOUNT_MODE"


class KeyAction(StrEnum):
    """The card's KEY button: connect a first key, or renew the stored one."""

    CONNECT = "CONNECT"
    RENEW = "RENEW"


_KIND: Final = ReasonKind
_REASON_KINDS: Final[Mapping[CardReason, ReasonKind]] = MappingProxyType(
    {
        CardReason.VENUE_HALTED: _KIND.HUMAN,
        CardReason.FUNDS_ALERT_ELSEWHERE: _KIND.HUMAN,
        CardReason.PERMISSION_BLOCKED: _KIND.HUMAN,
        CardReason.ACCOUNT_CHANGED: _KIND.HUMAN,
        CardReason.KEY_REJECTED: _KIND.HUMAN,
        CardReason.ACCOUNT_MODE_BLOCKED: _KIND.HUMAN,
        CardReason.KEY_EXPIRING: _KIND.HUMAN,
        CardReason.NOT_BUILT_YET: _KIND.BUILD,
        CardReason.NO_KEY: _KIND.CONNECTION,
        CardReason.CONNECT_IN_PROGRESS: _KIND.CONNECTION,
        CardReason.GLOBAL_STOP: _KIND.STOP,
        CardReason.AGGREGATE_STOP: _KIND.STOP,
        CardReason.SWITCHED_OFF: _KIND.STOP,
        CardReason.VENUE_LATCHED: _KIND.STOP,
        CardReason.READS_FAILING: _KIND.STOP,
        CardReason.DRILL_RUNNING: _KIND.WAIT,
        CardReason.AWAITING_ACTIVATION: _KIND.WAIT,
        CardReason.NO_LIVE_CONSENT: _KIND.WAIT,
        CardReason.NO_VENUE_AUTHORIZATION: _KIND.WAIT,
    }
)
_KIND_ORDER: Final = tuple(ReasonKind)
_REASON_ORDER: Final[tuple[CardReason, ...]] = tuple(
    sorted(CardReason, key=lambda reason: _KIND_ORDER.index(_REASON_KINDS[reason]))
)
"""Display order: by kind (HUMAN first), then by the enum's order within a kind."""

_NEXT_ACTIONS: Final[Mapping[CardReason, NextAction]] = MappingProxyType(
    {
        CardReason.VENUE_HALTED: NextAction.RESUME_AFTER_REVIEW,
        CardReason.FUNDS_ALERT_ELSEWHERE: NextAction.CONFIRM_OTHER_VENUES,
        CardReason.PERMISSION_BLOCKED: NextAction.REPLACE_KEY,
        CardReason.ACCOUNT_CHANGED: NextAction.APPROVE_ACCOUNT,
        CardReason.KEY_REJECTED: NextAction.RENEW_KEY,
        CardReason.ACCOUNT_MODE_BLOCKED: NextAction.FIX_ACCOUNT_MODE,
        CardReason.KEY_EXPIRING: NextAction.RENEW_KEY,
    }
)
"""The next action of each reason that needs him (total over the HUMAN reasons, and only them)."""

STOP_NOTICES: Final[frozenset[CardReason]] = frozenset(
    {
        CardReason.FUNDS_ALERT_ELSEWHERE,
        CardReason.PERMISSION_BLOCKED,
        CardReason.KEY_REJECTED,
        CardReason.ACCOUNT_MODE_BLOCKED,
    }
)
"""The notices that say new entries cannot open: refused on facts that let entries open."""
NOTICE_REASONS: Final[frozenset[CardReason]] = STOP_NOTICES | {
    CardReason.ACCOUNT_CHANGED,
    CardReason.KEY_EXPIRING,
}
"""The reasons the caller passes as notices; every other reason follows from the facts."""

_STATE_REASONS: Final[Mapping[VenueState, CardReason | None]] = MappingProxyType(
    {
        VenueState.CODE_LOCKED: CardReason.NOT_BUILT_YET,
        VenueState.NOT_CONNECTED: CardReason.NO_KEY,
        VenueState.KEY_PENDING: CardReason.CONNECT_IN_PROGRESS,
        VenueState.CHECKING: CardReason.CONNECT_IN_PROGRESS,
        VenueState.READY: CardReason.AWAITING_ACTIVATION,
        VenueState.DRILL: CardReason.DRILL_RUNNING,
        VenueState.ACTIVE: None,
        VenueState.PAUSED: CardReason.SWITCHED_OFF,
        VenueState.ENTRY_BLOCKED: CardReason.VENUE_LATCHED,
        VenueState.UNKNOWN: CardReason.READS_FAILING,
        VenueState.BLOCKED_MODE: CardReason.ACCOUNT_MODE_BLOCKED,
        VenueState.BLOCKED_PERMISSION: CardReason.PERMISSION_BLOCKED,
        VenueState.KEY_INVALID: CardReason.KEY_REJECTED,
        VenueState.HALTED: CardReason.VENUE_HALTED,
        VenueState.DISCONNECTED: CardReason.NO_KEY,
    }
)
"""The reason each machine state gives the card (a total table; ACTIVE gives none)."""

_CONNECT_STATES: Final = frozenset(
    {VenueState.NOT_CONNECTED, VenueState.DISCONNECTED, VenueState.KEY_PENDING}
)

# ---------------------------------------------------------------------------------------------
# The texts (Arabic is his language; English for logs and tests)
# ---------------------------------------------------------------------------------------------

_CARD_WORDS: Final[Mapping[CardState, Words]] = MappingProxyType(
    {
        CardState.NEEDS_YOU: Words("تحتاجك", "Needs you"),
        CardState.NOT_BUILT: Words("قيد البناء", "Being built"),
        CardState.NOT_CONNECTED: Words("غير متصلة", "Not connected"),
        CardState.STOPPED: Words("موقوفة", "Stopped"),
        CardState.TRADING: Words("تتداول", "Trading"),
        CardState.CONNECTED: Words("متصلة", "Connected"),
    }
)
_REASON_WORDS: Final[Mapping[CardReason, Words]] = MappingProxyType(
    {
        CardReason.VENUE_HALTED: Words(
            "أوقف إيقاف أمان التداول على هذه المنصة، ولا يستأنفه إلا أنت.",
            "A safety stop halted trading on this exchange; only you can resume it.",
        ),
        CardReason.FUNDS_ALERT_ELSEWHERE: Words(
            "الصفقات الجديدة متوقفة لأن منصة أخرى ظهرت فيها صلاحية سحب أو تحويل.",
            "New entries are paused: another exchange showed a withdrawal or transfer permission.",
        ),
        CardReason.PERMISSION_BLOCKED: Words(
            "المفتاح فيه صلاحية لا يجوز للبوت أن يملكها، أو تنقصه صلاحية تداول العقود.",
            "The key has a permission the bot must not have, or lacks futures trading.",
        ),
        CardReason.ACCOUNT_CHANGED: Words(
            "المفتاح أو الحساب يختلف عن الذي وافقت عليه.",
            "The key or the account differs from the one you approved.",
        ),
        CardReason.KEY_REJECTED: Words(
            "المنصة ترفض المفتاح: محذوف أو منتهٍ أو محجوب بقائمة عناوين IP.",
            "The exchange rejects the key: deleted, expired or blocked by its IP list.",
        ),
        CardReason.ACCOUNT_MODE_BLOCKED: Words(
            "الحساب في وضع لا يتداول فيه البوت.",
            "The account is in a mode the bot does not trade in.",
        ),
        CardReason.KEY_EXPIRING: Words(
            "المفتاح ينتهي قريباً.",
            "The key expires soon.",
        ),
        CardReason.NOT_BUILT_YET: Words(
            "برمجة هذه المنصة لم تكتمل ولم تُفحص بعد.",
            "The code for this exchange is not finished and checked yet.",
        ),
        CardReason.NO_KEY: Words(
            "لا يوجد مفتاح مربوط.",
            "No key is connected.",
        ),
        CardReason.CONNECT_IN_PROGRESS: Words(
            "يجري ربط مفتاح.",
            "A key is being connected.",
        ),
        CardReason.GLOBAL_STOP: Words(
            "التداول متوقف على كل المنصات.",
            "Trading is stopped on every exchange.",
        ),
        CardReason.AGGREGATE_STOP: Words(
            "حد على مجموع المنصات أوقف الصفقات الجديدة.",
            "A limit on all exchanges together stopped new entries.",
        ),
        CardReason.SWITCHED_OFF: Words(
            "أنت أوقفت التداول على هذه المنصة.",
            "You stopped trading on this exchange.",
        ),
        CardReason.VENUE_LATCHED: Words(
            "قاعدة أمان تلقائية أوقفت الصفقات الجديدة هنا مؤقتاً.",
            "An automatic safety rule paused new entries here.",
        ),
        CardReason.READS_FAILING: Words(
            "المنصة لا تجيب؛ الصفقات المفتوحة تبقى محمية.",
            "The exchange does not answer; open positions stay protected.",
        ),
        CardReason.DRILL_RUNNING: Words(
            "صفقة الاختبار الصغيرة التلقائية جارية.",
            "The small automatic test trade is running.",
        ),
        CardReason.AWAITING_ACTIVATION: Words(
            "بانتظار الفحوص التلقائية قبل التداول.",
            "Waiting for the automatic checks before trading.",
        ),
        CardReason.NO_LIVE_CONSENT: Words(
            "بانتظار ضغطك على زر بدء التداول الحقيقي.",
            "Waiting for your GO LIVE press.",
        ),
        CardReason.NO_VENUE_AUTHORIZATION: Words(
            "بانتظار تفويض هذه المنصة للتداول.",
            "Waiting for this exchange's authorization to trade.",
        ),
    }
)
_ACTION_WORDS: Final[Mapping[NextAction, Words]] = MappingProxyType(
    {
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
        NextAction.RENEW_KEY: Words(
            "جدّد المفتاح.",
            "Renew the key.",
        ),
        NextAction.FIX_ACCOUNT_MODE: Words(
            "اضبط وضع الحساب الذي يذكره الفحص، ثم اطلب فحصاً جديداً.",
            "Set the account mode the check names, then ask for a new check.",
        ),
    }
)
_KEY_WORDS: Final[Mapping[KeyAction, Words]] = MappingProxyType(
    {KeyAction.CONNECT: Words("ربط", "Connect"), KeyAction.RENEW: Words("تجديد", "Renew")}
)


def words_of(item: CardState | CardReason | NextAction | KeyAction) -> Words:
    """The Arabic and English text of a card state, a reason, a next action or a key action."""
    if isinstance(item, CardState):
        return _CARD_WORDS[item]
    if isinstance(item, CardReason):
        return _REASON_WORDS[item]
    if isinstance(item, NextAction):
        return _ACTION_WORDS[item]
    if isinstance(item, KeyAction):
        return _KEY_WORDS[item]
    raise TypeError("no card text of that kind")


def reason_kind(reason: CardReason) -> ReasonKind:
    """What ``reason`` does to the card."""
    if not isinstance(reason, CardReason):
        raise TypeError("not a card reason")
    return _REASON_KINDS[reason]


def next_action_of(reason: CardReason) -> NextAction | None:
    """The next action ``reason`` asks of him; None for a reason that does not need him."""
    if not isinstance(reason, CardReason):
        raise TypeError("not a card reason")
    return _NEXT_ACTIONS.get(reason)


# ---------------------------------------------------------------------------------------------
# The card
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ProductLine:
    """His switch of one product (a ``ContractFamily``) on the venue, shown on the card (the FV
    seam; FV-L1). It never changes the card's state or ``entries_allowed``."""

    family: ContractFamily
    switch_on: bool

    def __post_init__(self) -> None:
        """Refuse a line that is not a family and a flag."""
        family: object = self.family
        switch_on: object = self.switch_on
        if not isinstance(family, ContractFamily) or not isinstance(switch_on, bool):
            raise TypeError("a product line is a contract family and his switch")


@dataclass(frozen=True, slots=True)
class CardView:
    """The card of one venue, as ``card_state`` builds it.

    ``state`` is the user's word; ``reasons`` every reason that applies, in display order;
    ``next_action`` the one act a card that NEEDS_YOU asks of him (None on every other card);
    ``key_action`` the KEY button (None: no button); ``link`` the venue's pinned pages when the
    KEY button is offered; ``products`` his per-product switches (the FV seam).

    Raises (on construction):
        ValueError: the parts contradict each other (a next action on a card that does not need
            him or none on one that does, reasons out of order or repeated, a KEY button on a card
            that is being built, a link that is not the venue's pinned one).
    """

    venue: VenueId
    state: CardState
    reasons: tuple[CardReason, ...]
    next_action: NextAction | None
    key_action: KeyAction | None
    link: VenueLink | None
    products: tuple[ProductLine, ...]

    def __post_init__(self) -> None:
        """Refuse a card whose parts contradict each other."""
        if tuple(sorted(set(self.reasons), key=_REASON_ORDER.index)) != self.reasons:
            raise ValueError("the reasons are distinct and in display order")
        needs_you = self.state is CardState.NEEDS_YOU
        if needs_you != (self.next_action is not None):
            raise ValueError("a card names one next action exactly when it needs him")
        first = self.reasons[0] if self.reasons else None
        if needs_you and (first is None or self.next_action is not _NEXT_ACTIONS.get(first)):
            raise ValueError("the next action is that of the first reason")
        if self.key_action is not None and (
            self.state is CardState.NOT_BUILT or CardReason.NOT_BUILT_YET in self.reasons
        ):
            raise ValueError("a venue that is being built offers no key button")
        if self.link is not None and self.link is not VENUE_LINKS[self.venue]:
            raise ValueError("a card shows only its venue's pinned link")

    def lines(self, language: Language) -> tuple[str, ...]:
        """The card as text in ``language``: its word, every reason, then the next action."""
        texts = [words_of(self.state), *(words_of(reason) for reason in self.reasons)]
        if self.next_action is not None:
            texts.append(words_of(self.next_action))
        return tuple(text.in_language(language) for text in texts)


def card_state(
    facts: VenueFacts,
    *,
    built: bool,
    notices: Iterable[CardReason] = (),
    products: Iterable[ProductLine] = (),
) -> CardView:
    """The card of the venue of ``facts`` (plan MV3).

    ``built`` is true once the venue licence exists (plan 4.6: the live lock and that venue's
    verifier row); ``notices`` are the reasons of ``NOTICE_REASONS`` the caller knows of;
    ``products`` his per-product switches (at most one line per family).

    Raises:
        TypeError: an argument is not of its type.
        ValueError: a notice is not one of ``NOTICE_REASONS``; a notice of ``STOP_NOTICES`` comes
            with facts that let entries open (the stop must reach the facts first); or a family
            repeats.
    """
    if not isinstance(facts, VenueFacts):
        raise TypeError("not venue facts")
    if not isinstance(built, bool):
        raise TypeError("built is a bool")
    found = _notices(notices)
    if found & STOP_NOTICES and entries_allowed(facts):
        raise ValueError(
            "a notice that stops entries must reach the facts first (the venue state, a venue "
            "latch or an aggregate stop)"
        )
    product_lines = _products(products)
    link = VENUE_LINKS[facts.venue]
    state_reason = _STATE_REASONS[facts.state]
    if state_reason is not None:
        found.add(state_reason)
    if not built or link is None:
        found.add(CardReason.NOT_BUILT_YET)
    if facts.state in KEYED_STATES:
        found.update(_operating_reasons(facts))
    reasons = tuple(sorted(found, key=_REASON_ORDER.index))
    state = _card_word(facts, {_REASON_KINDS[reason] for reason in reasons})
    key_action = _key_action(facts.state, reasons)
    return CardView(
        venue=facts.venue,
        state=state,
        reasons=reasons,
        next_action=_NEXT_ACTIONS[reasons[0]] if state is CardState.NEEDS_YOU else None,
        key_action=key_action,
        link=None if key_action is None else link,
        products=product_lines,
    )


def anchor_html(venue: VenueId, page: LinkPage = LinkPage.MANAGE) -> str:
    """The pinned ``page`` of ``venue`` as HTML (by default his API-management page, the direct
    link of the user's row): its address as the text of an anchor that opens it without handing
    the page an opener or a referrer. Empty when the venue has no pinned row.

    Raises:
        TypeError: ``venue`` is not a ``VenueId`` (an address is never accepted), or ``page`` is
            not a ``LinkPage``.
    """
    if not isinstance(venue, VenueId):
        raise TypeError("a link is chosen by its venue, never by an address")
    if not isinstance(page, LinkPage):
        raise TypeError("not a link page")
    link = VENUE_LINKS[venue]
    if link is None:
        return ""
    url = html.escape(link.address(page), quote=True)
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{url}</a>'


def _notices(notices: Iterable[CardReason]) -> set[CardReason]:
    found: set[CardReason] = set()
    for notice in notices:
        if not isinstance(notice, CardReason):
            raise TypeError("a notice is a card reason")
        if notice not in NOTICE_REASONS:
            raise ValueError(f"{notice.value} follows from the facts; it is not a notice")
        found.add(notice)
    return found


def _products(products: Iterable[ProductLine]) -> tuple[ProductLine, ...]:
    lines = list(products)
    if not all(isinstance(line, ProductLine) for line in lines):
        raise TypeError("a product line is a ProductLine")
    families = [line.family for line in lines]
    if len(set(families)) != len(families):
        raise ValueError("one product line per family")
    order = tuple(ContractFamily)
    return tuple(sorted(lines, key=lambda line: order.index(line.family)))


def _operating_reasons(facts: VenueFacts) -> set[CardReason]:
    """The reasons of a venue that holds a key: his switch, the stops and the authorizations."""
    found: set[CardReason] = set()
    if not facts.switch_on:
        found.add(CardReason.SWITCHED_OFF)
    if facts.venue_latched:
        found.add(CardReason.VENUE_LATCHED)
    if facts.aggregate_stop:
        found.add(CardReason.AGGREGATE_STOP)
    if facts.global_stop:
        found.add(CardReason.GLOBAL_STOP)
    if facts.live_authorization is None:
        found.add(CardReason.NO_LIVE_CONSENT)
        if facts.venue_authorization is None:
            found.add(CardReason.NO_VENUE_AUTHORIZATION)
    elif not facts.authorized:
        found.add(CardReason.NO_VENUE_AUTHORIZATION)
    return found


def _card_word(facts: VenueFacts, kinds: set[ReasonKind]) -> CardState:
    """The first state of the plan's priority that applies."""
    if ReasonKind.HUMAN in kinds:
        return CardState.NEEDS_YOU
    if ReasonKind.BUILD in kinds:
        return CardState.NOT_BUILT
    if ReasonKind.CONNECTION in kinds:
        return CardState.NOT_CONNECTED
    if ReasonKind.STOP in kinds:
        return CardState.STOPPED
    if entries_allowed(facts):
        return CardState.TRADING
    return CardState.CONNECTED


def _key_action(state: VenueState, reasons: tuple[CardReason, ...]) -> KeyAction | None:
    """CONNECT while no key is stored, RENEW once one is; nothing while the venue is being built
    or a first-connect check runs."""
    if CardReason.NOT_BUILT_YET in reasons:
        return None
    if state in _CONNECT_STATES:
        return KeyAction.CONNECT
    if state in KEYED_STATES:
        return KeyAction.RENEW
    return None
