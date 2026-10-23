"""Reviewer's round-2 proposed tests (test strength, SB-SI7-CACHE). Each block names its mutant.

Not part of the packet; run only in review scratch against the packet's sources.
"""

import pytest

from trader_safebox.mail.core_budget import CoreMailActor
from trader_safebox.mail.sanitize import (
    Refusal,
    fold_strict,
    has_safebox_link,
    has_safebox_marker,
    refusal_of,
)
from trader_safebox.mail.templates import (
    MailSchemaError,
    MailSchemaReason,
    TemplateTable,
    TemplateTableError,
    load_template_table,
    parse_template_table,
    render_mail_send,
)


def u(*codes: int) -> str:
    return "".join(chr(code) for code in codes)


TABLE = load_template_table()


# --- every remaining refusal-list entry has a golden (W01-W21) -----------------------------------
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("كلمات مرور", Refusal.CREDENTIAL_WORD),  # W01
        ("كلماتالسر", Refusal.CREDENTIAL_WORD),  # W02 (with a space the word rule also catches it)
        ("عبارات الاسترداد", Refusal.CREDENTIAL_WORD),  # W03
        ("كلمات الاسترداد", Refusal.CREDENTIAL_WORD),  # W04
        ("ننتظر ردكم", Refusal.REPLY_REQUEST),  # W05
        ("ردوا علينا", Refusal.REPLY_REQUEST),  # W06
        ("نريد ردا", Refusal.REPLY_REQUEST),  # W07
        ("اجبني", Refusal.REPLY_REQUEST),  # W08
        (u(0x0623) + "جيبوا", Refusal.REPLY_REQUEST),  # W09
        (u(0x0623) + "جيبونا", Refusal.REPLY_REQUEST),  # W10
        ("وبالسر", Refusal.CREDENTIAL_WORD),  # W11
        ("فبالسر", Refusal.CREDENTIAL_WORD),  # W12
        ("فالسر", Refusal.CREDENTIAL_WORD),  # W13
        ("بالسر", Refusal.CREDENTIAL_WORD),  # W14
        ("كالسر", Refusal.CREDENTIAL_WORD),  # W15
        ("للسر", Refusal.CREDENTIAL_WORD),  # W16
        ("فسري", Refusal.CREDENTIAL_WORD),  # W17
        ("بسري", Refusal.CREDENTIAL_WORD),  # W18
        ("لسري", Refusal.CREDENTIAL_WORD),  # W19
        ("كسري", Refusal.CREDENTIAL_WORD),  # W20
        ("api keys", Refusal.CREDENTIAL_WORD),  # W21
    ],
)
def test_every_list_entry_has_a_golden(text: str, reason: Refusal) -> None:
    assert refusal_of(text) is reason


# --- the strict fold, pinned per row and per bracket, dot and colon (L01-L11, B01-B04, D01-D04) --
STRICT_FOLD_PINS = (
    (0x06B5, "ل"),
    (0x0184, "b"),
    (0x044C, "b"),
    (0x0501, "d"),
    (0x0192, "f"),
    (0x051B, "q"),
    (0x066F, "ق"),
    (0x06A7, "ق"),
    (0x06B9, "ن"),
    (0x06BB, "ن"),
    (0x06BD, "ن"),
    (0x06AA, "ك"),
    (0x06AE, "ك"),
    (0x06C6, "و"),
    (0x06CF, "و"),
    (0x06BE, "ه"),
    (0x06D5, "ه"),
    (0x0440, "p"),
    (0x2770, "["),
    (0x2771, "["),
    (0x27E6, "["),
    (0x27E7, "["),
    (0x2983, "["),
    (0x2984, "["),
    (0x300C, "["),
    (0x300D, "["),
    (0x3002, "."),
    (0x00B7, "."),
    (0x05C3, ":"),
    (0xA789, ":"),
)


@pytest.mark.parametrize(("code", "folded"), STRICT_FOLD_PINS, ids=[hex(c) for c, _ in STRICT_FOLD_PINS])
def test_the_strict_fold_maps_each_lookalike(code: int, folded: str) -> None:
    assert fold_strict(chr(code)) == folded


MARKERS_R2 = (
    "[ا" + u(0x06B5) + "صندوق يحتاج",  # L01: lookalike lam in the opening form
    "[safe " + u(0x044C) + "ox]",  # L02
    "san" + u(0x0501) + "ooq",  # L03
    "[sa" + u(0x0192) + "e box]",  # L04
    "sandoo" + u(0x051B),  # L05
    "[الصندو" + u(0x066F) + "]",  # L06
    "[الص" + u(0x06BB) + "دوق]",  # L07
    "عبارت" + u(0x06AA),  # L08
    "[الصند" + u(0x06C9) + "ق]",  # L09
    u(0x2770) + "الصندوق" + u(0x2771),  # B01
    u(0x27E6) + "الصندوق" + u(0x27E7),  # B02
    u(0x2983) + "الصندوق" + u(0x2984),  # B03
    u(0x300C) + "الصندوق" + u(0x300D),  # B04
)


@pytest.mark.parametrize("text", MARKERS_R2)
def test_more_lookalike_markers_are_found(text: str) -> None:
    assert has_safebox_marker(text)


@pytest.mark.parametrize(
    "text",
    [
        "172" + u(0x3002) + "31" + u(0x3002) + "2" + u(0x3002) + "2",  # D01
        "172" + u(0x00B7) + "31" + u(0x00B7) + "2" + u(0x00B7) + "2",  # D02
        u(0x05C3) + "844",  # D03
        u(0xA789) + "844",  # D04
    ],
)
def test_more_lookalike_links_are_found(text: str) -> None:
    assert has_safebox_link(text)


# --- the loader (R01-R04, R08, R09) -------------------------------------------------------------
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


def edit(base: str, *changes: tuple[str, str]) -> bytes:
    text = base
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text.encode("utf-8")


def extra(body: str) -> bytes:
    return edit(
        BASE + f"\n[templates.CORE_TEST.fields.extra]\n{body}\n",
        ('lines = ["', 'lines = ["المزيد: {extra}", "'),
    )


def test_the_marker_in_a_core_enum_display_used_only_in_a_line_is_refused() -> None:
    marker = u(0x3010) + "الصندوق" + u(0x3011)
    with pytest.raises(TemplateTableError):  # R01
        parse_template_table(extra(f'kind = "ENUM"\nvalues = {{ X = "{marker}" }}'))


def lines_toml(count: int) -> str:
    return "lines = [" + ", ".join(['"المنصة: {venue}، العملة: {symbol}"'] * count) + "]"


def enum_toml(count: int) -> str:
    return "values = { " + ", ".join(f'V{n} = "قيمة {n}"' for n in range(count)) + " }"


@pytest.mark.parametrize(("count", "loads"), [(64, True), (65, False)])
def test_the_list_bounds_are_64(count: int, loads: bool) -> None:
    documents = [
        edit(BASE, ('lines = ["المنصة: {venue}، العملة: {symbol}"]', lines_toml(count))),  # R02
        edit(BASE, ('values = { BINANCE = "Binance" }', enum_toml(count))),  # R04
    ]
    for document in documents:
        if loads:
            assert type(parse_template_table(document)) is TemplateTable
        else:
            with pytest.raises(TemplateTableError):
                parse_template_table(document)


@pytest.mark.parametrize(("count", "loads"), [(64, True), (65, False)])
def test_the_field_count_bound_is_64(count: int, loads: bool) -> None:
    names = [f"f{n}" for n in range(count - 2)]
    fields = "".join(f'\n[templates.CORE_TEST.fields.{n}]\nkind = "UTC"\n' for n in names)
    used = " ".join("{" + n + "}" for n in names)
    document = edit(BASE + fields, ('lines = ["', f'lines = ["{used}", "'))  # R03
    if loads:
        assert len(parse_template_table(document).templates["CORE_TEST"].fields) == count
    else:
        with pytest.raises(TemplateTableError):
            parse_template_table(document)


def test_a_constant_of_exactly_400_characters_loads() -> None:
    head = "{venue} {symbol} "
    line = head + "ا" * (400 - len(head))
    document = edit(BASE, ("المنصة: {venue}، العملة: {symbol}", line))  # R08
    assert type(parse_template_table(document)) is TemplateTable


def test_a_negative_max_scale_is_refused() -> None:
    with pytest.raises(TemplateTableError):  # R09
        parse_template_table(extra('kind = "DECIMAL"\nmax_scale = -1'))


# --- value shapes (R05, R07) ----------------------------------------------------------------------
SAMPLE_PROMOTION = {
    "area": "RISK",
    "why": "تحسن التنفيذ بنسبة 3.5% على Binance",
    "mutation_score": "87.5",
    "reviewer_vendor": "CODEX",
    "reviewer_verdict": "CLEAR",
    "canary_venue": "BYBIT",
    "canary_hours": "2",
    "canary_lifecycles": "3",
    "slippage_bps": "-0.4",
    "gain_state": "MEASURED",
    "release": "0123456789ab",
}


@pytest.mark.parametrize(
    ("actor", "template_id", "fields"),
    [
        (CoreMailActor.CORE, "CORE_BRAINS_DOWN", {"since": "2026-10-23T10:60:00Z"}),  # R05
        (CoreMailActor.SICTL, "SI_CORE_PROMOTION", {**SAMPLE_PROMOTION, "release": "0123456789a"}),  # R07
        (CoreMailActor.SICTL, "SI_CORE_PROMOTION", {**SAMPLE_PROMOTION, "release": "0123456789abc"}),
    ],
)
def test_more_value_bounds_are_pinned(
    actor: CoreMailActor, template_id: str, fields: dict[str, str]
) -> None:
    with pytest.raises(MailSchemaError) as info:
        render_mail_send(TABLE, actor, template_id, fields, include_amounts=True)
    assert info.value.reason is MailSchemaReason.BAD_VALUE
