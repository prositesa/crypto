"""The closed e-mail templates and their renderer (si-design 4.17, 4.4, 4.8; task SI7; P17 FN12).

* The packaged table: every template renders from a valid sample; no field of the pairing or
  approval tables, no address or host field; FINGERPRINT8 and the masked key id in sbox's own
  mails only; AI_TEXT only in the CORE promotion and the weekly report; the subject tags and the
  link pages of each origin; every core and sictl constant free of the safe-box marker and link.
* mail.send refuses, as MAIL.SCHEMA: an unknown template, another origin's template, a value of the
  wrong type, a missing or extra field (the subject, the urgency, a recipient, a host), free text
  in a non-AI field, the safe-box marker in any spelling, and a link to the safe-box page.
* The urgency and the condition key come from the template, and the attempt goes through the
  closed core/sictl budget (core_budget) unchanged.
* The loader refuses a table that breaks a rule (free text in a subject, a 844 link in a core
  template, a pairing or approval field, ...).
"""

import hashlib
from collections.abc import Callable

import pytest

from trader_safebox.approve.fingerprints import (
    APPROVAL_TABLE_FIELDS,
    ApprovalItem,
    ApprovalKind,
    display_fingerprint,
    open_item,
)
from trader_safebox.mail.core_budget import (
    CoreMailActor,
    CoreMailAttempt,
    CoreMailDecision,
    CoreMailSent,
    core_mail_decision,
)
from trader_safebox.mail.sanitize import (
    FALLBACK_TEXT,
    Refusal,
    has_safebox_link,
    has_safebox_marker,
    mentions_safebox,
)
from trader_safebox.mail.templates import (
    AI_TEXT_TEMPLATES,
    BOT_SUBJECT_PREFIX,
    PAIRING_TABLE_FIELDS,
    PORTAL_LINK_PREFIX,
    RESERVED_FIELD_NAMES,
    SAFEBOX_LINK_PREFIX,
    SAFEBOX_SUBJECT_PREFIX,
    TEMPLATES_PATH,
    FieldKind,
    IdKind,
    MailSchemaError,
    MailSchemaReason,
    MailSend,
    Origin,
    Piece,
    RenderedMail,
    TemplateSpec,
    TemplateTable,
    TemplateTableError,
    Urgency,
    load_template_table,
    parse_template_table,
    render_mail_send,
    render_own,
    whole_text,
)


def u(*codes: int) -> str:
    """The text of the given code points (shows exactly which character a case uses)."""
    return "".join(chr(code) for code in codes)


RLO = u(0x202E)
TOML_NEWLINE = u(0x5C) + "n"  # the TOML escape, so the parsed constant holds a newline

TABLE = load_template_table()
HOUR_NS = 3_600_000_000_000
AT = "2026-10-23T09:15:00Z"
FOOTER = (
    "لا يُطلب منك مفتاح أو رمز إلا في صفحة الصندوق الآمن التي تعرض عبارتك. بعد كل ربط مفتاح "
    "يصلك إيميل فيه عبارتك خلال دقيقة؛ إن لم يصل فالصفحة مزيفة: احذف المفتاح من المنصة فوراً"
)
SAMPLES: dict[str, dict[str, str]] = {
    "SI_CORE_PROMOTION": {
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
    },
    "SI_AUTO_ROLLBACK": {"trigger": "S1", "pause_minutes": "4"},
    "SI_AUTO_FREEZE": {"freeze_kind": "AUTO_FREEZE", "red_count": "2", "r2_rolled_back": "YES"},
    "SI_WEEKLY_REPORT": {
        "week_end": "2026-10-25T00:00:00Z",
        "proposals": "11",
        "deployed": "3",
        "gains_confirmed": "1",
        "rollbacks": "0",
        "quota_used_pct": "42.5",
        "what_pays": "تقليل الانزلاق على Bybit أفاد أكثر من غيره",
    },
    "CORE_HUMAN_STOP": {"stop_kind": "TOTAL_LOSS", "venue": "BINANCE", "fix_staged": "NONE"},
    "CORE_BRAINS_DOWN": {"since": AT},
    "CORE_UNPROTECTED": {"venue": "OKX", "symbol": "BTC-USDT-SWAP", "seconds": "12"},
    "CORE_DISK_LOW": {"free_gib": "9.5"},
    "CORE_BRAIN_SIGNIN": {"brain": "CLAUDE"},
    "CORE_LARGE_RESULT": {
        "result_kind": "LARGE_LOSS",
        "venue": "KRAKEN",
        "symbol": "PF_XBTUSD",
        "r_multiple": "-1.25",
        "pnl_usd": "-125.50",
    },
    "CORE_DAILY_DIGEST": {
        "as_of": AT,
        "net_pnl_usd": "37.20",
        "si_deployed": "1",
        "si_trial": "2",
        "si_rollbacks": "0",
        "si_waiting": "1",
        "si_frozen_days": "0",
        "gap_exposure_usd": "88.00",
        "market_backstops": "0",
        "guard_model_drift": "0",
        "audit_chain_head": "ab" * 32,
    },
    "SB_APPROVAL_NEEDED": {
        "approval_kind": "SAFEBOX_RELEASE",
        "fingerprint8": "1a2b3c4d",
        "change_origin": "BOT",
        "expires_at": "2026-11-22T10:00:00Z",
    },
    "SB_APPROVAL_NEEDED_URGENT": {
        "approval_kind": "SAFEBOX_RELEASE",
        "fingerprint8": "1a2b3c4d",
        "urgent_reason": "UNPROTECTED_SECONDS",
        "expires_at": "2026-11-22T10:00:00Z",
    },
    "SB_PAIRING_RECEIPT": {
        "pair_source": "PHONE_TUNNEL",
        "device_class": "IPHONE",
        "paired_at": AT,
    },
    "SB_KEY_RECEIPT": {
        "key_action": "CONNECT",
        "venue": "BYBIT",
        "masked_key": "AbCd****WxYz",
        "at": AT,
    },
    "SB_HALT": {"source_peer": "CORE", "source_verb": "LIVE_STOP"},
    "SB_RECIPIENT_CHANGED": {"changed_at": AT},
}
ACTOR = {Origin.CORE: CoreMailActor.CORE, Origin.SICTL: CoreMailActor.SICTL}
MAIL_SEND_IDS = sorted(t for t, s in TABLE.templates.items() if s.origin is not Origin.SBOX)
OWN_IDS = sorted(t for t, s in TABLE.templates.items() if s.origin is Origin.SBOX)


def send(template_id: str, fields: dict[str, str], *, include_amounts: bool = True) -> RenderedMail:
    actor = ACTOR[TABLE.templates[template_id].origin]
    return render_mail_send(TABLE, actor, template_id, fields, include_amounts=include_amounts).mail


def refused(call: Callable[[], object]) -> MailSchemaReason:
    with pytest.raises(MailSchemaError) as info:
        call()
    return info.value.reason


def constants(spec: TemplateSpec) -> list[str]:
    def text(pieces: tuple[Piece, ...]) -> str:
        return "".join(p.literal if p.field is None else "{" + p.field + "}" for p in pieces)

    found = [text(spec.subject), *(text(line) for line in spec.lines)]
    found += [link.label for link in spec.links] + [text(link.url) for link in spec.links]
    found += [display for field in spec.fields.values() for display in field.values.values()]
    return found


# --- the packaged table -----------------------------------------------------------------------


def test_the_packaged_table_loads_and_pins_its_bytes() -> None:
    assert TABLE.sha256 == hashlib.sha256(TEMPLATES_PATH.read_bytes()).hexdigest()
    assert sorted(TABLE.templates) == sorted(SAMPLES)
    assert TABLE.footer == FOOTER


def test_no_template_carries_a_field_of_the_pairing_or_approval_tables() -> None:
    forbidden = PAIRING_TABLE_FIELDS | APPROVAL_TABLE_FIELDS | RESERVED_FIELD_NAMES
    names = {name for spec in TABLE.templates.values() for name in spec.fields}
    assert names & forbidden == set()
    assert {"approval_id", "content_sha256", "presented_sha256"} <= APPROVAL_TABLE_FIELDS
    assert {"display_id", "pre_pair_token", "device_cookie", "phrase"} <= PAIRING_TABLE_FIELDS
    kinds = {field.kind for spec in TABLE.templates.values() for field in spec.fields.values()}
    assert kinds <= set(FieldKind)


def test_sbox_only_kinds_and_ai_text_stay_where_they_belong() -> None:
    for spec in TABLE.templates.values():
        for field in spec.fields.values():
            if field.kind is FieldKind.FINGERPRINT8 or field.id_kind is IdKind.MASKED_KEY:
                assert spec.origin is Origin.SBOX, spec.template_id
            if field.kind is FieldKind.AI_TEXT:
                assert spec.template_id in AI_TEXT_TEMPLATES
    with_ai = {
        spec.template_id
        for spec in TABLE.templates.values()
        if any(f.kind is FieldKind.AI_TEXT for f in spec.fields.values())
    }
    assert with_ai == AI_TEXT_TEMPLATES == {"SI_CORE_PROMOTION", "SI_WEEKLY_REPORT"}


@pytest.mark.parametrize("template_id", sorted(SAMPLES))
def test_each_origin_has_its_tag_and_its_page(template_id: str) -> None:
    spec = TABLE.templates[template_id]
    subject = constants(spec)[0]
    own = spec.origin is Origin.SBOX
    assert subject.startswith(SAFEBOX_SUBJECT_PREFIX if own else BOT_SUBJECT_PREFIX)
    prefix = SAFEBOX_LINK_PREFIX if own else PORTAL_LINK_PREFIX
    assert all(link.url[0] == Piece(literal=prefix, field=None) for link in spec.links)
    if not own:
        assert not mentions_safebox(subject.removeprefix(BOT_SUBJECT_PREFIX))
        for text in constants(spec):
            assert not has_safebox_marker(text), text
            assert not has_safebox_link(text), text


def test_the_approval_kinds_of_the_mail_match_the_approval_items() -> None:
    normal = TABLE.templates["SB_APPROVAL_NEEDED"].fields["approval_kind"].values
    urgent = TABLE.templates["SB_APPROVAL_NEEDED_URGENT"].fields["approval_kind"].values
    assert set(normal) == {kind.value for kind in ApprovalKind}
    assert set(urgent) == {ApprovalKind.SAFEBOX_RELEASE.value}


@pytest.mark.parametrize("template_id", MAIL_SEND_IDS)
def test_every_mail_send_template_renders_without_the_marker(template_id: str) -> None:
    mail = send(template_id, SAMPLES[template_id])
    assert mail.subject.startswith(BOT_SUBJECT_PREFIX)
    assert not has_safebox_marker(whole_text(mail))
    assert not has_safebox_link(whole_text(mail))
    assert mail.ai_text_refusal is None


@pytest.mark.parametrize("template_id", OWN_IDS)
def test_every_own_template_renders_with_the_marker(template_id: str) -> None:
    mail = render_own(TABLE, template_id, SAMPLES[template_id], include_amounts=True)
    assert mail.subject.startswith(SAFEBOX_SUBJECT_PREFIX)
    assert has_safebox_marker(whole_text(mail))


def test_a_rendered_mail_golden() -> None:
    mail = send("CORE_HUMAN_STOP", SAMPLES["CORE_HUMAN_STOP"])
    assert mail == RenderedMail(
        template_id="CORE_HUMAN_STOP",
        origin=Origin.CORE,
        urgency=Urgency.URGENT,
        subject="[البوت] توقف ينتظرك: توقف الخسارة الكلية",
        lines=(
            "المنصة: Binance",
            "السبب: توقف الخسارة الكلية",
            "إصلاح مُعدّ: لا يوجد",
            "المراكز المفتوحة محمية بأوامر الوقف على المنصة",
            "للاستئناف افتح صفحة الصندوق الآمن من جهازك المقترن",
        ),
        links=(),
        condition_key="stop_kind=TOTAL_LOSS|venue=BINANCE",
        ai_text_refusal=None,
    )


def test_links_are_fixed_with_checked_ids() -> None:
    assert send("CORE_BRAIN_SIGNIN", SAMPLES["CORE_BRAIN_SIGNIN"]).links == (
        ("صفحة العقل في البوابة", "https://172.31.0.2:8443/brains/CLAUDE"),
    )
    own = render_own(
        TABLE, "SB_APPROVAL_NEEDED", SAMPLES["SB_APPROVAL_NEEDED"], include_amounts=True
    )
    assert own.links == (("الطلبات في صفحة الصندوق الآمن", "https://172.31.2.2:844/approvals"),)


# --- mail.send refusals -------------------------------------------------------------------------


def with_field(template_id: str, name: str, value: str) -> dict[str, str]:
    return {**SAMPLES[template_id], name: value}


@pytest.mark.parametrize("template_id", ["NOPE", "", "core_human_stop"])
def test_an_unknown_template_is_refused(template_id: str) -> None:
    def call() -> object:
        return render_mail_send(TABLE, CoreMailActor.CORE, template_id, {}, include_amounts=True)

    assert refused(call) is MailSchemaReason.UNKNOWN_TEMPLATE


@pytest.mark.parametrize(
    ("actor", "template_id"),
    [
        (CoreMailActor.CORE, "SI_CORE_PROMOTION"),
        (CoreMailActor.SICTL, "CORE_HUMAN_STOP"),
        (CoreMailActor.CORE, "SB_APPROVAL_NEEDED"),
        (CoreMailActor.SICTL, "SB_HALT"),
    ],
)
def test_another_origins_template_is_refused(actor: CoreMailActor, template_id: str) -> None:
    def call() -> object:
        return render_mail_send(
            TABLE, actor, template_id, SAMPLES[template_id], include_amounts=True
        )

    assert refused(call) is MailSchemaReason.WRONG_ORIGIN


def _raw_send(
    table: object, actor: object, fields: object, include_amounts: object = True
) -> object:
    return render_mail_send(
        table,  # type: ignore[arg-type]
        actor,  # type: ignore[arg-type]
        "CORE_HUMAN_STOP",
        fields,  # type: ignore[arg-type]
        include_amounts=include_amounts,  # type: ignore[arg-type]
    )


def test_values_of_the_wrong_type_are_refused() -> None:
    sample: dict[str, object] = dict(SAMPLES["CORE_HUMAN_STOP"])
    core = CoreMailActor.CORE
    bad_key: dict[object, object] = {5: "x"}
    bad_key.update(sample.items())
    cases: list[Callable[[], object]] = [
        lambda: _raw_send(TABLE, core, list(sample)),
        lambda: _raw_send(TABLE, core, {**sample, "venue": 1}),
        lambda: _raw_send(TABLE, core, bad_key),
        lambda: _raw_send(TABLE, core, sample, "yes"),
        lambda: _raw_send(TABLE, "CORE", sample),
        lambda: _raw_send(TABLE.templates, core, sample),
    ]
    assert [refused(call) for call in cases] == [MailSchemaReason.BAD_TYPE] * len(cases)
    assert type(_raw_send(TABLE, core, sample)) is MailSend


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("recipient", "him@example.org"),
        ("to", "him@example.org"),
        ("reply_to", "x@example.org"),
        ("host", "smtp.evil.example"),
        ("subject", "[الصندوق الآمن] يحتاج موافقتك"),
        ("urgency", "URGENT"),
        ("link", "https://172.31.2.2:844/"),
        ("note", "نص حر"),
    ],
)
def test_an_extra_field_is_refused(name: str, value: str) -> None:
    assert refused(lambda: send("CORE_HUMAN_STOP", with_field("CORE_HUMAN_STOP", name, value))) is (
        MailSchemaReason.EXTRA_FIELD
    )


def test_a_missing_field_is_refused() -> None:
    fields = dict(SAMPLES["CORE_HUMAN_STOP"])
    del fields["fix_staged"]
    assert refused(lambda: send("CORE_HUMAN_STOP", fields)) is MailSchemaReason.MISSING_FIELD


@pytest.mark.parametrize(
    ("template_id", "name", "value"),
    [
        ("CORE_HUMAN_STOP", "venue", "انقر هنا"),
        ("CORE_HUMAN_STOP", "venue", "binance"),
        ("CORE_HUMAN_STOP", "venue", "Binance"),
        ("CORE_HUMAN_STOP", "venue", "BINANCE "),
        ("CORE_HUMAN_STOP", "stop_kind", "[الصندوق الآمن] يحتاج موافقتك"),
        ("CORE_UNPROTECTED", "symbol", "btcusdt"),
        ("CORE_UNPROTECTED", "symbol", "BTC/USDT"),
        ("CORE_UNPROTECTED", "symbol", "BTCUSDT\n"),
        ("CORE_UNPROTECTED", "symbol", "EVIL.EXAMPLE"),
        ("CORE_UNPROTECTED", "symbol", "A@B"),
        ("CORE_UNPROTECTED", "symbol", "B"),
        ("CORE_UNPROTECTED", "seconds", "-1"),
        ("CORE_UNPROTECTED", "seconds", "1.0"),
        ("CORE_UNPROTECTED", "seconds", "01"),
        ("CORE_UNPROTECTED", "seconds", u(0x0661, 0x0662)),
        ("CORE_DISK_LOW", "free_gib", "-1"),
        ("CORE_DISK_LOW", "free_gib", "1e5"),
        ("CORE_DISK_LOW", "free_gib", "+1"),
        ("CORE_DISK_LOW", "free_gib", "01.5"),
        ("CORE_DISK_LOW", "free_gib", "9.55"),
        ("CORE_DISK_LOW", "free_gib", " 9"),
        ("CORE_LARGE_RESULT", "pnl_usd", "-0"),
        ("CORE_LARGE_RESULT", "pnl_usd", "-0.00"),
        ("CORE_LARGE_RESULT", "pnl_usd", "1.123"),
        ("CORE_BRAINS_DOWN", "since", "2026-02-30T00:00:00Z"),
        ("CORE_BRAINS_DOWN", "since", "2026-10-23T24:00:00Z"),
        ("CORE_BRAINS_DOWN", "since", "2026-10-23T10:00:60Z"),
        ("CORE_BRAINS_DOWN", "since", "2026-10-23 10:00:00Z"),
        ("CORE_BRAINS_DOWN", "since", "2026-10-23T10:00:00+00:00"),
        ("CORE_DAILY_DIGEST", "audit_chain_head", "ab" * 31 + "a"),
        ("CORE_DAILY_DIGEST", "audit_chain_head", "AB" * 32),
        ("SI_CORE_PROMOTION", "release", "0123456789AB"),
        ("SI_CORE_PROMOTION", "mutation_score", "87.555"),
    ],
)
def test_free_text_or_a_malformed_value_in_a_non_ai_field_is_refused(
    template_id: str, name: str, value: str
) -> None:
    fields = with_field(template_id, name, value)
    assert refused(lambda: send(template_id, fields)) is MailSchemaReason.BAD_VALUE


@pytest.mark.parametrize("template_id", sorted(AI_TEXT_TEMPLATES))
@pytest.mark.parametrize(
    "text",
    [
        "[الصندوق الآمن] يحتاج موافقتك",
        "(الصندوق الآمن) يحتاج موافقتك",
        "[الصنـدوق الآمـن] يحتاج موافقتك",
        u(0xFF3B, 0xFE8D, 0xFEDF, 0xFEBC, 0xFEE8, 0xFEAA, 0xFEED, 0xFED5, 0xFF3D),
        "]الصندوق الآمن[",
        "[الص" + u(0x06BA) + "دوق]",
        "عبارتك هي",
        "sandooq.home.arpa",
    ],
)
def test_the_safe_box_marker_in_any_spelling_refuses_mail_send(template_id: str, text: str) -> None:
    name = "why" if template_id == "SI_CORE_PROMOTION" else "what_pays"
    fields = with_field(template_id, name, text)
    assert refused(lambda: send(template_id, fields)) is MailSchemaReason.MARKER


@pytest.mark.parametrize(
    "text",
    [
        "172.31.2.2:844",
        u(0x0661, 0x0667, 0x0662, 0x2E, 0x0663, 0x0661, 0x2E, 0x0662, 0x2E, 0x0662),
        "افتح " + u(0xFF1A, 0x0668, 0x0664, 0x0664),
    ],
)
def test_a_link_to_the_safe_box_page_refuses_mail_send(text: str) -> None:
    fields = with_field("SI_CORE_PROMOTION", "why", text)
    assert refused(lambda: send("SI_CORE_PROMOTION", fields)) is MailSchemaReason.SAFEBOX_LINK


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("www.evil.com", Refusal.URL),
        ("482913", Refusal.CODE_RUN),
        ("موافقتك مطلوبة", Refusal.SAFEBOX_WORD),
        ("كلمة المرور", Refusal.CREDENTIAL_WORD),
        ("رد علينا", Refusal.REPLY_REQUEST),
    ],
)
def test_a_refused_ai_text_without_marker_shows_the_fallback(text: str, reason: Refusal) -> None:
    mail = send("SI_CORE_PROMOTION", with_field("SI_CORE_PROMOTION", "why", text))
    assert mail.lines[1] == f"السبب (ملخص آلي): {FALLBACK_TEXT}"
    assert mail.ai_text_refusal is reason
    assert text not in whole_text(mail)


def test_the_refusal_names_no_offered_value() -> None:
    fields = with_field("CORE_HUMAN_STOP", "recipient", "him@example.org")
    with pytest.raises(MailSchemaError) as info:
        send("CORE_HUMAN_STOP", fields)
    assert str(info.value) == "MAIL.SCHEMA EXTRA_FIELD"
    assert info.value.code == "MAIL.SCHEMA"
    assert info.value.security_event is True


# --- amounts, urgency and the budget ------------------------------------------------------------


def test_amounts_off_removes_every_money_line() -> None:
    on = send("CORE_LARGE_RESULT", SAMPLES["CORE_LARGE_RESULT"], include_amounts=True)
    off = send("CORE_LARGE_RESULT", SAMPLES["CORE_LARGE_RESULT"], include_amounts=False)
    assert "المبلغ: -125.50 دولار" in on.lines
    assert off.lines == tuple(line for line in on.lines if "-125.50" not in line)
    digest_on = send("CORE_DAILY_DIGEST", SAMPLES["CORE_DAILY_DIGEST"], include_amounts=True)
    digest_off = send("CORE_DAILY_DIGEST", SAMPLES["CORE_DAILY_DIGEST"], include_amounts=False)
    assert len(digest_on.lines) - len(digest_off.lines) == 2
    assert not any("37.20" in line or "88.00" in line for line in digest_off.lines)


def test_urgency_and_condition_come_from_the_template() -> None:
    stop = render_mail_send(
        TABLE,
        CoreMailActor.CORE,
        "CORE_HUMAN_STOP",
        SAMPLES["CORE_HUMAN_STOP"],
        include_amounts=True,
    ).attempt
    assert (stop.urgent, stop.template_id, stop.condition_key) == (
        True,
        "CORE_HUMAN_STOP",
        "stop_kind=TOTAL_LOSS|venue=BINANCE",
    )
    down = send("CORE_BRAINS_DOWN", SAMPLES["CORE_BRAINS_DOWN"])
    assert down.condition_key == "*"
    promotion = render_mail_send(
        TABLE,
        CoreMailActor.SICTL,
        "SI_CORE_PROMOTION",
        SAMPLES["SI_CORE_PROMOTION"],
        include_amounts=True,
    ).attempt
    assert (promotion.urgent, promotion.condition_key, promotion.actor) == (
        False,
        None,
        CoreMailActor.SICTL,
    )


def test_the_attempt_goes_through_the_closed_core_budget() -> None:
    now = 30 * HOUR_NS

    def attempt(venue: str) -> CoreMailAttempt:
        fields = with_field("CORE_HUMAN_STOP", "venue", venue)
        return render_mail_send(
            TABLE, CoreMailActor.CORE, "CORE_HUMAN_STOP", fields, include_amounts=True
        ).attempt

    first = attempt("BINANCE")
    assert core_mail_decision((), first, now_utc_ns=now) is CoreMailDecision.ALLOW
    history = (
        CoreMailSent(
            sent_utc_ns=now - HOUR_NS,
            actor=CoreMailActor.CORE,
            urgent=True,
            template_id="CORE_HUMAN_STOP",
            condition_key="stop_kind=TOTAL_LOSS|venue=BINANCE",
        ),
    )
    repeat = core_mail_decision(history, first, now_utc_ns=now)
    other = core_mail_decision(history, attempt("OKX"), now_utc_ns=now)
    assert (repeat, other) == (CoreMailDecision.SUPPRESS_REPEAT, CoreMailDecision.ALLOW)


# --- sbox's own mails and the approval fingerprint ----------------------------------------------


def test_own_render_refuses_a_mail_send_template_and_a_bad_switch() -> None:
    def core() -> object:
        return render_own(
            TABLE, "CORE_HUMAN_STOP", SAMPLES["CORE_HUMAN_STOP"], include_amounts=True
        )

    def switch() -> object:
        return render_own(TABLE, "SB_HALT", SAMPLES["SB_HALT"], include_amounts=1)  # type: ignore[arg-type]

    assert (refused(core), refused(switch)) == (
        MailSchemaReason.WRONG_ORIGIN,
        MailSchemaReason.BAD_TYPE,
    )


def test_the_approval_mail_carries_the_display_fingerprint_only() -> None:
    item: ApprovalItem = open_item(
        (),
        frozenset(),
        approval_id="0f" * 16,
        kind=ApprovalKind.SAFEBOX_RELEASE,
        urgent=False,
        content={"bundle_sha256": "cd" * 32, "files": ["vault/a.py"], "sv": 7},
        now_utc_ms=1_700_000_000_000,
    )
    fields = {
        **SAMPLES["SB_APPROVAL_NEEDED"],
        "fingerprint8": display_fingerprint(item.content_sha256),
    }
    text = whole_text(render_own(TABLE, "SB_APPROVAL_NEEDED", fields, include_amounts=True))
    assert item.content_sha256[:8] in text
    assert item.content_sha256 not in text
    assert item.approval_id not in text
    full = {**fields, "fingerprint8": item.content_sha256}
    assert (
        refused(lambda: render_own(TABLE, "SB_APPROVAL_NEEDED", full, include_amounts=True))
        is MailSchemaReason.BAD_VALUE
    )


# --- the loader -------------------------------------------------------------------------------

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
SI_BASE = """format = 1
footer = "تذييل ثابت"

[templates.SI_WEEKLY_REPORT]
origin = "SICTL"
urgency = "NORMAL"
subject = "[البوت] تقرير"
lines = ["ملخص: {what}"]

[templates.SI_WEEKLY_REPORT.fields.what]
kind = "AI_TEXT"
"""
URGENT = ('urgency = "NORMAL"', 'urgency = "URGENT"\ncondition = ["venue"]')
SBOX = (
    ('origin = "CORE"', 'origin = "SBOX"'),
    ("[البوت] اختبار", "[الصندوق الآمن] اختبار"),
    ("https://172.31.0.2:8443/", "https://172.31.2.2:844/"),
)


def edit(base: str, *changes: tuple[str, str]) -> bytes:
    text = base
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text.encode("utf-8")


def with_extra(
    body: str, line: str = "المزيد: {extra}", *more: tuple[str, str], name: str = "extra"
) -> bytes:
    """BASE plus one field ``name`` whose table holds ``body``, used by one more line."""
    field = f"\n[templates.CORE_TEST.fields.{name}]\n{body}\n"
    return edit(BASE + field, ('lines = ["', f'lines = ["{line}", "'), *more)


@pytest.mark.parametrize(
    "document",
    [
        edit(BASE),
        edit(SI_BASE),
        edit(BASE, URGENT),
        edit(BASE, *SBOX),
        with_extra('kind = "UTC"'),
        with_extra('kind = "DECIMAL"\nmoney = true'),
    ],
    ids=["base", "si-ai-text", "urgent", "sbox", "utc-field", "money-decimal"],
)
def test_valid_tables_load(document: bytes) -> None:
    assert type(parse_template_table(document)) is TemplateTable


REFUSED_TABLES: dict[str, bytes] = {
    "a 844 link in a core template": edit(
        BASE, ("https://172.31.0.2:8443/x/{symbol}", "https://172.31.2.2:844/x/{symbol}")
    ),
    "a link to another host": edit(
        BASE, ("https://172.31.0.2:8443/x/{symbol}", "https://evil.example/x/{symbol}")
    ),
    "a dot in a link path": edit(BASE, ("/x/{symbol}", "/../{symbol}")),
    "a relative link without the portal page": edit(
        BASE, ("https://172.31.0.2:8443/x/{symbol}", "brains/{symbol}")
    ),
    "an sbox link to the portal": edit(
        BASE,
        ('origin = "CORE"', 'origin = "SBOX"'),
        ("[البوت] اختبار", "[الصندوق الآمن] اختبار"),
    ),
    "free text (AI_TEXT) in a subject": edit(SI_BASE, ("[البوت] تقرير", "[البوت] تقرير: {what}")),
    "an id in a subject": edit(BASE, ("[البوت] اختبار: {venue}", "[البوت] اختبار: {symbol}")),
    "a decimal in a subject": with_extra(
        'kind = "DECIMAL"',
        "المزيد: {extra}",
        ("[البوت] اختبار: {venue}", "[البوت] {venue} {extra}"),
    ),
    "the marker in a core subject": edit(
        BASE, ("[البوت] اختبار", "[البوت] [الصندوق الآمن] اختبار")
    ),
    "the safe box named in a core subject": edit(BASE, ("[البوت] اختبار", "[البوت] الصندوق الآمن")),
    "a core subject without the bot tag": edit(BASE, ("[البوت] اختبار", "اختبار")),
    "an sbox subject without its tag": edit(
        BASE,
        ('origin = "CORE"', 'origin = "SBOX"'),
        ("https://172.31.0.2:8443/", SAFEBOX_LINK_PREFIX),
    ),
    "the marker in a core enum display": edit(
        BASE, ('BINANCE = "Binance"', 'BINANCE = "' + u(0x3010) + "الصندوق" + u(0x3011) + '"')
    ),
    "the safe box named by a subject enum": edit(
        BASE, ('BINANCE = "Binance"', 'BINANCE = "صفحة الصندوق"')
    ),
    "the marker in a core line": edit(BASE, ("المنصة:", "(الصندوق الآمن) المنصة:")),
    "a 844 link in a core line": edit(BASE, ("المنصة:", "افتح 172.31.2.2:844 المنصة:")),
    "a tatweel marker in a core line": edit(BASE, ("المنصة:", "[الصنـدوق] المنصة:")),
    "AI_TEXT in another template": with_extra('kind = "AI_TEXT"'),
    "two AI_TEXT fields": edit(
        SI_BASE + '\n[templates.SI_WEEKLY_REPORT.fields.more]\nkind = "AI_TEXT"\n',
        ('lines = ["', 'lines = ["{more}", "'),
    ),
    "AI_TEXT used twice": edit(SI_BASE, ('lines = ["', 'lines = ["{what}", "')),
    "AI_TEXT in a link": edit(
        SI_BASE,
        (
            'lines = ["',
            'links = [{ label = "x", url = "https://172.31.0.2:8443/{what}" }]\nlines = ["',
        ),
    ),
    "FINGERPRINT8 in a core template": with_extra('kind = "FINGERPRINT8"'),
    "a masked key id in a core template": with_extra('kind = "ID"\nid = "MASKED_KEY"'),
    "an unknown field kind": with_extra('kind = "TEXT"'),
    "money on an enum": edit(BASE, ('kind = "ENUM"', 'kind = "ENUM"\nmoney = true')),
    "max_scale above 8": with_extra('kind = "DECIMAL"\nmax_scale = 9'),
    "a signed flag that is not a boolean": with_extra('kind = "DECIMAL"\nsigned = "yes"'),
    "an unknown id shape": edit(BASE, ('id = "SYMBOL"', 'id = "TEXT"')),
    "an unused field": with_extra('kind = "UTC"', "المزيد"),
    "a placeholder without a field": edit(BASE, ("المنصة: {venue}", "المنصة: {venue} {nope}")),
    "a stray brace": edit(BASE, ("المنصة: {venue}", "المنصة: { {venue}")),
    "a newline in a constant": edit(
        BASE, ("المنصة: {venue}", "المنصة:" + TOML_NEWLINE + "{venue}")
    ),
    "a bidi control in a constant": edit(BASE, ("المنصة: {venue}", "المنصة: " + RLO + "{venue}")),
    "a condition on a normal template": edit(
        BASE, ('urgency = "NORMAL"', 'urgency = "NORMAL"\ncondition = ["venue"]')
    ),
    "a condition on an unknown field": edit(
        BASE, ('urgency = "NORMAL"', 'urgency = "URGENT"\ncondition = ["nope"]')
    ),
    "a condition on a decimal": with_extra(
        'kind = "DECIMAL"',
        "المزيد: {extra}",
        ('urgency = "NORMAL"', 'urgency = "URGENT"\ncondition = ["extra"]'),
    ),
    "a lowercase enum key": edit(BASE, ('BINANCE = "Binance"', 'binance = "Binance"')),
    "an empty enum": edit(BASE, ('values = { BINANCE = "Binance" }', "values = {}")),
    "a lowercase template id": edit(BASE, ("CORE_TEST]", "core_test]")),
    "an unknown origin": edit(BASE, ('origin = "CORE"', 'origin = "PORTAL"')),
    "an unknown urgency": edit(BASE, ('urgency = "NORMAL"', 'urgency = "LOW"')),
    "a constant over 400 characters": edit(BASE, ("المنصة:", u(0x0627) * 401)),
    "format 2": edit(BASE, ("format = 1", "format = 2")),
    "an unknown top-level key": edit(BASE, ("format = 1", "format = 1\nextra = 1")),
    "an unknown template key": edit(BASE, ('urgency = "NORMAL"', 'urgency = "NORMAL"\nto = "x"')),
    "no template": b'format = 1\nfooter = "x"\ntemplates = {}\n',
    "not TOML": b"format = = 1\n",
    "not UTF-8": b'format = 1\nfooter = "\xff"\n',
}
NAMED_FIELDS = sorted(
    {"recipient", "to", "host", "subject", "urgency", "address", "sender", "smtp_host"}
    | {"approval_id", "content_sha256", "presented_sha256", "install_token", "signature"}
    | {"display_id", "pre_pair_token", "device_cookie", "cookie_sha256", "csrf_token", "phrase"}
    | {"Venue", "x" * 33}
)


@pytest.mark.parametrize("case", sorted(REFUSED_TABLES))
def test_a_table_that_breaks_a_rule_is_refused(case: str) -> None:
    with pytest.raises(TemplateTableError):
        parse_template_table(REFUSED_TABLES[case])


@pytest.mark.parametrize("name", NAMED_FIELDS)
def test_a_field_named_after_an_address_a_constant_or_a_handle_is_refused(name: str) -> None:
    document = with_extra('kind = "UTC"', "المزيد: {" + name + "}", name=name)
    with pytest.raises(TemplateTableError):
        parse_template_table(document)


def test_a_field_with_an_allowed_name_loads() -> None:
    document = with_extra('kind = "UTC"', "المزيد: {checked_at}", name="checked_at")
    assert "checked_at" in parse_template_table(document).templates["CORE_TEST"].fields


def test_the_loader_refuses_what_is_not_bytes() -> None:
    with pytest.raises(TemplateTableError):
        parse_template_table(BASE)  # type: ignore[arg-type]
