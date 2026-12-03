"""The folding, the AI_TEXT sanitizer and the safe-box marker check (task SI7; ATK-14).

Owner document: .cache/si-design/PLAN.md 4.17 ("The sanitizer"): at most 500 characters; only the
    listed code points (U+0621-U+063A, U+0641-U+064A, U+0660-U+0669, ASCII letters and digits,
    space and the listed punctuation); before matching the text is folded (NFKD; Mn and Cf
    dropped; the hamza and madda alef forms and alef wasla to the bare alef U+0627; alef maksura
    and yeh with hamza to yeh U+064A; teh marbuta to heh U+0647); refused after folding: http,
    www, ://, @, a run of 6 or more alphanumerics that looks like a code, the secret words in
    English and Arabic, the marker tokens in Arabic and safe box, approve, code, click, link, and
    any request for a reply; on failure the slot reads the fixed fallback line. 4.17 Closed
    templates: "The marker check runs on the whole rendered mail after the folding".

``fold`` also drops the tatweel (U+0640) and maps the Cyrillic and Greek letters that look like
Latin ones, so a homoglyph or a stretched marker folds onto the plain marker it imitates.
"""

import re
import unicodedata
from typing import Final

AI_TEXT_MAX: Final = 500
FALLBACK: Final = "الملخص الآلي غير متاح؛ الحقائق أدناه محسوبة من البرنامج نفسه"
_ALLOWED_PUNCTUATION: Final = frozenset(" .\u060c,:\u061b()-%+")
_ALLOWED_RANGES: Final = ((0x0621, 0x063A), (0x0641, 0x064A), (0x0660, 0x0669))
_ALEF: Final = str.maketrans(
    {
        "\u0622": "\u0627", "\u0623": "\u0627", "\u0625": "\u0627", "\u0671": "\u0627",
        "\u0649": "\u064a", "\u0626": "\u064a", "\u0629": "\u0647",
    }
)  # fmt: skip
_LOOKALIKE: Final = str.maketrans(
    {
        "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
        "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0458": "j", "\u0455": "s",
        "\u043a": "k", "\u043c": "m", "\u0442": "t", "\u0432": "b", "\u043d": "h",
        "\u0501": "d", "\u04cf": "l", "\u03b1": "a", "\u03bf": "o", "\u03c1": "p",
        "\u03c4": "t", "\u03c5": "u", "\u03bd": "v", "\u03ba": "k", "\u03b9": "i",
        "\u03b5": "e",
    }
)  # fmt: skip
"""Cyrillic and Greek letters that look like Latin ones, mapped after case folding."""
TATWEEL: Final = "\u0640"
REFUSED_WORDS: Final = (
    "http", "www", "://", "@",
    "password", "secret", "token", "seed",
    "كلمه السر", "كلمه المرور", "الرقم السري", "توكن", "بذره", "مفتاح خاص",
    "صندوق", "موافق", "رمز", "اضغط", "رابط",
    "safe box", "safebox", "approve", "code", "click", "link",
    "reply", "respond", "رد علي", "اجب", "ارسل لي", "راسلني",
)  # fmt: skip
"""Matched against the folded text (Latin lower-cased); the Arabic forms are already folded."""
MARKERS: Final = ("الصندوق الامن", "صندوق", "safe box", "safebox", "172.31.2.2", ":844")
"""What only sbox's own mails may carry: the safe-box name and a link to the page on tcp/844."""
_CODE_RUN: Final = re.compile("[a-z0-9\u0660-\u0669]{6,}")
_DIGIT: Final = re.compile("[0-9\u0660-\u0669]")


def fold(text: str) -> str:
    """NFKD; Mn, Cf and the tatweel dropped; alef and yeh forms folded; look-alikes mapped."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = "".join(
        ch for ch in decomposed if ch != TATWEEL and unicodedata.category(ch) not in {"Mn", "Cf"}
    )
    return unicodedata.normalize("NFC", kept).translate(_ALEF).casefold().translate(_LOOKALIKE)


def _allowed(ch: str) -> bool:
    code = ord(ch)
    return (
        any(low <= code <= high for low, high in _ALLOWED_RANGES)
        or (ch.isascii() and ch.isalnum())
        or ch in _ALLOWED_PUNCTUATION
    )


def refused_after_folding(folded: str) -> bool:
    """A secret word, a link, a marker token, a reply request or a code-like run."""
    if any(word in folded for word in REFUSED_WORDS):
        return True
    return any(_DIGIT.search(run.group()) for run in _CODE_RUN.finditer(folded))


def sanitize(text: str) -> str:
    """The AI_TEXT slot as sent: the text itself, or the fixed fallback line."""
    if len(text) > AI_TEXT_MAX or not all(_allowed(ch) for ch in text):
        return FALLBACK
    return FALLBACK if refused_after_folding(fold(text)) else text


def carries_marker(rendered: str) -> bool:
    """The whole rendered mail, folded, names the safe box or links to its page."""
    folded = fold(rendered)
    return any(marker in folded for marker in MARKERS)
