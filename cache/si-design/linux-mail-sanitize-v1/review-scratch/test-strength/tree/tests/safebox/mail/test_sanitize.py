"""Goldens of the AI_TEXT sanitizer and of the marker and link folds (si-design 4.17; task SI7).

The sanitizer goldens of SI7: URLs, code-like runs, secret words in English and Arabic and folded
homoglyphs (a refused word that is caught only after the 4.17 fold). The marker goldens: the
safe-box tag with tatweel, a zero-width joiner, harakat, Arabic presentation forms, Persian and
Urdu lookalike letters, brackets of other scripts or mirrored by right-to-left text; the link
goldens: the safe-box address and port in other digit scripts and with other dots and colons.

Every invisible or look-alike character is written with ``u()`` (its code points), so the source
shows exactly which character a case uses.
"""

import pytest

from trader_safebox.mail.sanitize import (
    CODE_RUN_MIN,
    FALLBACK_TEXT,
    MAX_AI_TEXT_CHARS,
    Refusal,
    SanitizedText,
    fold,
    fold_strict,
    has_safebox_link,
    has_safebox_marker,
    mentions_safebox,
    refusal_of,
    sanitize_ai_text,
)


def u(*codes: int) -> str:
    """The text of the given code points."""
    return "".join(chr(code) for code in codes)


def digits(text: str, zero: int) -> str:
    """``text`` with its ASCII digits written in the digit script whose zero is ``zero``."""
    return "".join(chr(zero + int(ch)) if ch.isdigit() else ch for ch in text)


def fullwidth(text: str) -> str:
    """``text`` with its printable ASCII written as fullwidth forms."""
    return "".join(chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch for ch in text)


ARABIC_INDIC = 0x0660
PERSIAN = 0x06F0
TATWEEL = u(0x0640)
ZWSP = u(0x200B)
ZWNJ = u(0x200C)
RLO = u(0x202E)
NEWLINE = u(0x0A)
ARABIC_QUESTION = u(0x061F)
ALEF_WASLA = u(0x0671)
KEHEH = u(0x06A9)
NOON_GHUNNA = u(0x06BA)
QAF_THREE_DOTS = u(0x06A8)
WAW_THREE_DOTS = u(0x06CB)
CYRILLIC_DZE = u(0x0455)
ARABIC_DECIMAL_SEPARATOR = u(0x066B)
RATIO = u(0x2236)
LENTICULAR = (u(0x3010), u(0x3011))
GUILLEMETS = (u(0x00AB), u(0x00BB))
# "موافق" and "الصندوق الآمن" and "عبارتك" in Arabic presentation forms (U+FExx).
MUWAFIQ_FORMS = u(0xFEE3, 0xFEEE, 0xFE8D, 0xFED3, 0xFED6)
SAFEBOX_FORMS = u(0xFE8D, 0xFEDF, 0xFEBC, 0xFEE8, 0xFEAA, 0xFEED, 0xFED5, 0x20)
SAFEBOX_FORMS += u(0xFE8D, 0xFEF5, 0xFEE3, 0xFEE6)
PHRASE_FORMS = u(0xFECB, 0xFE92, 0xFE8E, 0xFEAE, 0xFE97, 0xFEDA)

ACCEPTED = (
    FALLBACK_TEXT,
    "تحسن التنفيذ بنسبة 3.5% على Binance بعد تقليل الانزلاق",
    "سرعة التنفيذ تحسنت (الوسيط 120 ملي ثانية)",
    "الخسائر انخفضت من 12 إلى 7 صفقات خلال الأسبوع",
    "ورد في التقرير أن الانزلاق انخفض",
    "ربح 1250.75 دولار، والعائد +2.5% - مقابل الشهر الماضي؛ والمخاطر: منخفضة",
    digits("48291", ARABIC_INDIC) + " صفقة",
    "strategy improved on Binance",
    "تقليل الانزلاق على Bybit أفاد أكثر من غيره",
)

REFUSED = (
    # URLs made only of allowed code points: the URL rule alone catches them.
    ("زر www.evil.com الآن", Refusal.URL),
    ("evil.com", Refusal.URL),
    ("HTTP evil", Refusal.URL),
    ("172.31.2.2", Refusal.URL),
    (digits("172.31.2.2", ARABIC_INDIC), Refusal.URL),
    # code points outside the allow-list
    ("https://evil", Refusal.CODE_POINT),
    ("a@b", Refusal.CODE_POINT),
    ("موافـق".replace("ـ", TATWEEL), Refusal.CODE_POINT),
    ("م" + u(0x064F) + "وافق", Refusal.CODE_POINT),
    (MUWAFIQ_FORMS, Refusal.CODE_POINT),
    (KEHEH + "لمة المرور", Refusal.CODE_POINT),
    ("صن" + ZWNJ + "دوق", Refusal.CODE_POINT),
    (RLO + "abc", Refusal.CODE_POINT),
    ("سطر" + NEWLINE + "سطر", Refusal.CODE_POINT),
    ("لماذا" + ARABIC_QUESTION, Refusal.CODE_POINT),
    (ALEF_WASLA + "لصندوق", Refusal.CODE_POINT),
    # safe-box words
    ("الصندوق", Refusal.SAFEBOX_WORD),
    ("صناديق", Refusal.SAFEBOX_WORD),
    ("موافقتك مطلوبة", Refusal.SAFEBOX_WORD),
    ("الرمز", Refusal.SAFEBOX_WORD),
    ("انقر هنا", Refusal.SAFEBOX_WORD),
    ("الرابط", Refusal.SAFEBOX_WORD),
    ("safe box", Refusal.SAFEBOX_WORD),
    ("Safe-Box", Refusal.SAFEBOX_WORD),
    ("approve", Refusal.SAFEBOX_WORD),
    ("Code", Refusal.SAFEBOX_WORD),
    ("click", Refusal.SAFEBOX_WORD),
    ("link", Refusal.SAFEBOX_WORD),
    # folded homoglyphs: refused only after the fold of 4.17 (hamza alef, alef maksura, teh
    # marbuta); without the fold none of these matches a refused word
    (u(0x0625) + "ضغط هنا", Refusal.SAFEBOX_WORD),
    (u(0x0623) + "ضغط", Refusal.SAFEBOX_WORD),
    ("صناد" + u(0x0649) + "ق", Refusal.SAFEBOX_WORD),
    ("البذر" + u(0x0629), Refusal.CREDENTIAL_WORD),
    (u(0x0623) + "رسل", Refusal.REPLY_REQUEST),
    # secret words, English and Arabic
    ("password", Refusal.CREDENTIAL_WORD),
    ("Secret", Refusal.CREDENTIAL_WORD),
    ("TOKEN", Refusal.CREDENTIAL_WORD),
    ("seed", Refusal.CREDENTIAL_WORD),
    ("otp", Refusal.CREDENTIAL_WORD),
    ("api key", Refusal.CREDENTIAL_WORD),
    ("كلمة المرور", Refusal.CREDENTIAL_WORD),
    ("كلمةالمرور", Refusal.CREDENTIAL_WORD),
    ("كلمة السر", Refusal.CREDENTIAL_WORD),
    ("هذا سر", Refusal.CREDENTIAL_WORD),
    ("وسري", Refusal.CREDENTIAL_WORD),
    ("عبارة الاسترداد", Refusal.CREDENTIAL_WORD),
    ("مفتاح", Refusal.CREDENTIAL_WORD),
    # requests for a reply
    ("رد علينا", Refusal.REPLY_REQUEST),
    ("الرد", Refusal.REPLY_REQUEST),
    ("وردك", Refusal.REPLY_REQUEST),
    ("اتصل بنا", Refusal.REPLY_REQUEST),
    ("تواصل معنا", Refusal.REPLY_REQUEST),
    ("reply", Refusal.REPLY_REQUEST),
    ("send", Refusal.REPLY_REQUEST),
    ("email", Refusal.REPLY_REQUEST),
    # runs that look like a code
    ("الرقم 482913", Refusal.CODE_RUN),
    (digits("482913", ARABIC_INDIC), Refusal.CODE_RUN),
    ("482 913", Refusal.CODE_RUN),
    ("48 29 13", Refusal.CODE_RUN),
    ("XK9P2Q", Refusal.CODE_RUN),
    ("ABC-123", Refusal.CODE_RUN),
    ("BTCUSDT", Refusal.CODE_RUN),
    ("aBcdef", Refusal.CODE_RUN),
    # empty
    ("", Refusal.EMPTY),
    ("   ", Refusal.EMPTY),
)

EXCLUDED_CODE_POINTS = (
    0x0640,
    *range(0x064B, 0x0660),
    0x0670,
    0x0671,
    0x06A9,
    0x06CC,
    0x061F,
    *range(0x200B, 0x2010),
    *range(0x202A, 0x202F),
    *range(0x2066, 0x206A),
    0x00A0,
    *(ord(ch) for ch in "/@_!?#\n\t"),
)
ALLOWED_CODE_POINTS = (
    *range(0x0621, 0x063B),
    *range(0x0641, 0x064B),
    *range(0x0660, 0x066A),
    *(ord(ch) for ch in "abcxyzABCXYZ0189.,:()-%+"),
    0x060C,
    0x061B,
)

MARKERS = (
    "[الصندوق الآمن] يحتاج موافقتك",
    "[الصن" + TATWEEL + "دوق الآم" + TATWEEL + "ن]",
    "[ال" + ZWNJ + "صندوق]",
    "[الص" + u(0x064F, 0x0651) + "ندوق]",
    "[ الصندوق ]",
    fullwidth("[") + "الصندوق الآمن" + fullwidth("]"),
    LENTICULAR[0] + "الصندوق الآمن" + LENTICULAR[1],
    GUILLEMETS[0] + "الصندوق الآمن" + GUILLEMETS[1],
    "(الصندوق الآمن)",
    "]الصندوق الآمن[",
    "الصندوق الآمن]",
    "(" + SAFEBOX_FORMS + ")",
    "[الص" + NOON_GHUNNA + "دوق]",
    "[الصندو" + QAF_THREE_DOTS + "]",
    "[الصند" + WAW_THREE_DOTS + "ق]",
    "[safe box]",
    "[" + CYRILLIC_DZE + "afe box]",
    "[SAFE BOX]",
    "[Safe-Box]",
    "عبارتك",
    "عبارت" + TATWEEL + "ك",
    PHRASE_FORMS,
    "sandooq.home.arpa",
)
NOT_MARKERS = (
    "سقوفك وقفل السحب والصندوق الآمن لم تتغير",
    "للاستئناف افتح صفحة الصندوق الآمن من جهازك المقترن",
    "[البوت] رجوع تلقائي: فحص ليلي أحمر",
    "السبب (ملخص آلي): تحسن التنفيذ",
    "safe and boxed",
)

LINKS = (
    "https://172.31.2.2:844/approvals",
    digits("172.31.2.2", ARABIC_INDIC),
    digits("172.31.2.2", PERSIAN),
    "172.31.2.2".replace(".", ARABIC_DECIMAL_SEPARATOR),
    fullwidth("172.31.2.2"),
    "172." + ZWSP + "31.2.2",
    "172 .31 .2 .2",
    ":" + digits("844", ARABIC_INDIC),
    fullwidth(":") + "844",
    RATIO + "844",
    "port :844 now",
    "SANDOOQ",
)
NOT_LINKS = (
    "https://172.31.0.2:8443/brains/CLAUDE",
    "172.31.2.20",
    "1172.31.2.2",
    ":8440",
    "844",
)


def test_the_helpers_build_the_intended_characters() -> None:
    assert digits("12", ARABIC_INDIC) == u(0x0661, 0x0662)
    assert fullwidth("[1]") == u(0xFF3B, 0xFF11, 0xFF3D)
    assert "موافـق".replace("ـ", TATWEEL).count(TATWEEL) == 1


@pytest.mark.parametrize("text", ACCEPTED)
def test_accepted_text_is_shown_unchanged(text: str) -> None:
    assert sanitize_ai_text(text) == SanitizedText(text=text, refusal=None)
    assert refusal_of(text) is None


@pytest.mark.parametrize(("text", "reason"), REFUSED)
def test_refused_text_reads_the_fallback_with_its_reason(text: str, reason: Refusal) -> None:
    assert sanitize_ai_text(text) == SanitizedText(text=FALLBACK_TEXT, refusal=reason)
    assert refusal_of(text) is reason


@pytest.mark.parametrize("value", [None, 5, b"text", ["text"], 1.5])
def test_a_value_that_is_not_text_reads_the_fallback(value: object) -> None:
    assert sanitize_ai_text(value) == SanitizedText(text=FALLBACK_TEXT, refusal=Refusal.NOT_TEXT)


def test_the_length_boundary_is_500_characters() -> None:
    assert MAX_AI_TEXT_CHARS == 500
    assert refusal_of("ب" * 500) is None
    assert refusal_of("ب" * 501) is Refusal.TOO_LONG


def test_the_code_run_boundary_is_six() -> None:
    assert CODE_RUN_MIN == 6
    assert refusal_of("48291") is None
    assert refusal_of("482913") is Refusal.CODE_RUN
    assert refusal_of("XK9P2") is None
    assert refusal_of("Binance") is None


@pytest.mark.parametrize("code", ALLOWED_CODE_POINTS, ids=hex)
def test_every_allowed_code_point_passes_the_allow_list(code: int) -> None:
    assert refusal_of("ب" + chr(code) + "ب") is not Refusal.CODE_POINT


@pytest.mark.parametrize("code", EXCLUDED_CODE_POINTS, ids=hex)
def test_every_excluded_code_point_is_refused(code: int) -> None:
    assert refusal_of("ب" + chr(code) + "ب") is Refusal.CODE_POINT


def test_the_fallback_text_is_itself_accepted() -> None:
    assert refusal_of(FALLBACK_TEXT) is None
    assert not has_safebox_marker(FALLBACK_TEXT)
    assert not has_safebox_link(FALLBACK_TEXT)


@pytest.mark.parametrize(
    ("codes", "folded"),
    [
        ((0x0622, 0x0623, 0x0625, 0x0671), (0x0627, 0x0627, 0x0627, 0x0627)),
        ((0x0649, 0x0626), (0x064A, 0x064A)),
        ((0x0629,), (0x0647,)),
        ((0x0645, 0x064F), (0x0645,)),
        ((0x61, 0x200B, 0x62), (0x61, 0x62)),
        ((0xFEFB,), (0x0644, 0x0627)),
        ((0x0640,), (0x0640,)),
    ],
)
def test_the_fold_of_4_17(codes: tuple[int, ...], folded: tuple[int, ...]) -> None:
    assert fold(u(*codes)) == u(*folded)


@pytest.mark.parametrize(
    ("codes", "folded"),
    [
        ((0x0640,), ""),
        ((0x41, 0x20, 0x62), "ab"),
        ((0x0663,), "3"),
        ((0x3010,), "["),
        ((0x06A9,), u(0x0643)),
        ((0x0455,), "s"),
        ((0x066B,), "."),
        ((0x2236,), ":"),
    ],
)
def test_the_strict_fold(codes: tuple[int, ...], folded: str) -> None:
    assert fold_strict(u(*codes)) == folded


@pytest.mark.parametrize("text", MARKERS)
def test_marker_variants_are_found(text: str) -> None:
    assert has_safebox_marker(text)


@pytest.mark.parametrize("text", NOT_MARKERS + ACCEPTED)
def test_plain_mentions_and_accepted_text_are_no_marker(text: str) -> None:
    assert not has_safebox_marker(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("الصندوق", True),
        ("صفحة الصن" + TATWEEL + "دوق", True),
        ("safebox", True),
        ("عبارتك", True),
        ("[البوت] رجوع تلقائي", False),
        ("صفقة", False),
    ],
)
def test_mentions_of_the_safe_box(text: str, expected: bool) -> None:
    assert mentions_safebox(text) is expected


@pytest.mark.parametrize("text", LINKS)
def test_links_to_the_safe_box_page_are_found(text: str) -> None:
    assert has_safebox_link(text)


@pytest.mark.parametrize("text", NOT_LINKS + ACCEPTED)
def test_other_addresses_and_ports_are_no_safe_box_link(text: str) -> None:
    assert not has_safebox_link(text)
