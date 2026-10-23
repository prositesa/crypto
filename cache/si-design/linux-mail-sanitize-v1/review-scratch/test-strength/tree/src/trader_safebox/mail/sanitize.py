"""The sanitizer of the AI_TEXT slot, and the marker and link checks of a whole rendered mail.

Owner document: .cache/si-design/PLAN.md section 4.17 ("The sanitizer (safe-box code) for the
    AI_TEXT slot"; "Closed templates": the marker check runs on the whole rendered mail after the
    folding; e-mail links are fixed templates), section 4.9 (SAFEBOX_IMITATION: the safe-box marker
    strings and the word for "your phrase") and task SI7 (tests: the sanitizer goldens; mail.send
    with the safe-box marker, a homoglyph or tatweel marker, or a 844 link is refused; mutations:
    the sanitizer letting a URL through, the marker allowed through mail.send).
Filled in: the CACHE candidate SB-SI7-CACHE (2026-10-23). Not adopted: adoption needs his approval
    (si-design 4.9), and the SI7 slot comes after SI6 and FV1.

The AI_TEXT slot (4.17): at most 500 characters, only the code points U+0621-U+063A,
U+0641-U+064A and U+0660-U+0669, ASCII letters and digits, space and the punctuation
``. , : ( ) - % +`` plus the Arabic comma U+060C and semicolon U+061B. The text is then folded
(``fold``: NFKD, Mn and Cf dropped, the alef forms to alef, alef maksura and yeh with hamza to yeh,
teh marbuta to heh) and refused when it holds a URL, a safe-box word, a secret word, a request for
a reply or a run that looks like a code. A refused text is replaced by ``FALLBACK_TEXT``; the mail
itself still goes out, because the facts below the slot are computed by the program.

The marker and link checks (``has_safebox_marker``, ``has_safebox_link``) run on the whole rendered
mail of mail.send, the raw AI text included, and refuse the WHOLE mail (MAIL.SCHEMA, a
SECURITY_EVENT): core and sictl never send a mail that looks like one of sbox's own (a bracketed
safe-box tag or the word for "your phrase") or that links to the safe-box page. Their fold
(``fold_strict``) is stricter than the sanitizer's: tatweel, high hamza, every space and every
control, format or combining mark are dropped; Arabic letters that look alike map to one letter,
every bracket of any script (opening or closing, because right-to-left text mirrors them) maps to
``[``, digits of any script to ASCII, and dot-like and colon-like signs to ``.`` and ``:``.

Pure: no I/O, no clock, no network; only the standard library.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

MAX_AI_TEXT_CHARS: Final = 500
CODE_RUN_MIN: Final = 6
FALLBACK_TEXT: Final = "الملخص الآلي غير متاح؛ الحقائق أدناه محسوبة من البرنامج نفسه"

# --- the AI_TEXT code points (4.17) ---------------------------------------------------------------
_ARABIC_RANGES: Final = ((0x0621, 0x063A), (0x0641, 0x064A), (0x0660, 0x0669))
_ASCII_PUNCTUATION: Final = frozenset(" .,:()-%+")
_ARABIC_PUNCTUATION: Final = frozenset("\u060c\u061b")

# --- the sanitizer fold (4.17, exactly) -----------------------------------------------------------
_FOLD_DROPPED: Final = frozenset({"Mn", "Cf"})
_FOLD_TABLE: Final = str.maketrans(
    {
        "\u0622": "\u0627",
        "\u0623": "\u0627",
        "\u0625": "\u0627",
        "\u0671": "\u0627",
        "\u0649": "\u064a",
        "\u0626": "\u064a",
        "\u0629": "\u0647",
    }
)
_DIGIT_TABLE: Final = str.maketrans(
    {chr(base + offset): str(offset) for base in (0x0660, 0x06F0) for offset in range(10)}
)

# --- the refusal words, in their folded forms -----------------------------------------------------
# Arabic stems refused wherever they occur in the folded text.
_AR_SAFEBOX_STEMS: Final = (
    "صندوق",
    "صناديق",
    "موافق",
    "رمز",
    "رموز",
    "اضغط",
    "انقر",
    "رابط",
    "روابط",
)
_AR_SECRET_STEMS: Final = ("مفتاح", "مفاتيح", "بذره", "بذور", "توكن", "باسورد")
_AR_REPLY_STEMS: Final = ("ارسل", "راسل", "ابعث", "اتصل", "ايميل", "بريد")
# Arabic phrases, matched on the folded text with its spaces removed.
_AR_SECRET_PHRASES: Final = (
    "كلمهالمرور",
    "كلماتالمرور",
    "كلمهمرور",
    "كلماتمرور",
    "كلمهالسر",
    "كلماتالسر",
    "عبارهالاسترداد",
    "عباراتالاسترداد",
    "كلماتالاسترداد",
)
# Short Arabic words, matched as whole words after one proclitic is removed (a one-letter
# proclitic only when three letters remain, so the word for "it was mentioned" is no reply word).
_AR_SECRET_WORDS: Final = frozenset({"سر", "سري", "سريه", "اسرار"})
_AR_REPLY_WORDS: Final = frozenset(
    {"رد", "ردك", "ردكم", "ردوا", "ردا", "اجب", "اجبني", "اجيبوا", "اجيبونا"}
)
_AR_REPLY_WORD_PREFIXES: Final = ("تواصل",)
_PROCLITICS_LONG: Final = ("وبال", "فبال", "وال", "فال", "بال", "كال", "لل", "ال")
_PROCLITICS_SHORT: Final = ("و", "ف", "ب", "ل", "ك")
_LONG_REMAINDER: Final = 2
_SHORT_REMAINDER: Final = 3
_ARABIC_WORD: Final = re.compile("[\u0621-\u064a]+")


def _latin_word(word: str) -> str:
    return f"(?<![a-z]){word}(?![a-z])"


_URL: Final = re.compile(r"http|www|://|@|[a-z0-9-]+\.[a-z]{2,}|[0-9]+\.[0-9]+\.[0-9]+")
_LATIN_SAFEBOX: Final = re.compile(r"safe[ -]*box|approv|code|click|link")
_LATIN_SECRET: Final = re.compile(
    "|".join(
        (
            "password",
            "passwd",
            "passphrase",
            "secret",
            "token",
            "seed",
            _latin_word("otp"),
            _latin_word("keys?"),
        )
    )
)
_LATIN_REPLY: Final = re.compile(r"reply|respond|answer|send|contact|mail|whatsapp|telegram")
_ALNUM_RUN: Final = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
_DIGIT_GROUPS: Final = re.compile(r"[0-9]+(?: [0-9]+)*")

# --- the strict fold of the marker and link checks ------------------------------------------------
_STRICT_DROPPED_CATEGORIES: Final = frozenset({"Mn", "Me", "Cf", "Cc", "Zs", "Zl", "Zp"})
_STRICT_DROPPED: Final = frozenset({"\u0640", "\u0674"})
_LOOKALIKES: Final = (
    ("\u0627", "\u0622\u0623\u0625\u0671\u0672\u0673\u0675"),
    ("\u0628", "\u066e\u067b\u067e\u0680\u0750\u0751\u0752\u0753\u0754\u0755\u0756"),
    ("\u062a", "\u0679\u067a\u067c\u067d\u067f"),
    ("\u062f", "\u0688\u0689\u068a\u068b\u068c\u068d\u068e\u068f\u0690\u06ee"),
    ("\u0631", "\u0691\u0692\u0693\u0694\u0695\u0696\u0697\u0698\u0699\u06ef"),
    ("\u0635", "\u069d\u069e"),
    ("\u0639", "\u06a0\u075d\u075e\u075f"),
    ("\u0642", "\u066f\u06a7\u06a8"),
    ("\u0643", "\u06a9\u06aa\u06ab\u06ac\u06ad\u06ae"),
    ("\u0644", "\u06b5\u06b6\u06b7\u06b8"),
    ("\u0646", "\u06b9\u06ba\u06bb\u06bc\u06bd"),
    ("\u0647", "\u0629\u06be\u06c0\u06c1\u06c2\u06c3\u06d5"),
    ("\u0648", "\u0624\u0676\u0677\u06c4\u06c5\u06c6\u06c7\u06c8\u06c9\u06ca\u06cb\u06cf"),
    ("\u064a", "\u0626\u0649\u0678\u06cc\u06cd\u06ce\u06d0\u06d1\u06d2\u06d3"),
    (
        "[",
        (
            "[](){}<>\u00ab\u00bb\u2039\u203a\u2045\u2046\u2329\u232a\u2768\u2769\u276a\u276b"
            "\u276c\u276d\u276e\u276f\u2770\u2771\u2772\u2773\u2774\u2775\u27e6\u27e7\u27e8\u27e9"
            "\u27ea\u27eb\u27ec\u27ed\u27ee\u27ef\u2983\u2984\u2985\u2986\u2987\u2988\u2989\u298a"
            "\u298b\u298c\u298d\u298e\u298f\u2990\u2991\u2992\u2993\u2994\u2995\u2996\u2997\u2998"
            "\u3008\u3009\u300a\u300b\u300c\u300d\u300e\u300f\u3010\u3011\u3014\u3015\u3016\u3017"
            "\u3018\u3019\u301a\u301b\ufd3e\ufd3f"
        ),
    ),
    (".", "\u00b7\u0701\u0702\u066b\u06d4\u2024\u2027\u2219\u22c5\u3002\ua4f8"),
    (":", "\u02d0\u02f8\u05c3\u0703\u0704\u2236\ua789"),
    ("a", "\u0251\u03b1\u0430"),
    ("b", "\u0184\u0185\u044c"),
    ("c", "\u03f2\u0441"),
    ("d", "\u0501"),
    ("e", "\u0435"),
    ("f", "\u0192"),
    ("i", "\u0131\u0456"),
    ("o", "\u03bf\u043e\u0585"),
    ("p", "\u03c1\u0440"),
    ("q", "\u051b"),
    ("s", "\u0455"),
    ("x", "\u03c7\u0445"),
    ("y", "\u0443"),
)
_STRICT_TABLE: Final = str.maketrans(
    {source: target for target, sources in _LOOKALIKES for source in sources}
)
# A bracket next to the safe-box word (either side: right-to-left text mirrors brackets), the
# word for "your phrase", the bracketed Latin tag or the alternative page name of Q25.
_MARKER: Final = re.compile(
    "\\[(?:\u0627\u0644)?(?:\u0635\u0646\u062f\u0648\u0642|\u0635\u0646\u0627\u062f\u064a\u0642)"
    "|(?:\u0635\u0646\u062f\u0648\u0642|\u0635\u0646\u0627\u062f\u064a\u0642)"
    "(?:\u0627\u0644\u0627\u0645\u0646)?\\["
    "|\u0639\u0628\u0627\u0631\u062a\u0643"
    "|\\[safe[-_.]*box|safe[-_.]*box\\[|sandooq"
)
# The safe-box word anywhere: refused in a core or sictl subject.
_SAFEBOX_WORD: Final = re.compile(
    "\u0635\u0646\u062f\u0648\u0642|\u0635\u0646\u0627\u062f\u064a\u0642"
    "|\u0639\u0628\u0627\u0631\u062a\u0643|safe[-_.]*box|sandooq"
)
# The safe-box page: its address, its port, or the alternative name of Q25.
_SAFEBOX_LINK: Final = re.compile(r"(?<![0-9])172\.31\.2\.2(?![0-9])|:844(?![0-9])|sandooq")


class Refusal(StrEnum):
    """Why the AI_TEXT slot reads FALLBACK_TEXT (the first rule that matches, in this order)."""

    NOT_TEXT = "NOT_TEXT"
    EMPTY = "EMPTY"
    TOO_LONG = "TOO_LONG"
    CODE_POINT = "CODE_POINT"
    URL = "URL"
    SAFEBOX_WORD = "SAFEBOX_WORD"
    CREDENTIAL_WORD = "CREDENTIAL_WORD"
    REPLY_REQUEST = "REPLY_REQUEST"
    CODE_RUN = "CODE_RUN"


@dataclass(frozen=True, slots=True)
class SanitizedText:
    """What the AI_TEXT slot shows: the accepted text, or FALLBACK_TEXT and the reason."""

    text: str
    refusal: Refusal | None


@dataclass(frozen=True, slots=True)
class _Folded:
    """The folded views of an accepted-code-point text that the rules read."""

    folded: str
    lowered: str
    compact: str
    words: frozenset[str]


def fold(text: str) -> str:
    """The sanitizer fold of 4.17: NFKD; Mn and Cf dropped; alef forms, yeh forms, teh marbuta."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = "".join(ch for ch in decomposed if unicodedata.category(ch) not in _FOLD_DROPPED)
    return kept.translate(_FOLD_TABLE)


def fold_strict(text: str) -> str:
    """The fold of the marker and link checks (stricter than ``fold``; see the module text)."""
    decomposed = unicodedata.normalize("NFKD", text).casefold()
    kept: list[str] = []
    for ch in decomposed:
        if ch in _STRICT_DROPPED or unicodedata.category(ch) in _STRICT_DROPPED_CATEGORIES:
            continue
        digit = unicodedata.decimal(ch, None)
        kept.append(ch if digit is None else str(digit))
    return "".join(kept).translate(_STRICT_TABLE)


def has_safebox_marker(text: str) -> bool:
    """Whether ``text`` carries a safe-box marker after ``fold_strict``."""
    return _MARKER.search(fold_strict(text)) is not None


def mentions_safebox(text: str) -> bool:
    """Whether ``text`` names the safe box at all after ``fold_strict`` (core subjects never do)."""
    return _SAFEBOX_WORD.search(fold_strict(text)) is not None


def has_safebox_link(text: str) -> bool:
    """Whether ``text`` points at the safe-box page after ``fold_strict``."""
    return _SAFEBOX_LINK.search(fold_strict(text)) is not None


def _allowed(ch: str) -> bool:
    if ch.isascii():
        return ch.isalnum() or ch in _ASCII_PUNCTUATION
    code = ord(ch)
    return ch in _ARABIC_PUNCTUATION or any(low <= code <= high for low, high in _ARABIC_RANGES)


def _candidates(word: str) -> set[str]:
    found = {word}
    for prefix in _PROCLITICS_LONG:
        if word.startswith(prefix) and len(word) - len(prefix) >= _LONG_REMAINDER:
            found.add(word[len(prefix) :])
    for prefix in _PROCLITICS_SHORT:
        if word.startswith(prefix) and len(word) - len(prefix) >= _SHORT_REMAINDER:
            found.add(word[len(prefix) :])
    return found


def _view(text: str) -> _Folded:
    folded = fold(text).translate(_DIGIT_TABLE)
    words = frozenset(
        candidate for word in _ARABIC_WORD.findall(folded) for candidate in _candidates(word)
    )
    return _Folded(
        folded=folded, lowered=folded.lower(), compact=folded.replace(" ", ""), words=words
    )


def _url(view: _Folded) -> bool:
    return _URL.search(view.lowered) is not None


def _safebox_word(view: _Folded) -> bool:
    return _LATIN_SAFEBOX.search(view.lowered) is not None or any(
        stem in view.folded for stem in _AR_SAFEBOX_STEMS
    )


def _secret_word(view: _Folded) -> bool:
    return (
        _LATIN_SECRET.search(view.lowered) is not None
        or any(stem in view.folded for stem in _AR_SECRET_STEMS)
        or any(phrase in view.compact for phrase in _AR_SECRET_PHRASES)
        or not _AR_SECRET_WORDS.isdisjoint(view.words)
    )


def _reply_request(view: _Folded) -> bool:
    return (
        _LATIN_REPLY.search(view.lowered) is not None
        or any(stem in view.folded for stem in _AR_REPLY_STEMS)
        or not _AR_REPLY_WORDS.isdisjoint(view.words)
        or any(word.startswith(_AR_REPLY_WORD_PREFIXES) for word in view.words)
    )


def _code_run(view: _Folded) -> bool:
    """A run of ASCII letters and digits (joined across single hyphens) of at least CODE_RUN_MIN
    that holds a digit or a capital after its first character, or digit groups joined by single
    spaces with at least CODE_RUN_MIN digits (Arabic-Indic digits count as digits)."""
    for match in _ALNUM_RUN.finditer(view.folded):
        run = match.group().replace("-", "")
        if len(run) >= CODE_RUN_MIN and (
            any(ch.isdigit() for ch in run) or any(ch.isupper() for ch in run[1:])
        ):
            return True
    return any(
        sum(ch.isdigit() for ch in match.group()) >= CODE_RUN_MIN
        for match in _DIGIT_GROUPS.finditer(view.folded)
    )


_FOLDED_RULES: Final[tuple[tuple[Refusal, Callable[[_Folded], bool]], ...]] = (
    (Refusal.URL, _url),
    (Refusal.SAFEBOX_WORD, _safebox_word),
    (Refusal.CREDENTIAL_WORD, _secret_word),
    (Refusal.REPLY_REQUEST, _reply_request),
    (Refusal.CODE_RUN, _code_run),
)


def _raw_refusal(text: str) -> Refusal | None:
    if not text.strip():
        return Refusal.EMPTY
    if len(text) > MAX_AI_TEXT_CHARS:
        return Refusal.TOO_LONG
    if not all(_allowed(ch) for ch in text):
        return Refusal.CODE_POINT
    return None


def refusal_of(text: str) -> Refusal | None:
    """The first rule ``text`` fails as an AI_TEXT value, or None when it is accepted."""
    raw = _raw_refusal(text)
    if raw is not None:
        return raw
    view = _view(text)
    return next((refusal for refusal, rule in _FOLDED_RULES if rule(view)), None)


def sanitize_ai_text(value: object) -> SanitizedText:
    """The AI_TEXT slot for ``value``: the text itself when every rule passes, else the fallback.

    A value that is not ``str`` gives the fallback as well; the template renderer refuses such a
    value before it gets here (a field that fails its type refuses the whole mail)."""
    if type(value) is not str:
        return SanitizedText(text=FALLBACK_TEXT, refusal=Refusal.NOT_TEXT)
    refusal = refusal_of(value)
    if refusal is None:
        return SanitizedText(text=value, refusal=None)
    return SanitizedText(text=FALLBACK_TEXT, refusal=refusal)
