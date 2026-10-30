"""The folding, the AI_TEXT sanitizer and the safe-box marker check (task SI7; ATK-14).

Owner document: .cache/si-design/PLAN.md 4.17 ("The sanitizer"): at most 500 characters; only the
    listed code points; before matching the text is folded (NFKD; Mn and Cf dropped; آ أ إ ٱ to ا;
    ى and ئ to ي; ة to ه); refused after folding: http, www, ://, @, a run of 6 or more
    alphanumerics that looks like a code, the secret words in English and Arabic, the tokens
    صندوق موافق رمز اضغط رابط and safe box, approve, code, click, link, and any request for a
    reply; on failure the slot reads the fixed fallback line. 4.17 Closed templates: "The marker
    check runs on the whole rendered mail after the folding".

``fold`` also drops the tatweel (U+0640) and maps the Cyrillic and Greek letters that look like
Latin ones, so a homoglyph or a stretched marker folds onto the plain marker it imitates.
"""

import re
import unicodedata
from typing import Final

AI_TEXT_MAX: Final = 500
FALLBACK: Final = "الملخص الآلي غير متاح؛ الحقائق أدناه محسوبة من البرنامج نفسه"
_ALLOWED_PUNCTUATION: Final = frozenset(" .،,:؛()-%+")
_ALEF: Final = str.maketrans({"آ": "ا", "أ": "ا", "إ": "ا", "ٱ": "ا", "ى": "ي", "ئ": "ي", "ة": "ه"})
_LOOKALIKE: Final = str.maketrans(
    {
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i",
        "ј": "j", "ѕ": "s", "к": "k", "м": "m", "т": "t", "в": "b", "н": "h", "ԁ": "d",
        "ӏ": "l", "α": "a", "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "ν": "v", "κ": "k",
        "ι": "i", "ε": "e",
    }
)  # fmt: skip
TATWEEL: Final = "ـ"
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
_CODE_RUN: Final = re.compile(r"[a-z0-9٠-٩]{6,}")
_DIGIT: Final = re.compile(r"[0-9٠-٩]")


def fold(text: str) -> str:
    """NFKD; Mn, Cf and the tatweel dropped; alef and yeh forms folded; look-alikes mapped."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = "".join(
        ch
        for ch in decomposed
        if ch != TATWEEL and unicodedata.category(ch) not in {"Mn", "Cf"}
    )
    return unicodedata.normalize("NFC", kept).translate(_ALEF).casefold().translate(_LOOKALIKE)


def _allowed(ch: str) -> bool:
    code = ord(ch)
    return (
        0x0621 <= code <= 0x063A
        or 0x0641 <= code <= 0x064A
        or 0x0660 <= code <= 0x0669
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
