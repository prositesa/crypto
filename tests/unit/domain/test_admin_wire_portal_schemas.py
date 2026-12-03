"""P17 FN0: the strict schemas of the portal verbs whose payload the plan fixes.

Every control is a function of the module under test: it runs once on the real
``trader_domain.admin_wire`` and once on an executed copy of the real source with one fault, and
the faulty copy must turn it RED.
"""

import json
import sys
from collections.abc import Callable, Mapping
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any, get_args

import pytest

from tests.unit.service import test_admin_wire as taw
from trader_domain import admin_wire, notify_model
from trader_domain.admin_wire import (
    PORTAL_VERB_SPECS,
    AccountUpdate,
    AdminVerb,
    DoneReply,
    PortalConfirmation,
    PortalVerb,
    ReadReply,
    RefusalCode,
    RefusedReply,
    encode_reply,
    encode_request,
)
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError

SOURCE_PATH = Path(admin_wire.__file__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Payload = dict[str, Any]
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]


def frame(payload: Mapping[str, object]) -> bytes:
    body = canonical_bytes(payload)
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _req(verb: str, **fields: object) -> Payload:
    return {"v": 1, "request_id": "r1", "verb": verb, **fields}


SAMPLES: dict[str, Payload] = {
    p["verb"]: p
    for p in (
        _req("market.watch", symbol="BTCUSDT"),
        _req("market.unwatch", symbol="BTCUSDT"),
        _req("market.candles", symbol="ETHUSDT", tf="15m", before_ms=None, limit=1000),
        _req("account.income", from_ms=0, to_ms=1),
        _req("account.equity_series"),
        _req("settings.view"),
        _req("archive.status"),
        _req("tape.status"),
        _req("security.status"),
        _req("audit.verify"),
        _req("release.status"),
        _req("guard.status"),
        _req("drills.status"),
        _req("wizard.status"),
        _req("outage.list", limit=500),
        _req("notify.list", limit=1),
        _req("notify.ack", event_id="KEY_AGE:2026-11-12.7"),
        _req("notify.test", confirmed=True),
        _req("backup.export", confirmed=True),
        _req("live.ladder.freeze"),
        _req("fastpath.off"),
        _req("live.ladder.step_down", confirmed=True),
        _req("fastpath.on", typed="FAST ON"),
        _req("settings.set", key="ui.locale", value="en", confirmed=True, typed=None),
    )
}
EXPECTED_DEFERRED = {
    "orders.manual.preview": "FN6",
    "orders.manual.submit": "FN6",
    "orders.manual.amend": "FN6",
    "orders.manual.cancel": "FN6",
    "orders.manual.close": "FN6",
    "orders.manual.protect": "FN6",
    "live.ladder.unfreeze": "FN4",
    "system.release.activate": "FN31",
    "system.release.rollback": "FN31",
    "audit.tail": "FN13",
}
EXPECTED_READS = {
    "market.candles",
    "account.income",
    "account.equity_series",
    "settings.view",
    "archive.status",
    "tape.status",
    "security.status",
    "audit.verify",
    "release.status",
    "guard.status",
    "drills.status",
    "wizard.status",
    "outage.list",
    "notify.list",
}
EXPECTED_DONE = {
    "market.watch",
    "market.unwatch",
    "notify.ack",
    "notify.test",
    "live.ladder.freeze",
    "live.ladder.step_down",
    "fastpath.off",
    "fastpath.on",
    "settings.set",
}
ADMIN_REQUEST_FRAMES = [encode_request(r) for r in taw.REQUESTS]
READ_REPLY: Payload = {
    "v": 1,
    "request_id": "r1",
    "verb": "market.candles",
    "as_of_utc_ns": 5,
    "rows": [[["open_ms", 60000], ["close", "1.5"], ["closed", True], ["note", None]]],
}
DONE_REPLY: Payload = {
    "v": 1,
    "request_id": "r2",
    "verb": "done",
    "of": "settings.set",
    "audit_id": "a-1",
    "code": None,
}
REFUSED_REPLY: Payload = {"v": 1, "request_id": None, "verb": "refused", "code": "RATE_CAPPED"}


_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch) -> Mutant:
    """Build an executed copy of the real admin_wire text with each (old, new) applied once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        name = f"trader_domain.p17_admin_wire_mutant_{next(_serial)}"
        module = ModuleType(name)
        module.__file__ = str(SOURCE_PATH)
        monkeypatch.setitem(sys.modules, name, module)
        exec(compile(source, str(SOURCE_PATH), "exec"), module.__dict__)  # noqa: S102 - mutant
        return module

    return build


def _accepts(decode: Callable[[bytes], object], data: bytes) -> bool:
    try:
        decode(data)
    except WireError:
        return False
    return True


def _bites(check: Check, module: ModuleType) -> None:
    try:
        check(module)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


# --- the checks: each takes the module under test -----------------------------------------------


def check_round_trips(m: ModuleType) -> None:
    assert sorted(SAMPLES) == sorted(v.value for v in m.PORTAL_SCHEMA_VERBS)
    for verb, payload in SAMPLES.items():
        data = frame(payload)
        assert _accepts(m.decode_portal_request, data), verb
        value = m.decode_portal_request(data)
        assert value.verb == verb
        assert value.model_dump(mode="python") == payload, verb
        assert m.encode_portal_request(value) == data, verb
        assert m.decode_portal_request(m.encode_portal_request(value)) == value, verb


def check_extra_field_refused(m: ModuleType) -> None:
    for verb, payload in SAMPLES.items():
        assert not _accepts(m.decode_portal_request, frame({**payload, "uid": 0})), verb


def check_version_refused(m: ModuleType) -> None:
    for verb, payload in SAMPLES.items():
        for version in (2, 0, True, "1"):
            assert not _accepts(m.decode_portal_request, frame({**payload, "v": version})), verb
        without = {k: v for k, v in payload.items() if k != "v"}
        assert not _accepts(m.decode_portal_request, frame(without)), verb


def check_noncanonical_refused(m: ModuleType) -> None:
    canonical = frame(SAMPLES["fastpath.off"])
    assert _accepts(m.decode_portal_request, canonical)
    for body in (
        b'{"verb": "fastpath.off", "v": 1, "request_id": "r1"}',
        b'{"verb":"fastpath.off","v":1,"request_id":"r1"}',
        b'{"request_id":"r1","v":1,"verb":"fastpath.off"} ',
    ):
        assert json.loads(body) == SAMPLES["fastpath.off"]
        data = len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body
        assert data != canonical
        assert not _accepts(m.decode_portal_request, data), body
    assert not _accepts(m.decode_portal_request, canonical + b" ")
    assert not _accepts(m.decode_portal_request, canonical[:-1])


def check_admin_codec_refuses_portal_requests(m: ModuleType) -> None:
    for verb, payload in SAMPLES.items():
        assert not _accepts(m.decode_request, frame(payload)), verb
    for verb in EXPECTED_DEFERRED:
        assert not _accepts(m.decode_request, frame(_req(verb))), verb


def check_portal_codec_refuses_admin_requests(m: ModuleType) -> None:
    assert len(ADMIN_REQUEST_FRAMES) == len(AdminVerb)
    for data in ADMIN_REQUEST_FRAMES:
        assert not _accepts(m.decode_portal_request, data), data


def check_deferred_verbs_have_no_schema(m: ModuleType) -> None:
    for verb in EXPECTED_DEFERRED:
        for payload in (_req(verb), _req(verb, confirmed=True), _req(verb, typed=verb)):
            assert not _accepts(m.decode_portal_request, frame(payload)), verb
        assert not _accepts(m.decode_portal_reply, frame({**DONE_REPLY, "of": verb})), verb
        assert not _accepts(m.decode_portal_reply, frame({**READ_REPLY, "verb": verb})), verb


def _union_verbs(m: ModuleType) -> list[str]:
    verbs: list[str] = []
    for model in get_args(m.PortalRequest):
        (literal,) = get_args(model.model_fields["verb"].annotation)
        verbs.append(literal)
    return verbs


def check_verb_sets(m: ModuleType) -> None:
    union = _union_verbs(m)
    assert len(union) == len(set(union)) == 24
    schema = {v.value for v in m.PORTAL_SCHEMA_VERBS}
    deferred = {v.value: task for v, task in m.PORTAL_DEFERRED_VERBS.items()}
    assert set(union) == schema == set(SAMPLES)
    assert deferred == EXPECTED_DEFERRED
    assert not schema & set(deferred)
    learning = {v.value for v in m.PORTAL_LEARNING_VERBS}
    assert learning == {"learn.status"}
    assert not learning & (schema | set(deferred))
    recovery = {v.value for v in m.PORTAL_RECOVERY_VERBS}
    assert recovery == {"recovery.observations"}
    assert not recovery & (schema | set(deferred) | learning)
    promotion = {v.value for v in m.PORTAL_PROMOTION_VERBS}
    assert promotion == {"promotion.catalogue"}
    assert not promotion & (schema | set(deferred) | learning | recovery)
    assert schema | set(deferred) | learning | recovery | promotion == {
        v.value for v in m.PortalVerb
    }
    assert len(m.PortalVerb) == 37
    reads = {v.value for v in m.PORTAL_READ_VERBS}
    done = {v.value for v in m.PORTAL_DONE_VERBS}
    stream = {v.value for v in m.PORTAL_STREAM_VERBS}
    assert reads == EXPECTED_READS
    assert done == EXPECTED_DONE
    assert stream == {"backup.export"}
    assert len(reads) + len(done) + len(stream) == len(reads | done | stream) == 24
    assert set(get_args(m.PortalReadReply.model_fields["verb"].annotation)) == reads


_SHAPES = {
    PortalConfirmation.NONE: (False, False),
    PortalConfirmation.ONE_CLICK: (False, False),
    PortalConfirmation.ONE: (True, False),
    PortalConfirmation.TYPED: (False, True),
    PortalConfirmation.TIGHTEN_ONE_LOOSEN_TYPED: (True, True),
}


def check_confirmation_coherence(m: ModuleType) -> None:
    models = {get_args(c.model_fields["verb"].annotation)[0]: c for c in get_args(m.PortalRequest)}
    assert set(models) == set(SAMPLES)
    for verb, payload in SAMPLES.items():
        confirmation = PORTAL_VERB_SPECS[PortalVerb(verb)].confirmation
        fields = models[verb].model_fields
        assert ("confirmed" in fields, "typed" in fields) == _SHAPES[confirmation], verb
        if "confirmed" in fields:
            for wrong in (False, None, 1, "true"):
                bad = frame({**payload, "confirmed": wrong})
                assert not _accepts(m.decode_portal_request, bad), verb
            missing = {k: v for k, v in payload.items() if k != "confirmed"}
            assert not _accepts(m.decode_portal_request, frame(missing)), verb
        else:
            extra = frame({**payload, "confirmed": True})
            assert not _accepts(m.decode_portal_request, extra), verb


def check_fastpath_on_is_typed(m: ModuleType) -> None:
    assert m.FASTPATH_ON_TYPED == "FAST ON"
    base = _req("fastpath.on")
    assert _accepts(m.decode_portal_request, frame({**base, "typed": "FAST ON"}))
    assert not _accepts(m.decode_portal_request, frame(base))
    for typed in ("fast on", "FAST ON ", "FASTON", "", "fastpath.on", None, True):
        assert not _accepts(m.decode_portal_request, frame({**base, "typed": typed})), typed


def _settings(key: object, typed: object = None) -> bytes:
    return frame(_req("settings.set", key=key, value="1", confirmed=True, typed=typed))


SETTINGS_ALLOWED = (
    "notify.email.enabled",
    "notify.urgent_repeat_h",
    "notify.key_age.notice_days",
    "ui.locale",
    "bench.rows",
    "runtime.dash.sse.heartbeat_s",
    "runtime.dash.stale_ms.mark",
)
SETTINGS_FORBIDDEN = (
    "risk.limits.max_leverage",
    "learn.rate",
    "brain.seats",
    "phase.live_requires",
    "sec.vault",
    "exec.manual.max_per_min",
    "protect.watch.grace_s",
    "promo.gate",
)
SETTINGS_OUTSIDE = (
    "other.key",
    "runtime.dash.max_devices",
    "runtime.dash.allowed_clients",
    "runtime.dash.sse",
    "runtime.dash.stale_ms",
    "notify",
    "uix.locale",
    "limits.set",
)
SETTINGS_SBOX_MAIL = (
    "notify.email.to",
    "notify.email.from",
    "notify.smtp.host",
    "notify.smtp.port",
    "notify.smtp.tls",
    "notify.smtp.password",
)
SETTINGS_INCOMPLETE = ("notify.", "ui.", "runtime.dash.sse.", "ui..locale", "notify.email..to")


def check_settings_allowed(m: ModuleType) -> None:
    for key in SETTINGS_ALLOWED:
        assert _accepts(m.decode_portal_request, _settings(key)), key
        assert _accepts(m.decode_portal_request, _settings(key, key)), key
        assert m.require_settings_set_key(key) == key


def _settings_refused(m: ModuleType, keys: tuple[str, ...]) -> None:
    for key in keys:
        assert not _accepts(m.decode_portal_request, _settings(key)), key
        assert not _accepts(m.decode_portal_request, _settings(key, key)), key
        try:
            m.require_settings_set_key(key)
        except ValueError:
            continue
        raise AssertionError(f"require_settings_set_key admitted {key}")


def check_settings_forbidden_namespaces(m: ModuleType) -> None:
    assert {k.split(".")[0] for k in SETTINGS_FORBIDDEN} == {
        n.split(".")[0] for n in m.FORBIDDEN_SETTINGS_NAMESPACES
    }
    _settings_refused(m, SETTINGS_FORBIDDEN)


def check_settings_outside_the_pin(m: ModuleType) -> None:
    _settings_refused(m, SETTINGS_OUTSIDE)


def check_settings_sbox_mail_identity(m: ModuleType) -> None:
    _settings_refused(m, SETTINGS_SBOX_MAIL)


def check_settings_incomplete_keys(m: ModuleType) -> None:
    _settings_refused(m, SETTINGS_INCOMPLETE)


def check_settings_typed_repeats_the_key(m: ModuleType) -> None:
    assert _accepts(m.decode_portal_request, _settings("ui.locale", "ui.locale"))
    for typed in ("ui.theme", "ui.local", "UI.LOCALE", "", True, 1):
        assert not _accepts(m.decode_portal_request, _settings("ui.locale", typed)), typed
    without = _req("settings.set", key="ui.locale", value="1", confirmed=True)
    assert not _accepts(m.decode_portal_request, frame(without))


def _candles(**changes: object) -> bytes:
    return frame({**SAMPLES["market.candles"], **changes})


def check_candle_limit_bounds(m: ModuleType) -> None:
    assert m.PORTAL_CANDLES_MAX == 1000
    for limit in (1, 1000):
        assert _accepts(m.decode_portal_request, _candles(limit=limit)), limit
    for wrong in (0, -1, 1001, True, "10", None):
        assert not _accepts(m.decode_portal_request, _candles(limit=wrong)), wrong


def check_candle_before_ms(m: ModuleType) -> None:
    for before in (None, 0, 2**63 - 1):
        assert _accepts(m.decode_portal_request, _candles(before_ms=before)), before
    for wrong in (-1, 2**63, True, "5"):
        assert not _accepts(m.decode_portal_request, _candles(before_ms=wrong)), wrong


def check_candle_timeframe(m: ModuleType) -> None:
    for tf in Timeframe:
        assert _accepts(m.decode_portal_request, _candles(tf=tf.value)), tf
    for wrong in ("1s", "1M", "2h", "15M", "", None, 15):
        assert not _accepts(m.decode_portal_request, _candles(tf=wrong)), wrong


def check_symbol_is_a_reference_symbol(m: ModuleType) -> None:
    for verb in ("market.watch", "market.unwatch", "market.candles"):
        for symbol in ("BTC-USDT", "btcusdt", "BTC USDT", "", None, 5, "X" * 200):
            bad = frame({**SAMPLES[verb], "symbol": symbol})
            assert not _accepts(m.decode_portal_request, bad), (verb, symbol)


def check_income_window(m: ModuleType) -> None:
    base = SAMPLES["account.income"]
    assert _accepts(m.decode_portal_request, frame({**base, "from_ms": 5, "to_ms": 6}))
    for start, end in ((5, 5), (6, 5), (-1, 5), (0, 2**63), (None, 5), (5, None)):
        bad = frame({**base, "from_ms": start, "to_ms": end})
        assert not _accepts(m.decode_portal_request, bad), (start, end)


def check_list_limits(m: ModuleType) -> None:
    for verb in ("outage.list", "notify.list"):
        for limit in (1, admin_wire.MAX_ROWS):
            assert _accepts(m.decode_portal_request, frame({**SAMPLES[verb], "limit": limit}))
        for wrong in (0, admin_wire.MAX_ROWS + 1, True, None):
            bad = frame({**SAMPLES[verb], "limit": wrong})
            assert not _accepts(m.decode_portal_request, bad), (verb, wrong)


def check_event_id_grammar(m: ModuleType) -> None:
    base = SAMPLES["notify.ack"]
    for event_id in ("a", "A1_b.c:d-e", "x" * 128):
        assert notify_model._IDENTITY.fullmatch(event_id) is not None
        assert _accepts(m.decode_portal_request, frame({**base, "event_id": event_id}))
    for wrong in ("", ":a", "a b", "a/b", "x" * 129, "a\n", "حدث", None, 7):
        assert not isinstance(wrong, str) or notify_model._IDENTITY.fullmatch(wrong) is None
        bad = frame({**base, "event_id": wrong})
        assert not _accepts(m.decode_portal_request, bad), wrong


def check_refusal_codes(m: ModuleType) -> None:
    admin = {c.name: c.value for c in m.RefusalCode}
    assert admin == {c.name: c.value for c in RefusalCode}
    assert list(admin) == [
        "BAD_REQUEST",
        "PEER_REFUSED",
        "UNAVAILABLE",
        "LIMIT",
        "EDIT_ON_SAFE_BOX_PAGE",
        "CONDITION_HOLDS",
        "AUDIT_FAILED",
        "REFUSED",
    ]
    portal = {c.name: c.value for c in m.PortalRefusalCode}
    assert portal == {**admin, "RATE_CAPPED": "RATE_CAPPED"}
    for code in portal:
        data = frame({**REFUSED_REPLY, "code": code})
        assert _accepts(m.decode_portal_reply, data), code
        assert m.encode_portal_reply(m.decode_portal_reply(data)) == data
        assert _accepts(m.decode_reply, data) is (code != "RATE_CAPPED"), code


def check_refused_reply_holds_closed_codes(m: ModuleType) -> None:
    for code in ("-2015 Invalid API-key", "rate_capped", "", None, 429):
        assert not _accepts(m.decode_portal_reply, frame({**REFUSED_REPLY, "code": code})), code


def check_replies_round_trip(m: ModuleType) -> None:
    for payload in (READ_REPLY, DONE_REPLY, REFUSED_REPLY):
        data = frame(payload)
        assert _accepts(m.decode_portal_reply, data), payload["verb"]
        value = m.decode_portal_reply(data)
        assert m.encode_portal_reply(value) == data
        assert not _accepts(m.decode_portal_reply, frame({**payload, "uid": 0}))
        assert not _accepts(m.decode_portal_reply, frame({**payload, "v": 2}))
    for verb in EXPECTED_READS:
        assert _accepts(m.decode_portal_reply, frame({**READ_REPLY, "verb": verb})), verb
    for verb in EXPECTED_DONE:
        assert _accepts(m.decode_portal_reply, frame({**DONE_REPLY, "of": verb})), verb


def check_done_reply_names_a_done_verb(m: ModuleType) -> None:
    for verb in (*EXPECTED_READS, "backup.export", "live.stop", "done"):
        assert not _accepts(m.decode_portal_reply, frame({**DONE_REPLY, "of": verb})), verb


def check_read_reply_names_a_read_verb(m: ModuleType) -> None:
    for verb in (*EXPECTED_DONE, "backup.export", "orders.list", "account.update"):
        assert not _accepts(m.decode_portal_reply, frame({**READ_REPLY, "verb": verb})), verb


def check_read_reply_rows(m: ModuleType) -> None:
    def rows(value: object) -> bytes:
        return frame({**READ_REPLY, "rows": value})

    assert m.PORTAL_MAX_ROWS == 1000
    assert _accepts(m.decode_portal_reply, rows([]))
    assert _accepts(m.decode_portal_reply, rows([[["a", 1]]] * 1000))
    assert not _accepts(m.decode_portal_reply, rows([[["a", 1]]] * 1001))
    assert not _accepts(m.decode_portal_reply, rows([[["a", 1], ["a", 2]]]))
    assert not _accepts(m.decode_portal_reply, rows([[]]))
    assert not _accepts(m.decode_portal_reply, rows([[["Bad Name", 1]]]))
    assert not _accepts(m.decode_portal_reply, rows([[["a", {"nested": 1}]]]))


def check_reply_codecs_stay_apart(m: ModuleType) -> None:
    admin_replies = (
        ReadReply(v=1, request_id="r1", verb="orders.list", as_of_utc_ns=5, rows=()),
        AccountUpdate(v=1, request_id="r2", verb="account.update", seq=0, as_of_utc_ns=6, rows=()),
        DoneReply(
            v=1, request_id="r3", verb="done", of=AdminVerb.LIVE_STOP, audit_id=None, code=None
        ),
    )
    for reply in admin_replies:
        data = encode_reply(reply)
        assert _accepts(m.decode_reply, data)
        assert not _accepts(m.decode_portal_reply, data), reply.verb
    for payload in (READ_REPLY, DONE_REPLY, REFUSED_REPLY):
        assert _accepts(m.decode_portal_reply, frame(payload))
        assert not _accepts(m.decode_reply, frame(payload)), payload["verb"]
    # A refusal with a Phase 5 code is one shape on core.sock: the same bytes in both codecs.
    shared = RefusedReply(v=1, request_id="r4", verb="refused", code=RefusalCode.PEER_REFUSED)
    assert m.encode_portal_reply(m.decode_portal_reply(encode_reply(shared))) == encode_reply(
        shared
    )


def _hardening_anchors() -> list[str]:
    rows = json.loads(
        (PROJECT_ROOT / "tests/hardening/h5/rows/protect.json").read_text(encoding="utf-8")
    )
    found: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            if node.get("module") == "trader_domain.admin_wire":
                found.append(node["anchor"])
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(rows)
    # tests/hardening/h3/test_tripwire_mutations.py:_admin_wire_with_live_go
    found.append('    RECON_RESOLVE = "recon.resolve"\n')
    found.append(
        "        AdminVerb.RECON_RESOLVE: VerbRule("
        "VerbKind.AUTHORITY, _HUMAN, Confirmation.TYPED_REASON),\n"
    )
    return list(dict.fromkeys(found))


def repeated_anchors(source: str) -> list[str]:
    return [anchor for anchor in _hardening_anchors() if source.count(anchor) != 1]


# --- the real module passes every check ---------------------------------------------------------

CHECKS: tuple[Check, ...] = (
    check_round_trips,
    check_extra_field_refused,
    check_version_refused,
    check_noncanonical_refused,
    check_admin_codec_refuses_portal_requests,
    check_portal_codec_refuses_admin_requests,
    check_deferred_verbs_have_no_schema,
    check_verb_sets,
    check_confirmation_coherence,
    check_fastpath_on_is_typed,
    check_settings_allowed,
    check_settings_forbidden_namespaces,
    check_settings_outside_the_pin,
    check_settings_sbox_mail_identity,
    check_settings_incomplete_keys,
    check_settings_typed_repeats_the_key,
    check_candle_limit_bounds,
    check_candle_before_ms,
    check_candle_timeframe,
    check_symbol_is_a_reference_symbol,
    check_income_window,
    check_list_limits,
    check_event_id_grammar,
    check_refusal_codes,
    check_refused_reply_holds_closed_codes,
    check_replies_round_trip,
    check_done_reply_names_a_done_verb,
    check_read_reply_names_a_read_verb,
    check_read_reply_rows,
    check_reply_codecs_stay_apart,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(admin_wire)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: an executed copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not admin_wire
    for check in CHECKS:
        check(copy)


def test_the_phase_5_contract_is_unchanged() -> None:
    assert set(get_args(admin_wire.AdminRequest)) == {type(r) for r in taw.REQUESTS}
    assert len(get_args(admin_wire.AdminRequest)) == len(AdminVerb) == len(admin_wire.VERB_RULES)
    assert not {v.value for v in AdminVerb} & {v.value for v in PortalVerb}
    assert get_args(admin_wire.AdminReply) == (ReadReply, AccountUpdate, DoneReply, RefusedReply)
    assert not set(get_args(admin_wire.PortalRequest)) & set(get_args(admin_wire.AdminRequest))
    assert not set(get_args(admin_wire.PortalReply)) & set(get_args(admin_wire.AdminReply))


def test_the_event_id_grammar_is_the_notify_model_identity() -> None:
    (constraints,) = [
        meta for meta in get_args(admin_wire._EventId)[1:] if hasattr(meta, "pattern")
    ]
    assert constraints.pattern == f"^{notify_model._IDENTITY.pattern}$"
    assert "event_id" in notify_model._IDENTITY_FIELDS


def test_the_hardening_anchors_stay_unique() -> None:
    anchors = _hardening_anchors()
    assert len(anchors) == len(set(anchors)) == 4
    assert "    code: RefusalCode\n" in anchors
    assert repeated_anchors(REAL) == []
    for anchor in anchors:  # the mutant: one more copy of an anchor line
        assert repeated_anchors(REAL + anchor) == [anchor]
        assert repeated_anchors(REAL.replace(anchor, "")) == [anchor]


# --- one fault per control ----------------------------------------------------------------------

LAX_PACK = (" or _pack(value) != frame", "")
LAX_CANONICAL = (
    (
        "        if canonical_bytes(loads_strict(payload)) != payload:\n"
        '            raise WireError("noncanonical frame")\n'
    ),
    "",
)
EXTRA_IGNORED = (
    'frozen=True, strict=True, extra="forbid"',
    'frozen=True, strict=True, extra="ignore"',
)
ANY_VERSION_FIELD = (
    "class _Request(_Wire):\n    v: Literal[1]\n",
    "class _Request(_Wire):\n    v: int\n",
)
ANY_VERSION_VALIDATOR = (
    "        if type(value) is not int or value != 1:\n",
    "        if False:\n",
)
ALLOW_RISK_LIMITS = (
    '    {"notify.", "ui.", "bench.", "runtime.dash.sse.", "runtime.dash.stale_ms."}\n',
    (
        '    {"notify.", "ui.", "bench.", "runtime.dash.sse.", "runtime.dash.stale_ms.",'
        ' "risk.limits.", "learn.", "brain.", "phase.", "sec.", "exec.", "protect.", "promo."}\n'
    ),
)
NO_FORBIDDEN_GUARD = (
    (
        "    if any(key.startswith(prefix) for prefix in FORBIDDEN_SETTINGS_NAMESPACES):\n"
        '        raise ValueError("settings key is in a forbidden namespace")\n'
    ),
    "",
)
_PORTAL_ROWS = (
    "    rows: Annotated[tuple[Row, ...], Field(max_length=PORTAL_MAX_ROWS)]\n\n"
    '    @model_validator(mode="after")\n'
    "    def unique_fields(self) -> Self:\n"
)
PORTAL_ROWS_NOT_CHECKED = (
    _PORTAL_ROWS + "        for row in self.rows:\n",
    _PORTAL_ROWS + "        for row in ():\n",
)

SINGLE_FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    ("a schema leaves the union", check_round_trips, (("    | SettingsSetRequest\n", ""),)),
    (
        "a field is renamed on the wire",
        check_round_trips,
        (("    before_ms: _Nat | None\n", "    before: _Nat | None\n"),),
    ),
    ("extra fields pass", check_extra_field_refused, (EXTRA_IGNORED, LAX_PACK)),
    ("any version passes", check_version_refused, (ANY_VERSION_FIELD, ANY_VERSION_VALIDATOR)),
    ("noncanonical frames pass", check_noncanonical_refused, (LAX_CANONICAL, LAX_PACK)),
    (
        "core.sock decodes a portal verb",
        check_admin_codec_refuses_portal_requests,
        (('    verb: Literal["live.stop"]\n', '    verb: Literal["fastpath.off"]\n'),),
    ),
    (
        "the portal codec decodes a Phase 5 verb",
        check_portal_codec_refuses_admin_requests,
        (('    verb: Literal["fastpath.off"]\n', '    verb: Literal["live.stop"]\n'),),
    ),
    (
        "a deferred verb gets a done reply",
        check_deferred_verbs_have_no_schema,
        (
            (
                "        if self.of not in PORTAL_DONE_VERBS:\n",
                "        if self.of in PORTAL_DONE_VERBS:\n",
            ),
        ),
    ),
    (
        "a deferred verb gets an invented request",
        check_deferred_verbs_have_no_schema,
        (
            (
                '    verb: Literal["live.ladder.step_down"]\n',
                '    verb: Literal["live.ladder.unfreeze"]\n',
            ),
        ),
    ),
    (
        "a deferred verb loses its owner",
        check_verb_sets,
        (('        PortalVerb.AUDIT_TAIL: "FN13",\n', ""),),
    ),
    (
        "a deferred verb changes owner",
        check_verb_sets,
        (
            (
                '        PortalVerb.LIVE_LADDER_UNFREEZE: "FN4",\n',
                '        PortalVerb.LIVE_LADDER_UNFREEZE: "FN6",\n',
            ),
        ),
    ),
    (
        "a read verb is answered by done",
        check_verb_sets,
        (
            (
                "        PortalVerb.NOTIFY_ACK,\n",
                "        PortalVerb.NOTIFY_ACK,\n        PortalVerb.NOTIFY_LIST,\n",
            ),
        ),
    ),
    (
        "a one-confirmation verb needs none",
        check_confirmation_coherence,
        (
            (
                "class LadderStepDownRequest(_Confirmed):\n",
                "class LadderStepDownRequest(_Request):\n",
            ),
        ),
    ),
    (
        "a one-click verb asks a confirmation",
        check_confirmation_coherence,
        (("class FastpathOffRequest(_Request):\n", "class FastpathOffRequest(_Confirmed):\n"),),
    ),
    (
        "confirmed accepts false",
        check_confirmation_coherence,
        (("    confirmed: Literal[True]\n", "    confirmed: bool\n"),),
    ),
    (
        "fastpath.on accepts any text",
        check_fastpath_on_is_typed,
        (('    typed: Literal["FAST ON"]\n', "    typed: _Text\n"),),
    ),
    (
        "a pinned namespace is dropped",
        check_settings_allowed,
        (
            (
                '    {"notify.", "ui.", "bench.", "runtime.dash.sse.", "runtime.dash.stale_ms."}\n',
                '    {"notify.", "ui.", "runtime.dash.sse.", "runtime.dash.stale_ms."}\n',
            ),
        ),
    ),
    (
        "settings.set accepts risk.limits.* and every forbidden namespace",
        check_settings_forbidden_namespaces,
        (ALLOW_RISK_LIMITS, NO_FORBIDDEN_GUARD),
    ),
    (
        "settings.set accepts keys outside the pin",
        check_settings_outside_the_pin,
        (
            (
                "    if not any(key.startswith(prefix) for prefix in SETTINGS_SET_NAMESPACES):\n",
                "    if False:\n",
            ),
        ),
    ),
    (
        "settings.set never checks the key",
        check_settings_outside_the_pin,
        (("        require_settings_set_key(self.key)\n", ""),),
    ),
    (
        "settings.set accepts the mail addresses",
        check_settings_sbox_mail_identity,
        (("    if key in SBOX_MAIL_SETTINGS_KEYS or any(\n", "    if any(\n"),),
    ),
    (
        "settings.set accepts notify.smtp.*",
        check_settings_sbox_mail_identity,
        (
            (
                'SBOX_MAIL_SETTINGS_NAMESPACES: Final = frozenset({"notify.smtp."})\n',
                "SBOX_MAIL_SETTINGS_NAMESPACES: Final[frozenset[str]] = frozenset()\n",
            ),
        ),
    ),
    (
        "settings.set accepts a namespace as a key",
        check_settings_incomplete_keys,
        (
            (
                '    if type(key) is not str or key.endswith(".") or ".." in key:\n',
                "    if type(key) is not str:\n",
            ),
        ),
    ),
    (
        "settings.set accepts another key typed",
        check_settings_typed_repeats_the_key,
        (
            (
                "        if self.typed is not None and self.typed != self.key:\n",
                "        if False:\n",
            ),
        ),
    ),
    (
        "the candle limit is off by one",
        check_candle_limit_bounds,
        (
            (
                "Field(strict=True, ge=1, le=PORTAL_CANDLES_MAX)]",
                "Field(strict=True, ge=1, le=PORTAL_CANDLES_MAX + 1)]",
            ),
        ),
    ),
    (
        "the candle limit admits zero",
        check_candle_limit_bounds,
        (
            (
                "Field(strict=True, ge=1, le=PORTAL_CANDLES_MAX)]",
                "Field(strict=True, ge=0, le=PORTAL_CANDLES_MAX)]",
            ),
        ),
    ),
    (
        "before_ms admits a negative time",
        check_candle_before_ms,
        (("    before_ms: _Nat | None\n", "    before_ms: int | None\n"),),
    ),
    ("tf admits any text", check_candle_timeframe, (("    tf: Timeframe\n", "    tf: _Text\n"),)),
    (
        "a watched symbol is any text",
        check_symbol_is_a_reference_symbol,
        (
            (
                '    verb: Literal["market.unwatch"]\n    symbol: ReferenceSymbol\n',
                '    verb: Literal["market.unwatch"]\n    symbol: _Text\n',
            ),
        ),
    ),
    (
        "an empty income window passes",
        check_income_window,
        (("        if self.from_ms >= self.to_ms:\n", "        if self.from_ms > self.to_ms:\n"),),
    ),
    (
        "a list limit is unbounded",
        check_list_limits,
        (
            (
                '    verb: Literal["notify.list"]\n    limit: _Limit\n',
                '    verb: Literal["notify.list"]\n    limit: _Nat\n',
            ),
        ),
    ),
    (
        "an event id is free text",
        check_event_id_grammar,
        (("    event_id: _EventId\n", "    event_id: _Text\n"),),
    ),
    (
        "RATE_CAPPED is missing",
        check_refusal_codes,
        (('    RATE_CAPPED = "RATE_CAPPED"\n', ""),),
    ),
    (
        "RATE_CAPPED joins the Phase 5 codes",
        check_refusal_codes,
        (
            (
                '    REFUSED = "REFUSED"\n\n\n_Nat',
                '    REFUSED = "REFUSED"\n    RATE_CAPPED = "RATE_CAPPED"\n\n\n_Nat',
            ),
        ),
    ),
    (
        "a portal code is missing",
        check_refusal_codes,
        (
            (
                '    AUDIT_FAILED = "AUDIT_FAILED"\n    REFUSED = "REFUSED"\n    RATE_CAPPED',
                '    REFUSED = "REFUSED"\n    RATE_CAPPED',
            ),
        ),
    ),
    (
        "a refused reply carries raw text",
        check_refused_reply_holds_closed_codes,
        (("    code: PortalRefusalCode\n", "    code: PortalRefusalCode | str\n"),),
    ),
    (
        "a done verb loses its reply",
        check_replies_round_trip,
        (("        PortalVerb.FASTPATH_ON,\n", ""),),
    ),
    (
        "a read verb loses its reply",
        check_replies_round_trip,
        (('        "wizard.status",\n        "outage.list",\n', '        "outage.list",\n'),),
    ),
    (
        "done names any portal verb",
        check_done_reply_names_a_done_verb,
        (
            (
                "        if self.of not in PORTAL_DONE_VERBS:\n",
                "        if self.of not in PortalVerb:\n",
            ),
        ),
    ),
    (
        "a read reply names a done verb",
        check_read_reply_names_a_read_verb,
        (
            (
                '        "wizard.status",\n        "outage.list",\n',
                '        "wizard.status",\n        "market.watch",\n        "outage.list",\n',
            ),
        ),
    ),
    (
        "the read reply is unbounded",
        check_read_reply_rows,
        (("Field(max_length=PORTAL_MAX_ROWS)]", "Field(max_length=PORTAL_MAX_ROWS + 1)]"),),
    ),
    (
        "a portal row repeats a field",
        check_read_reply_rows,
        (PORTAL_ROWS_NOT_CHECKED,),
    ),
    (
        "the portal done reply names a Phase 5 verb",
        check_reply_codecs_stay_apart,
        (
            ("    of: PortalVerb\n", "    of: PortalVerb | AdminVerb\n"),
            ("        if self.of not in PORTAL_DONE_VERBS:\n", "        if False:\n"),
        ),
    ),
    (
        "core.sock decodes RATE_CAPPED",
        check_reply_codecs_stay_apart,
        (("    code: RefusalCode\n", '    code: RefusalCode | Literal["RATE_CAPPED"]\n'),),
    ),
)


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _name, check, changes in SINGLE_FAULTS],
    ids=[name for name, _check, _changes in SINGLE_FAULTS],
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    check(admin_wire)
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert {check for _name, check, _changes in SINGLE_FAULTS} == set(CHECKS)


@pytest.mark.parametrize(
    ("check", "first", "second"),
    [
        (check_extra_field_refused, EXTRA_IGNORED, LAX_PACK),
        (check_version_refused, ANY_VERSION_FIELD, ANY_VERSION_VALIDATOR),
        (check_noncanonical_refused, LAX_CANONICAL, LAX_PACK),
        (check_settings_forbidden_namespaces, ALLOW_RISK_LIMITS, NO_FORBIDDEN_GUARD),
    ],
    ids=["extra", "version", "noncanonical", "forbidden-namespace"],
)
def test_overlapping_guards_each_hold_alone(
    mutant: Mutant, check: Check, first: tuple[str, str], second: tuple[str, str]
) -> None:
    """Lesson 46: these refusals have two guards. Removing either one alone is still refused (so
    neither single mutant can bite); only the combined mutant above admits the fault."""
    check(mutant(first))
    check(mutant(second))
    _bites(check, mutant(first, second))
