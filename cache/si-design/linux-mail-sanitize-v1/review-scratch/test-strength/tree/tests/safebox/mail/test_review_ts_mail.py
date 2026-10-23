"""Reviewer's proposed tests (test strength, SB-SI7-CACHE). Each block names the mutant it kills.

Not part of the packet; run only in review-scratch against the packet's sources.
"""

import pytest

from trader_safebox.mail.core_budget import CoreMailActor
from trader_safebox.mail.sanitize import (
    FALLBACK_TEXT,
    Refusal,
    SanitizedText,
    has_safebox_link,
    has_safebox_marker,
    refusal_of,
    sanitize_ai_text,
)
from trader_safebox.mail.templates import (
    PAIRING_TABLE_FIELDS,
    RESERVED_FIELD_NAMES,
    MailSchemaError,
    MailSchemaReason,
    TemplateTableError,
    load_template_table,
    parse_template_table,
    render_mail_send,
    render_own,
)


def u(*codes: int) -> str:
    return "".join(chr(code) for code in codes)


TABLE = load_template_table()

# --- the allow-list, exactly 4.17 (S01, S02, S03 and any other range mutant) ---------------------
SPEC_ALLOWED = frozenset(
    [chr(c) for c in range(0x0621, 0x063B)]
    + [chr(c) for c in range(0x0641, 0x064B)]
    + [chr(c) for c in range(0x0660, 0x066A)]
    + list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,:()-%+")
    + [chr(0x060C), chr(0x061B)]
)


def test_the_allow_list_is_exactly_the_4_17_set_over_the_bmp() -> None:
    wrong = [
        hex(code)
        for code in range(0x10000)
        if (refusal_of(u(0x0628, code, 0x0628)) is Refusal.CODE_POINT) == (chr(code) in SPEC_ALLOWED)
    ]
    assert wrong == []


# --- word lists (S04-S21, S22) -------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("الرموز", Refusal.SAFEBOX_WORD),
        ("الروابط", Refusal.SAFEBOX_WORD),
        ("مفاتيح", Refusal.CREDENTIAL_WORD),
        ("البذور", Refusal.CREDENTIAL_WORD),
        ("توكن", Refusal.CREDENTIAL_WORD),
        ("باسورد", Refusal.CREDENTIAL_WORD),
        ("كلمات المرور", Refusal.CREDENTIAL_WORD),
        ("كلمة مرور", Refusal.CREDENTIAL_WORD),
        (u(0x0623) + "سرار", Refusal.CREDENTIAL_WORD),
        ("معلومات سرية", Refusal.CREDENTIAL_WORD),
        ("والسر", Refusal.CREDENTIAL_WORD),
        ("passphrase", Refusal.CREDENTIAL_WORD),
        ("passwd", Refusal.CREDENTIAL_WORD),
        ("البريد", Refusal.REPLY_REQUEST),
        (u(0x0625) + "يميل", Refusal.REPLY_REQUEST),
        ("راسلنا", Refusal.REPLY_REQUEST),
        ("ابعث لنا", Refusal.REPLY_REQUEST),
        (u(0x0623) + "جب", Refusal.REPLY_REQUEST),
        ("respond", Refusal.REPLY_REQUEST),
        ("answer", Refusal.REPLY_REQUEST),
        ("contact", Refusal.REPLY_REQUEST),
        ("whatsapp", Refusal.REPLY_REQUEST),
        ("telegram", Refusal.REPLY_REQUEST),
        # URL, safe-box word and code-run rules (S23, S24, S25, S26, S28)
        ("www evil", Refusal.URL),
        ("evil.sa", Refusal.URL),
        ("1.2.3", Refusal.URL),
        ("safebox", Refusal.SAFEBOX_WORD),
        ("SafeBox", Refusal.SAFEBOX_WORD),
        ("abc123", Refusal.CODE_RUN),
        ("x9k2p7", Refusal.CODE_RUN),
    ],
)
def test_more_refusal_goldens(text: str, reason: Refusal) -> None:
    assert refusal_of(text) is reason


@pytest.mark.parametrize("text", ["monkey hotpot", "AB-12C"])
def test_word_boundaries_and_hyphens_do_not_over_refuse(text: str) -> None:
    # S22 (otp/key without word boundaries), S29 (the hyphen counted in a run's length)
    assert refusal_of(text) is None


def test_a_str_subclass_is_not_text() -> None:
    class Sneaky(str):
        __slots__ = ()

    assert sanitize_ai_text(Sneaky("abc")) == SanitizedText(FALLBACK_TEXT, Refusal.NOT_TEXT)  # S56


# --- the strict fold and the marker (S30-S53, S55) ----------------------------------------------
TAB = u(0x09)
MORE_MARKERS = (
    "ع" + u(0x0674) + "بارتك",  # S30 high hamza dropped
    "[" + TAB + "الصندوق" + TAB + "]",  # S31 Cc dropped
    "[" + u(0x20DD) + "الصندوق" + u(0x20DD) + "]",  # S32 Me dropped
    "[" + u(0x2028) + "الصندوق" + u(0x2029) + "]",  # S33 Zl/Zp dropped
    "عب" + u(0x0672) + "رتك",  # S34 alef row
    "ع" + u(0x067B) + "ارتك",  # S35 beh row
    "عبار" + u(0x0679) + "ك",  # S36 teh row
    "[الصن" + u(0x0688) + "وق]",  # S37 dal row
    "عبا" + u(0x0691) + "تك",  # S38 reh row
    "[ال" + u(0x069D) + "ندوق]",  # S39 sad row
    u(0x06A0) + "بارتك",  # S40 ain row
    "[صناد" + u(0x06CC) + "ق]",  # S41 yeh row
    "[s" + u(0x0430) + "fe box]",  # S42 Latin a row
    "sand" + u(0x043E) + "oq",  # S43 Latin o row
    "[saf" + u(0x0435) + " box]",  # S44 Latin e row
    "[safe bo" + u(0x0445) + "]",  # S45 Latin x row
    u(0xFD3E) + "الصندوق الآمن" + u(0xFD3F),  # S46 ornate parentheses
    "<الصندوق الآمن>",  # S47
    "{الصندوق الآمن}",  # S48
    "[الصندوق الآمن يحتاج موافقتك",  # S50, S51: only an opening bracket
    "[" + u(0x0671) + "لصندوق الآمن يحتاج",  # S34 one-sided alef wasla
    "[safe box يحتاج",  # S52: Latin, opening bracket only
    "يحتاج safe box]",  # S53: Latin, closing bracket only
    "[صناديق]",  # S55
)


@pytest.mark.parametrize("text", MORE_MARKERS)
def test_more_marker_variants_are_found(text: str) -> None:
    assert has_safebox_marker(text)


def test_an_arabic_full_stop_ip_is_a_safe_box_link() -> None:
    dot = u(0x06D4)
    assert has_safebox_link("172" + dot + "31" + dot + "2" + dot + "2")  # S49


# --- mail.send: the whole mail, not only the AI slot (T02) --------------------------------------
def test_a_marker_outside_the_ai_slot_refuses_mail_send() -> None:
    fields = {"venue": "OKX", "symbol": "SANDOOQ", "seconds": "12"}
    with pytest.raises(MailSchemaError) as info:
        render_mail_send(TABLE, CoreMailActor.CORE, "CORE_UNPROTECTED", fields, include_amounts=True)
    assert info.value.reason is MailSchemaReason.MARKER


# --- value shapes (T03, T04, T05, T15, T16, T20) ------------------------------------------------
@pytest.mark.parametrize(
    "masked",
    ["AbCdEfGhWxYz", "AbCd***WxYzz", "AbCd*****xYz", "AbCdEfGh****", "AbCd****WxY", "AbCd****WxYz0"],
)
def test_an_unmasked_or_malformed_key_id_is_refused(masked: str) -> None:
    fields = {"key_action": "CONNECT", "venue": "BYBIT", "masked_key": masked, "at": "2026-10-23T09:15:00Z"}
    with pytest.raises(MailSchemaError) as info:
        render_own(TABLE, "SB_KEY_RECEIPT", fields, include_amounts=True)
    assert info.value.reason is MailSchemaReason.BAD_VALUE


def test_an_uppercase_fingerprint_is_refused() -> None:
    fields = {
        "approval_kind": "SAFEBOX_RELEASE",
        "fingerprint8": "1A2B3C4D",
        "change_origin": "BOT",
        "expires_at": "2026-11-22T10:00:00Z",
    }
    with pytest.raises(MailSchemaError) as info:
        render_own(TABLE, "SB_APPROVAL_NEEDED", fields, include_amounts=True)
    assert info.value.reason is MailSchemaReason.BAD_VALUE


@pytest.mark.parametrize(
    ("template_id", "fields"),
    [
        ("CORE_DISK_LOW", {"free_gib": "9."}),
        ("CORE_DISK_LOW", {"free_gib": "1" + "0" * 18}),
        ("CORE_UNPROTECTED", {"venue": "OKX", "symbol": "BTCUSDT", "seconds": "1" + "0" * 10}),
        ("CORE_UNPROTECTED", {"venue": "OKX", "symbol": "A" * 33, "seconds": "1"}),
    ],
)
def test_value_bounds_are_pinned(template_id: str, fields: dict[str, str]) -> None:
    with pytest.raises(MailSchemaError) as info:
        render_mail_send(TABLE, CoreMailActor.CORE, template_id, fields, include_amounts=True)
    assert info.value.reason is MailSchemaReason.BAD_VALUE


# --- the loader (T01, T06-T10, T17-T19, T21) ----------------------------------------------------
BASE = """format = 1
footer = "تذييل ثابت"

[templates.CORE_TEST]
origin = "CORE"
urgency = "NORMAL"
subject = "[البوت] اختبار: {venue}"
lines = ["المنصة: {venue}، العملة: {symbol}"]
links = [{ label = "البوابة", url = "https://172.31.0.2:8443/x/{symbol}" }]

[templates.CORE_TEST.fields.venue]
kind = "ENUM"
values = { BINANCE = "Binance" }

[templates.CORE_TEST.fields.symbol]
kind = "ID"
id = "SYMBOL"
"""
SI_LINK_ONLY = """format = 1
footer = "تذييل ثابت"

[templates.SI_WEEKLY_REPORT]
origin = "SICTL"
urgency = "NORMAL"
subject = "[البوت] تقرير"
lines = ["ملخص"]
links = [{ label = "x", url = "https://172.31.0.2:8443/{what}" }]

[templates.SI_WEEKLY_REPORT.fields.what]
kind = "AI_TEXT"
"""


def edit(base: str, *changes: tuple[str, str]) -> bytes:
    text = base
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text.encode("utf-8")


def extra(body: str, *more: tuple[str, str]) -> bytes:
    return edit(
        BASE + f"\n[templates.CORE_TEST.fields.extra]\n{body}\n",
        ('lines = ["', 'lines = ["المزيد: {extra}", "'),
        *more,
    )


MORE_REFUSED_TABLES = {
    "T01 AI_TEXT used only in a link": SI_LINK_ONLY.encode("utf-8"),
    "T01 a UTC field in a link": extra('kind = "UTC"', ("/x/{symbol}", "/x/{extra}/{symbol}")),
    "T06 a 844 link in a core subject": edit(BASE, ("[البوت] اختبار", "[البوت] 172.31.2.2:844 اختبار")),
    "T07 the marker in a core link label": edit(BASE, ('label = "البوابة"', 'label = "[الصندوق الآمن]"')),
    "T08 the Q25 name in a core link path": edit(BASE, ("/x/{symbol}", "/sandooq/{symbol}")),
    "T09 a placeholder in a link label": edit(BASE, ('label = "البوابة"', 'label = "البوابة {venue}"')),
    "T10 a repeated condition field": edit(
        BASE, ('urgency = "NORMAL"', 'urgency = "URGENT"\ncondition = ["venue", "venue"]')
    ),
    "T17 an empty constant": edit(BASE, ('label = "البوابة"', 'label = ""')),
    "T18 a line separator in a constant": edit(BASE, ("المنصة:", "المنصة" + u(0x2028))),
    "T18 a private-use character in a constant": edit(BASE, ("المنصة:", "المنصة" + u(0xE000))),
    "T19 a money flag that is not a boolean": extra('kind = "DECIMAL"\nmoney = "yes"'),
    "T21 the safe box named in a core subject without a bracket": edit(
        BASE, ("[البوت] اختبار", "[البوت] اختبار الصندوق")
    ),
}


@pytest.mark.parametrize("case", sorted(MORE_REFUSED_TABLES))
def test_more_tables_that_break_a_rule_are_refused(case: str) -> None:
    with pytest.raises(TemplateTableError):
        parse_template_table(MORE_REFUSED_TABLES[case])


# --- the frozen field sets, pinned exactly (T11, T12) -------------------------------------------
def test_the_pairing_and_reserved_field_sets_are_pinned() -> None:
    assert PAIRING_TABLE_FIELDS == frozenset(
        {
            "display_id",
            "pair_id",
            "pre_pair_token",
            "pre_pair_token_sha256",
            "device_cookie",
            "cookie",
            "cookie_sha256",
            "csrf_token",
            "phrase",
        }
    )
    assert RESERVED_FIELD_NAMES == frozenset(
        {
            "address", "recipient", "recipients", "to", "cc", "bcc", "from", "sender",
            "reply_to", "host", "smtp_host", "port", "smtp_port", "subject", "urgency",
            "template_id", "include_amounts", "condition_key", "link", "url", "footer",
        }
    )  # fmt: skip
