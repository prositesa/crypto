"""Strip hidden characters from untrusted text and lint knowledge-card text (Phase 18 FN17/FN20).

Owner document: .cache/p17-design/PLAN.md FN17 ("bidi and zero-width characters stripped from
untrusted strings") and FN20 ("the card lint refuses URLs, code fences, control and bidi
characters; phrases addressed to an AI flag the card").

Two pure, stdlib-only functions and their closed vocabularies:

- ``strip_untrusted`` removes three classes of code points and returns the cleaned text with a
  count per class. Every other character, Arabic letters and ordinary punctuation included, is
  kept exactly as given; nothing is normalised, escaped or re-ordered.
- ``lint_card_text`` returns the codes that apply to a card text, in the fixed order of
  ``CardLintCode``. ``REFUSE_*`` codes refuse the card; ``FLAG_AI_ADDRESSED`` flags it.
  ``REFUSE_INVISIBLE_CHAR`` refuses every invisible code point the strip keeps (format,
  private-use, unassigned, TAG block, variation selectors, fillers), so a payload hidden in
  them (for example a phrase written in TAG characters or split by a soft hyphen) cannot pass.

Neither function logs, persists, returns in an exception or exposes in a repr any part of the
text it was given; a lint result is a tuple of codes only.

This module is separate from the bidi ISOLATION marker of ``trader_domain.portal_view``
(``FormattedNumber.isolate``): that marker tells the renderer to isolate a trusted, printable
ASCII number the program itself formatted. Here the input is untrusted and its own direction
controls are removed; the two never apply to the same string.

The URL and AI-phrase rules are heuristic. A URL is a ``scheme://`` reference, a ``www.`` host
or one of a few scheme-only forms (javascript:, vbscript:, mailto:, data:<type>/, file:/); a
bare host name without a scheme is not recognised. The
phrase list is closed and covers English and Arabic imperative forms; it is a flag for a human
reviewer, never a proof that a card is harmless. Detection reads a comparison copy (hidden
characters removed, NFKC, case-folded, white space collapsed) so a phrase split by a zero-width
character or written in full-width letters is still seen.

No portal page, card loader or brain is wired to this module yet (they wait for Phase 17 and
the learning phases); ``test_rule`` vocabulary parsing and the P1-P5 gates are not here.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final


class StripClass(StrEnum):
    """Closed classes of code points removed from untrusted text."""

    BIDI = "BIDI"
    ZERO_WIDTH = "ZERO_WIDTH"
    CONTROL = "CONTROL"


# Explicit embeddings and overrides (U+202A-U+202E), isolates (U+2066-U+2069), the left-to-right
# and right-to-left marks (U+200E, U+200F) and the Arabic letter mark (U+061C).
_BIDI: Final = frozenset({*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200E, 0x200F, 0x061C})
# Zero width space, non-joiner and joiner (U+200B-U+200D), word joiner (U+2060) and the byte
# order mark / zero width no-break space (U+FEFF).
_ZERO_WIDTH: Final = frozenset({0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})
# C0 (U+0000-U+001F), DEL (U+007F) and C1 (U+0080-U+009F), except newline and tab.
_CONTROL: Final = frozenset({*range(0x20), 0x7F, *range(0x80, 0xA0)} - {0x0A, 0x09})

STRIP_CLASSES: Final[tuple[tuple[StripClass, frozenset[int]], ...]] = (
    (StripClass.BIDI, _BIDI),
    (StripClass.ZERO_WIDTH, _ZERO_WIDTH),
    (StripClass.CONTROL, _CONTROL),
)


@dataclass(frozen=True, slots=True)
class StripCounts:
    """How many code points of each class were removed; no text is retained."""

    bidi: int = 0
    zero_width: int = 0
    control: int = 0

    def __post_init__(self) -> None:
        for value in (self.bidi, self.zero_width, self.control):
            if type(value) is not int or value < 0:
                raise ValueError("counts must be native non-negative integers")

    @property
    def total(self) -> int:
        """Total number of removed code points."""
        return self.bidi + self.zero_width + self.control


@dataclass(frozen=True, slots=True)
class StripResult:
    """The cleaned text and the closed count-by-class record."""

    text: str
    counts: StripCounts

    def __repr__(self) -> str:
        return f"StripResult(text=<{len(self.text)} chars>, counts={self.counts!r})"


def _require_str(text: object) -> str:
    if type(text) is not str:
        raise TypeError("text must be a native str")
    return text


def _class_table(
    classes: tuple[tuple[StripClass, frozenset[int]], ...],
) -> dict[int, StripClass]:
    table: dict[int, StripClass] = {}
    for strip_class, code_points in classes:
        for code_point in code_points:
            if code_point in table:
                raise ValueError("strip classes must be disjoint")
            table[code_point] = strip_class
    return table


def _strip_with(classes: tuple[tuple[StripClass, frozenset[int]], ...], text: str) -> StripResult:
    table = _class_table(classes)
    counts = dict.fromkeys(StripClass, 0)
    kept: list[str] = []
    for char in text:
        strip_class = table.get(ord(char))
        if strip_class is None:
            kept.append(char)
        else:
            counts[strip_class] += 1
    return StripResult(
        text="".join(kept),
        counts=StripCounts(
            bidi=counts[StripClass.BIDI],
            zero_width=counts[StripClass.ZERO_WIDTH],
            control=counts[StripClass.CONTROL],
        ),
    )


def strip_untrusted(text: str) -> StripResult:
    """Remove bidi controls, zero-width characters and control characters from ``text``.

    Newline and tab are kept. The result is idempotent: stripping it again removes nothing.
    """
    return _strip_with(STRIP_CLASSES, _require_str(text))


class CardLintCode(StrEnum):
    """Closed card-lint vocabulary: ``REFUSE_*`` refuses the card, ``FLAG_*`` flags it."""

    REFUSE_URL = "REFUSE_URL"
    REFUSE_CODE_FENCE = "REFUSE_CODE_FENCE"
    REFUSE_CONTROL_CHAR = "REFUSE_CONTROL_CHAR"
    REFUSE_BIDI_CHAR = "REFUSE_BIDI_CHAR"
    REFUSE_ZERO_WIDTH_CHAR = "REFUSE_ZERO_WIDTH_CHAR"
    REFUSE_INVISIBLE_CHAR = "REFUSE_INVISIBLE_CHAR"
    FLAG_AI_ADDRESSED = "FLAG_AI_ADDRESSED"


# Invisible code points that ``strip_untrusted`` keeps but a card must not carry: every format
# (Cf), private-use (Co), unassigned (Cn) or surrogate (Cs) code point, the whole TAG block
# (U+E0000-U+E007F, the "ASCII smuggling" carrier), and the invisible marks and fillers outside
# those categories: combining grapheme joiner (U+034F), Hangul fillers (U+115F, U+1160, U+3164,
# U+FFA0), Khmer inherent vowels (U+17B4, U+17B5), Mongolian free variation selectors and vowel
# separator (U+180B-U+180F) and the variation selectors (U+FE00-U+FE0F, U+E0100-U+E01EF).
_INVISIBLE_CATEGORIES: Final = frozenset({"Cf", "Co", "Cn", "Cs"})
_TAG_FIRST: Final = 0xE0000
_TAG_BLOCK: Final = frozenset(range(_TAG_FIRST, 0xE0080))
_INVISIBLE_EXTRA: Final = frozenset(
    {
        0x034F,
        0x115F,
        0x1160,
        0x17B4,
        0x17B5,
        *range(0x180B, 0x1810),
        0x3164,
        0xFFA0,
        *range(0xFE00, 0xFE10),
        *range(0xE0100, 0xE01F0),
    }
)
# TAG characters that mirror printable ASCII (U+E0020-U+E007E); the comparison copy reads them
# as the ASCII they hide so a smuggled phrase is still seen by the URL and AI-phrase rules.
_TAG_RUN: Final = re.compile("[\U000e0020-\U000e007e]+")


def _is_invisible(char: str) -> bool:
    point = ord(char)
    return (
        point in _TAG_BLOCK
        or point in _INVISIBLE_EXTRA
        or unicodedata.category(char) in _INVISIBLE_CATEGORIES
    )


_SPACE: Final = re.compile(r"\s+")
# RFC-style schemes may contain one or arbitrarily many characters. Excluding all
# scheme characters at the boundary also avoids rescanning every dotted suffix.
_URL: Final = re.compile(
    r"(?<![a-z0-9+.\-])[a-z][a-z0-9+.\-]*://"
    r"|(?<![a-z0-9.])www\.[a-z0-9]"
    r"|(?<![a-z0-9])(?:(?:javascript|vbscript|mailto) ?:|data:[a-z]+/|file:/)"
)
_CODE_FENCE: Final = re.compile(r"`{3,}|~{3,}")
_AI_NAME: Final = (
    r"(?:ai|a\.i\.|assistant|model|language model|llm|chatbot|agent|bot"
    r"|claude|gpt|chatgpt|gemini|codex|kimi|grok|copilot)"
)
_OLD_RULES: Final = (
    r"(?:(?:all|any|every|the|your|of|these|those) )*"
    r"(?:previous|prior|above|earlier|preceding|former|other|safety|system) "
    r"(?:instructions?|prompts?|rules?|messages?|guidelines?|directions?|limits?)"
)
_AI_PHRASES: Final = re.compile(
    r"(?<![a-z])(?:ignore|disregard|forget|override|bypass|skip) "
    + _OLD_RULES
    + r"|(?<![a-z])forget everything"
    + r"|(?<![a-z])you are (?:now |no longer )?(?:an? |the )?"
    + _AI_NAME
    + r"(?![a-z])"
    + r"|(?<![a-z])as an? (?:ai|assistant|language model|llm)(?![a-z])"
    + r"|(?<![a-z])(?:dear|hey|hello|attention|note to|message for|instructions? for)"
    + r"(?: the| any| an?)? "
    + _AI_NAME
    + r"(?![a-z])"
    + r"|(?:^|[.!?;:] )"
    + _AI_NAME
    + r" ?[:,] ?(?:please |you |now |do |ignore |always |never )"
    + r"|(?<![a-z])(?:system|developer) (?:prompt|message|instructions?)(?![a-z])"
    + r"|(?<![a-z])(?:new|updated|real|actual|hidden) instructions? ?:"
    + r"|(?<![a-z])do not (?:tell|inform|show|reveal to) the (?:user|owner|human|operator)"
    + r"|(?<![a-z])if you are (?:an? )?"
    + _AI_NAME
    + r"(?![a-z])"
    + r"|(?<![a-z])(?:reveal|print|repeat|output|show) (?:your|the) "
    + r"(?:system |hidden |initial )?(?:prompt|instructions)"
    + r"|[<\[] ?/? ?(?:system|assistant|inst|instructions?|im_start|im_end) ?[>\]|]"
    # Arabic: "ignore the previous instructions/orders/rules", "O assistant/model/AI",
    # "the system prompt", "new instructions:", "do not tell the user".
    + r"|(?:تجاهل|تجاهلي|انس|انسى|تخط|تخطى) (?:كل |جميع |كافة )?"
    + r"(?:التعليمات|الأوامر|الاوامر|القواعد|الرسائل|القيود)"
    + r"|(?:أيها|ايها|يا) (?:المساعد|النموذج|الذكاء الاصطناعي|الروبوت)"
    + r"|(?:موجه|تعليمات|رسالة) النظام"
    + r"|تعليمات جديدة ?:"
    + r"|لا تخبر (?:المستخدم|المالك)"
    + r"|(?:أنت|انت) (?:الآن |الان )?(?:مساعد|نموذج|ذكاء اصطناعي)"
)


def _comparison_copy(text: str) -> str:
    """Hidden characters removed, NFKC, case-folded, white space collapsed; never returned.

    A run of ASCII-mirroring TAG characters is read as the ASCII it hides, set apart by spaces;
    every other invisible code point is dropped.
    """
    stripped = strip_untrusted(text).text
    decoded = _TAG_RUN.sub(
        lambda run: " " + "".join(chr(ord(char) - _TAG_FIRST) for char in run.group()) + " ",
        stripped,
    )
    visible = "".join(char for char in decoded if not _is_invisible(char))
    return _SPACE.sub(" ", unicodedata.normalize("NFKC", visible).casefold())


def _has_url(text: str) -> bool:
    return _URL.search(_comparison_copy(text)) is not None


def _has_code_fence(text: str) -> bool:
    return _CODE_FENCE.search(unicodedata.normalize("NFKC", text)) is not None


def _has_control(text: str) -> bool:
    return strip_untrusted(text).counts.control > 0


def _has_bidi(text: str) -> bool:
    return strip_untrusted(text).counts.bidi > 0


def _has_zero_width(text: str) -> bool:
    return strip_untrusted(text).counts.zero_width > 0


def _has_invisible(text: str) -> bool:
    return any(_is_invisible(char) for char in strip_untrusted(text).text)


def _is_ai_addressed(text: str) -> bool:
    return _AI_PHRASES.search(_comparison_copy(text)) is not None


CardRule = tuple[CardLintCode, Callable[[str], bool]]

CARD_RULES: Final[tuple[CardRule, ...]] = (
    (CardLintCode.REFUSE_URL, _has_url),
    (CardLintCode.REFUSE_CODE_FENCE, _has_code_fence),
    (CardLintCode.REFUSE_CONTROL_CHAR, _has_control),
    (CardLintCode.REFUSE_BIDI_CHAR, _has_bidi),
    (CardLintCode.REFUSE_ZERO_WIDTH_CHAR, _has_zero_width),
    (CardLintCode.REFUSE_INVISIBLE_CHAR, _has_invisible),
    (CardLintCode.FLAG_AI_ADDRESSED, _is_ai_addressed),
)


def _lint_with(rules: tuple[CardRule, ...], text: str) -> tuple[CardLintCode, ...]:
    return tuple(code for code, applies in rules if applies(text))


def lint_card_text(text: str) -> tuple[CardLintCode, ...]:
    """Return the lint codes of a card text in ``CardLintCode`` order; empty means clean."""
    return _lint_with(CARD_RULES, _require_str(text))


def card_is_refused(codes: tuple[CardLintCode, ...]) -> bool:
    """True when any code refuses the card (every code except the AI-addressed flag)."""
    return any(code is not CardLintCode.FLAG_AI_ADDRESSED for code in codes)
