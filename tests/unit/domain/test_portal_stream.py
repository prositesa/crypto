"""P17 FN0/FN2: the portal stream envelope and its pure resume, order and liveness decisions.

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_stream`` and once on an executed copy of the real source with one fault,
and the faulty copy must turn it RED (lesson 81). Refusals with two guards hold with either guard
alone, and only the combined fault admits the bad input (lesson 46).
"""

import json
import sys
from collections.abc import Callable, Mapping
from functools import cache
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from trader_domain import portal_stream
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES, WireError

SOURCE_PATH = Path(portal_stream.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Payload = dict[str, Any]
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]

_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch) -> Mutant:
    """Build an executed copy of the real portal_stream text with each (old, new) applied once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        name = f"trader_domain.p17_portal_stream_mutant_{next(_serial)}"
        module = ModuleType(name)
        module.__file__ = str(SOURCE_PATH)
        monkeypatch.setitem(sys.modules, name, module)
        exec(compile(source, str(SOURCE_PATH), "exec"), module.__dict__)  # noqa: S102 - mutant
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    try:
        check(module)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


def _accepts(m: ModuleType, data: bytes) -> bool:
    try:
        m.decode_frame(data)
    except WireError:
        return False
    return True


def _refuses_value(call: Callable[[], object]) -> bool:
    try:
        call()
    except ValueError:
        return True
    return False


# --- wire samples (plain JSON payloads, built independently of the module) ---------------------

HELLO: Payload = {
    "v": 1,
    "kind": "hello",
    "topic": "stream",
    "seq": 7,
    "as_of_ms": 1_000,
    "epoch": "boot42",
    "topics": ["book", "orders"],
}
SNAPSHOT: Payload = {
    "v": 1,
    "kind": "snapshot",
    "topic": "orders",
    "seq": 8,
    "as_of_ms": 1_001,
    "rows": [[["id", "o1"], ["qty", "0.010"], ["open", True], ["n", 3], ["note", None]]],
}
EMPTY_SNAPSHOT: Payload = {**SNAPSHOT, "rows": []}
DELTA: Payload = {
    "v": 1,
    "kind": "delta",
    "topic": "book",
    "seq": 9,
    "as_of_ms": 1_002,
    "rows": [[["side", "bid"], ["px", "64000.5"]]],
}
HEARTBEAT: Payload = {"v": 1, "kind": "heartbeat", "topic": "stream", "seq": 10, "as_of_ms": 6_000}
RESYNC: Payload = {
    "v": 1,
    "kind": "resync",
    "topic": "marks",
    "seq": 11,
    "as_of_ms": 6_001,
    "reason": "OVERFLOW",
}
SAMPLES: tuple[Payload, ...] = (HELLO, SNAPSHOT, EMPTY_SNAPSHOT, DELTA, HEARTBEAT, RESYNC)


def wire(payload: object) -> bytes:
    return canonical_bytes(payload)


@cache
def _sized_snapshot(target: int) -> bytes:
    """A schema-valid canonical snapshot of exactly ``target`` bytes, measured, not assumed.

    Filler rows hold eight 500-character fields (rows and fields stay within MAX_ROWS and
    MAX_FIELDS); a final row takes 400-character fields until at most 500 bytes remain, and its
    last field takes exactly the rest (within the 512-character text bound)."""

    def size(rows: list[list[list[str]]]) -> int:
        return len(wire({**SNAPSHOT, "rows": rows}))

    filler = [[f"f{i}", "x" * 500] for i in range(8)]
    rows: list[list[list[str]]] = []
    while size([*rows, filler, [["t0", ""]]]) <= target:
        rows.append(filler)
    tail: list[list[str]] = []
    while (gap := target - size([*rows, [*tail, [f"t{len(tail)}", ""]]])) > 500:
        tail.append([f"t{len(tail)}", "x" * 400])
    data = wire({**SNAPSHOT, "rows": [*rows, [*tail, [f"t{len(tail)}", "x" * gap]]]})
    assert len(data) == target, (len(data), target)
    return data


# --- the checks: each takes the module under test -----------------------------------------------


def check_frames_round_trip(m: ModuleType) -> None:
    kinds = {
        "hello": m.HelloFrame,
        "snapshot": m.SnapshotFrame,
        "delta": m.DeltaFrame,
        "heartbeat": m.HeartbeatFrame,
        "resync": m.ResyncFrame,
    }
    for payload in SAMPLES:
        data = wire(payload)
        assert _accepts(m, data), payload["kind"]
        frame = m.decode_frame(data)
        assert type(frame) is kinds[payload["kind"]]
        assert frame.seq == payload["seq"]
        assert frame.as_of_ms == payload["as_of_ms"]
        assert m.encode_frame(frame) == data
        assert json.loads(m.encode_frame(frame)) == payload


def check_extra_field_refused(m: ModuleType) -> None:
    for payload in SAMPLES:
        assert not _accepts(m, wire({**payload, "zzz": 1}))


def check_version_refused(m: ModuleType) -> None:
    for version in (2, 0, True, "1"):
        assert not _accepts(m, wire({**SNAPSHOT, "v": version}))
    assert _accepts(m, wire(SNAPSHOT))


def check_noncanonical_refused(m: ModuleType) -> None:
    spaced = json.dumps(SNAPSHOT).encode("utf-8")
    assert spaced != wire(SNAPSHOT)
    assert not _accepts(m, spaced)
    reordered = json.dumps(dict(reversed(list(SNAPSHOT.items()))), separators=(",", ":"))
    assert not _accepts(m, reordered.encode("utf-8"))


def check_oversize_decode_refused(m: ModuleType) -> None:
    assert _accepts(m, _sized_snapshot(MAX_FRAME_BYTES))
    assert not _accepts(m, _sized_snapshot(MAX_FRAME_BYTES + 1))
    assert not _accepts(m, b"")


def check_oversize_encode_refused(m: ModuleType) -> None:
    exact = m.decode_frame(_sized_snapshot(MAX_FRAME_BYTES))
    assert len(m.encode_frame(exact)) == MAX_FRAME_BYTES
    big = m.SnapshotFrame.model_validate_json(_sized_snapshot(MAX_FRAME_BYTES + 1), strict=True)
    try:
        encoded = m.encode_frame(big)
    except WireError:
        return
    raise AssertionError(f"an oversize frame of {len(encoded)} bytes was encoded")


def check_unknown_topic_refused(m: ModuleType) -> None:
    assert not _accepts(m, wire({**DELTA, "topic": "trades"}))
    assert not _accepts(m, wire({**SNAPSHOT, "topic": "Book"}))


def check_topic_roles(m: ModuleType) -> None:
    assert not _accepts(m, wire({**DELTA, "topic": "stream"}))
    assert not _accepts(m, wire({**SNAPSHOT, "topic": "stream"}))
    assert not _accepts(m, wire({**RESYNC, "topic": "stream"}))
    assert not _accepts(m, wire({**HEARTBEAT, "topic": "book"}))
    assert not _accepts(m, wire({**HELLO, "topic": "book"}))


def check_hello_topics(m: ModuleType) -> None:
    assert not _accepts(m, wire({**HELLO, "topics": ["book", "book"]}))
    assert not _accepts(m, wire({**HELLO, "topics": ["stream"]}))
    assert not _accepts(m, wire({**HELLO, "topics": []}))
    assert not _accepts(m, wire({**HELLO, "epoch": "boot-42"}))


def check_hello_names_known_topics(m: ModuleType) -> None:
    assert not _accepts(m, wire({**HELLO, "topics": ["book", "trades"]}))


def check_rows_bounded(m: ModuleType) -> None:
    assert not _accepts(m, wire({**DELTA, "rows": []}))
    assert not _accepts(m, wire({**DELTA, "rows": [[["px", "1"], ["px", "2"]]]}))
    assert not _accepts(m, wire({**SNAPSHOT, "rows": [[["id", "a"], ["id", "b"]]]}))
    floated = wire({**SNAPSHOT, "rows": [[["id", "1.5"]]]}).replace(b'"1.5"', b"1.5")
    assert not _accepts(m, floated)
    assert not _accepts(m, wire({**SNAPSHOT, "rows": [[["Id", "a"]]]}))
    assert not _accepts(m, wire({**HEARTBEAT, "rows": []}))


def check_unknown_kind_refused(m: ModuleType) -> None:
    assert not _accepts(m, wire({**DELTA, "kind": "replay"}))
    assert not _accepts(m, wire({**RESYNC, "reason": "BECAUSE"}))


def check_resume_never_replays(m: ModuleType) -> None:
    assert [s.value for s in m.StreamStart] == ["SNAPSHOT_THEN_DELTAS"]
    cases = (
        (None, "FRESH"),
        ("boot42.10", "RESUMED"),
        ("boot42.0", "RESUMED"),
        ("boot42.20", "RESUMED"),
        ("boot41.10", "EPOCH_MISMATCH"),
        ("boot42.21", "AHEAD_OF_SERVER"),
        ("boot42.010", "MALFORMED"),
        ("boot42", "MALFORMED"),
        ("boot42.-1", "MALFORMED"),
        ("", "MALFORMED"),
        ("b" * 60 + ".1", "MALFORMED"),
    )
    for last, reason in cases:
        plan = m.resume_plan(last, "boot42", 20)
        assert plan.start is m.StreamStart.SNAPSHOT_THEN_DELTAS
        assert plan.reason.value == reason, (last, plan.reason)
        assert plan.hello_seq == 21
    assert m.event_id("boot42", 20) == "boot42.20"
    assert m.resume_plan(m.event_id("boot42", 20), "boot42", 20).reason.value == "RESUMED"
    assert _refuses_value(lambda: m.resume_plan(None, "bad epoch", 1))
    assert _refuses_value(lambda: m.resume_plan(None, "boot42", -1))
    assert _refuses_value(lambda: m.resume_plan(None, "boot42", current_seq=True))
    assert _refuses_value(lambda: m.event_id("boot42", -1))


def _frame(m: ModuleType, payload: Payload, seq: int) -> Any:
    return m.decode_frame(wire({**payload, "seq": seq}))


def check_seq_order(m: ModuleType) -> None:
    decide = m.accept_next
    assert decide(None, _frame(m, HELLO, 7)).value == "ACCEPT"
    assert decide(None, _frame(m, DELTA, 7)).value == "HELLO_EXPECTED"
    assert decide(7, _frame(m, SNAPSHOT, 8)).value == "ACCEPT"
    assert decide(8, _frame(m, DELTA, 9)).value == "ACCEPT"
    assert decide(9, _frame(m, DELTA, 9)).value == "DUPLICATE"
    assert decide(9, _frame(m, DELTA, 8)).value == "OUT_OF_ORDER"
    assert decide(9, _frame(m, HEARTBEAT, 3)).value == "OUT_OF_ORDER"
    assert decide(9, _frame(m, DELTA, 11)).value == "GAP"
    assert decide(9, _frame(m, HELLO, 10)).value == "SECOND_HELLO"
    assert decide(9, _frame(m, HEARTBEAT, 10)).value == "ACCEPT"
    assert _refuses_value(lambda: decide(prev_seq=True, frame=_frame(m, DELTA, 2)))
    assert _refuses_value(lambda: decide(-1, _frame(m, DELTA, 0)))


def check_plan_rates(m: ModuleType) -> None:
    policy = m.DEFAULT_POLICY
    assert (policy.list_hz, policy.mark_hz) == (1, 1)
    assert (policy.book_hz_desktop, policy.book_hz_phone) == (5, 2)
    assert (policy.heartbeat_ms, policy.client_dead_ms) == (5_000, 15_000)
    topic, kind = m.StreamTopic, m.ClientKind
    lists = (topic.ACCOUNT, topic.ORDERS, topic.FILLS, topic.POSITIONS, topic.RISK, topic.NOTIFY)
    expected = {
        **{(t, k): 1_000 for t in lists for k in kind},
        (topic.MARKS, kind.DESKTOP): 1_000,
        (topic.MARKS, kind.PHONE): 1_000,
        (topic.BOOK, kind.DESKTOP): 200,
        (topic.BOOK, kind.PHONE): 500,
    }
    assert set(expected) == {(t, k) for t in m.DATA_TOPICS for k in kind}
    for (t, k), interval in expected.items():
        assert policy.interval_ms(t, k) == interval
        assert not m.coalesce_due(t, k, 10_000, 10_000 + interval - 1)
        assert m.coalesce_due(t, k, 10_000, 10_000 + interval)
        assert m.coalesce_due(t, k, None, 0)
    assert _refuses_value(lambda: policy.interval_ms(topic.STREAM, kind.DESKTOP))
    assert _refuses_value(lambda: m.coalesce_due("book", kind.DESKTOP, 0, 1))


def check_custom_rates(m: ModuleType) -> None:
    policy = m.StreamPolicy(book_hz_desktop=3, book_hz_phone=1, list_hz=2, mark_hz=4)
    topic, kind = m.StreamTopic, m.ClientKind
    assert policy.interval_ms(topic.BOOK, kind.DESKTOP) == 334  # ceil: never faster than 3 Hz
    assert policy.interval_ms(topic.BOOK, kind.PHONE) == 1_000
    assert policy.interval_ms(topic.ORDERS, kind.PHONE) == 500
    assert policy.interval_ms(topic.MARKS, kind.DESKTOP) == 250
    assert not m.coalesce_due(topic.BOOK, kind.DESKTOP, 0, 333, policy)
    assert m.coalesce_due(topic.BOOK, kind.DESKTOP, 0, 334, policy)


def check_liveness_boundaries(m: ModuleType) -> None:
    assert not m.heartbeat_due(1_000, 5_999)
    assert m.heartbeat_due(1_000, 6_000)
    assert not m.client_dead(1_000, 15_999)
    assert m.client_dead(1_000, 16_000)
    policy = m.StreamPolicy(heartbeat_ms=2_000, client_dead_ms=7_000)
    assert not m.heartbeat_due(0, 1_999, policy)
    assert m.heartbeat_due(0, 2_000, policy)
    assert not m.client_dead(0, 6_999, policy)
    assert m.client_dead(0, 7_000, policy)


def check_policy_validated(m: ModuleType) -> None:
    for bad in (
        {"list_hz": 0},
        {"mark_hz": True},
        {"book_hz_desktop": 1_001},
        {"book_hz_phone": 2.0},
        {"heartbeat_ms": 0},
        {"heartbeat_ms": 5_000, "client_dead_ms": 5_000},
        {"heartbeat_ms": 6_000, "client_dead_ms": 5_000},
    ):

        def build(fields: Mapping[str, object] = bad) -> object:
            return m.StreamPolicy(**fields)

        assert _refuses_value(build), bad
    fastest = m.StreamPolicy(book_hz_desktop=1_000)
    assert fastest.interval_ms(m.StreamTopic.BOOK, m.ClientKind.DESKTOP) == 1


def check_time_inputs_refused(m: ModuleType) -> None:
    topic, kind = m.StreamTopic.BOOK, m.ClientKind.PHONE
    assert _refuses_value(lambda: m.coalesce_due(topic, kind, 1_000, 999))
    assert _refuses_value(lambda: m.heartbeat_due(1_000, 999))
    assert _refuses_value(lambda: m.client_dead(1_000, 999))
    assert _refuses_value(lambda: m.coalesce_due(topic, kind, 1_000, 1_500.0))
    assert _refuses_value(lambda: m.heartbeat_due(last_sent_ms=True, now_ms=10_000))
    assert _refuses_value(lambda: m.client_dead(-1, 10_000))
    assert _refuses_value(lambda: m.coalesce_due(topic, kind, None, -1))


CHECKS: tuple[Check, ...] = (
    check_frames_round_trip,
    check_extra_field_refused,
    check_version_refused,
    check_noncanonical_refused,
    check_oversize_decode_refused,
    check_oversize_encode_refused,
    check_unknown_topic_refused,
    check_topic_roles,
    check_hello_topics,
    check_hello_names_known_topics,
    check_rows_bounded,
    check_unknown_kind_refused,
    check_resume_never_replays,
    check_seq_order,
    check_plan_rates,
    check_custom_rates,
    check_liveness_boundaries,
    check_policy_validated,
    check_time_inputs_refused,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_stream)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: an executed copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_stream
    for check in CHECKS:
        check(copy)


# --- the faults ---------------------------------------------------------------------------------

LAX_PACK = ("        if _pack(value) != data:\n", "        if False:\n")
LAX_CANONICAL = (
    (
        "        if canonical_bytes(loads_strict(data)) != data:\n"
        '            raise WireError("noncanonical frame")\n'
    ),
    "",
)
EXTRA_IGNORED = (
    'frozen=True, strict=True, extra="forbid"',
    'frozen=True, strict=True, extra="ignore"',
)
ANY_VERSION_FIELD = (
    "class _Frame(_StreamWire):\n    v: Literal[1]\n",
    "class _Frame(_StreamWire):\n    v: int\n",
)
ANY_VERSION_VALIDATOR = (
    "        if type(value) is not int or value != STREAM_VERSION:\n",
    "        if False:\n",
)
NO_DECODE_SIZE = (
    "    if type(data) is not bytes or not 0 < len(data) <= MAX_FRAME_BYTES:\n",
    "    if type(data) is not bytes or not 0 < len(data):\n",
)
NO_PACK_SIZE = (
    "    if not 0 < len(payload) <= MAX_FRAME_BYTES:\n",
    "    if not 0 < len(payload):\n",
)
ANY_TOPIC = ("    topic: StreamTopic\n", "    topic: StreamTopic | str\n")
NO_DATA_ROLE = ("        if self.topic not in DATA_TOPICS:\n", "        if False:\n")
HELLO_ANY_TOPIC = (
    "    topics: Annotated[tuple[StreamTopic, ...]",
    "    topics: Annotated[tuple[StreamTopic | str, ...]",
)
HELLO_NO_SUBSET = (" or not set(self.topics) <= DATA_TOPICS", "")

SINGLE_FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    (
        "the heartbeat kind is missing from the union",
        check_frames_round_trip,
        (
            (
                "| DeltaFrame | HeartbeatFrame | ResyncFrame\n",
                "| DeltaFrame | ResyncFrame\n",
            ),
        ),
    ),
    ("extra fields pass", check_extra_field_refused, (EXTRA_IGNORED, LAX_PACK)),
    ("any version passes", check_version_refused, (ANY_VERSION_FIELD, ANY_VERSION_VALIDATOR)),
    ("noncanonical frames pass", check_noncanonical_refused, (LAX_CANONICAL, LAX_PACK)),
    ("oversize decodes", check_oversize_decode_refused, (NO_DECODE_SIZE, NO_PACK_SIZE)),
    ("oversize encodes", check_oversize_encode_refused, (NO_PACK_SIZE,)),
    (
        "a topic outside the closed set passes",
        check_unknown_topic_refused,
        (ANY_TOPIC, NO_DATA_ROLE),
    ),
    ("a data frame rides the control topic", check_topic_roles, (NO_DATA_ROLE,)),
    (
        "hello repeats a topic",
        check_hello_topics,
        (("len(set(self.topics)) != len(self.topics) or ", ""),),
    ),
    (
        "hello names an unknown topic",
        check_hello_names_known_topics,
        (HELLO_ANY_TOPIC, HELLO_NO_SUBSET),
    ),
    (
        "duplicate row fields pass",
        check_rows_bounded,
        (("        if len(set(names)) != len(names):\n", "        if False:\n"),),
    ),
    (
        "an unknown resync reason passes",
        check_unknown_kind_refused,
        (("    reason: ResyncReason\n", "    reason: str\n"),),
    ),
    (
        "a resume replays deltas",
        check_resume_never_replays,
        (
            (
                '    SNAPSHOT_THEN_DELTAS = "SNAPSHOT_THEN_DELTAS"\n',
                '    SNAPSHOT_THEN_DELTAS = "SNAPSHOT_THEN_DELTAS"\n    REPLAY = "REPLAY"\n',
            ),
            (
                "    return ResumePlan(StreamStart.SNAPSHOT_THEN_DELTAS, reason, current + 1)\n",
                (
                    "    start = StreamStart.REPLAY if reason is ResumeReason.RESUMED"
                    " else StreamStart.SNAPSHOT_THEN_DELTAS\n"
                    "    return ResumePlan(start, reason, current + 1)\n"
                ),
            ),
        ),
    ),
    (
        "a duplicate is accepted",
        check_seq_order,
        (("    if checked.seq == prev:\n        return SeqDecision.DUPLICATE\n", ""),),
    ),
    (
        "the book coalesces at the desktop rate on a phone",
        check_plan_rates,
        (("    book_hz_phone: int = 2\n", "    book_hz_phone: int = 5\n"),),
    ),
    (
        "rates round down",
        check_custom_rates,
        (("        return -(-1000 // hz)\n", "        return 1000 // hz\n"),),
    ),
    (
        "liveness is exclusive at its boundary",
        check_liveness_boundaries,
        (
            (
                '"last_sent_ms") >= policy.heartbeat_ms\n',
                '"last_sent_ms") > policy.heartbeat_ms\n',
            ),
        ),
    ),
    (
        "a client dead interval within the heartbeat passes",
        check_policy_validated,
        (("        if self.client_dead_ms <= self.heartbeat_ms:\n", "        if False:\n"),),
    ),
    (
        "time running backwards passes",
        check_time_inputs_refused,
        (("    if now < since:\n", "    if False:\n"),),
    ),
)

# Further single faults on controls that already have one above, each biting its own guard.
EXTRA_FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    (
        "coalescing is exclusive at its boundary",
        check_plan_rates,
        (
            (
                '    return _elapsed(last_sent_ms, now_ms, "last_sent_ms") >= interval\n',
                '    return _elapsed(last_sent_ms, now_ms, "last_sent_ms") > interval\n',
            ),
        ),
    ),
    (
        "the desktop book coalesces at 2 Hz",
        check_plan_rates,
        (("    book_hz_desktop: int = 5\n", "    book_hz_desktop: int = 2\n"),),
    ),
    (
        "the heartbeat default drifts",
        check_liveness_boundaries,
        (("    heartbeat_ms: int = 5_000\n", "    heartbeat_ms: int = 6_000\n"),),
    ),
    (
        "the client dies late",
        check_liveness_boundaries,
        (("    client_dead_ms: int = 15_000\n", "    client_dead_ms: int = 16_000\n"),),
    ),
    (
        "a gap is accepted",
        check_seq_order,
        (("    if checked.seq != prev + 1:\n        return SeqDecision.GAP\n", ""),),
    ),
    (
        "a second hello is accepted",
        check_seq_order,
        (('    if checked.kind == "hello":\n        return SeqDecision.SECOND_HELLO\n', ""),),
    ),
    (
        "an epoch mismatch reads as a resume",
        check_resume_never_replays,
        (('        elif match["epoch"] != epoch:\n', "        elif False:\n"),),
    ),
    (
        "a leading zero seq is a resume",
        check_resume_never_replays,
        (("(?P<seq>0|[1-9][0-9]{0,18})", "(?P<seq>[0-9]{1,19})"),),
    ),
    (
        "a heartbeat rides a data topic",
        check_topic_roles,
        (("        if self.topic is not StreamTopic.STREAM:\n", "        if False:\n"),),
    ),
    (
        "hello names the control topic",
        check_hello_topics,
        (HELLO_NO_SUBSET,),
    ),
    (
        "an empty delta passes",
        check_rows_bounded,
        (("Field(min_length=1, max_length=MAX_ROWS)", "Field(max_length=MAX_ROWS)"),),
    ),
)


def _fault_ids(faults: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...]) -> list[str]:
    return [name for name, _check, _changes in faults]


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _name, check, changes in SINGLE_FAULTS + EXTRA_FAULTS],
    ids=_fault_ids(SINGLE_FAULTS + EXTRA_FAULTS),
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    check(portal_stream)
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert {check for _name, check, _changes in SINGLE_FAULTS} == set(CHECKS)


@pytest.mark.parametrize(
    ("check", "first", "second"),
    [
        (check_extra_field_refused, EXTRA_IGNORED, LAX_PACK),
        (check_version_refused, ANY_VERSION_FIELD, ANY_VERSION_VALIDATOR),
        (check_noncanonical_refused, LAX_CANONICAL, LAX_PACK),
        (check_oversize_decode_refused, NO_DECODE_SIZE, NO_PACK_SIZE),
        (check_unknown_topic_refused, ANY_TOPIC, NO_DATA_ROLE),
        (check_hello_names_known_topics, HELLO_ANY_TOPIC, HELLO_NO_SUBSET),
    ],
    ids=["extra", "version", "noncanonical", "oversize", "topic", "hello-topic"],
)
def test_overlapping_guards_each_hold_alone(
    mutant: Mutant, check: Check, first: tuple[str, str], second: tuple[str, str]
) -> None:
    """Lesson 46: these refusals have two guards. Removing either one alone is still refused (so
    neither single mutant can bite); only the combined mutant above admits the fault."""
    check(mutant(first))
    check(mutant(second))
    _bites(check, mutant(first, second))
