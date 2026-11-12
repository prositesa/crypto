"""FN31 release status view, planned-activation /healthz policy and STUCK_SAFE restore action.

Pure models only: no release is activated, no snapshot restored, no clock read.
"""

import ast
import re
import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import backup_model, release_gates, release_status
from trader_domain.canonical_json import canonical_bytes
from trader_domain.release_model import (
    GATE_ORDER,
    ReleaseFacts,
    ReleaseGate,
    ReleaseProgress,
    ReleaseState,
    apply_gate,
    begin_activation,
    record_human_stop,
)
from trader_domain.release_status import (
    PAYLOAD_VERSION,
    ReleaseStatus,
    ReleaseStatusBlock,
    ReleaseStatusError,
    RestoreOffer,
    RestorePreUpdateSnapshot,
    authorize_restore,
    healthz_during_activation,
    restore_offer,
)

_B = ReleaseStatusBlock
_G = ReleaseGate
_SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "release_status.py"
_NS = 1_000_000_000
_SNAP = "snap-2026-11-12T00:00:00Z"
_NEW = "a" * 64
_PARENT = "b" * 64
_PHRASE = "RESTORE SNAPSHOT " + _SNAP
_TOP_KEYS: Final = [
    "v",
    "state",
    "current_gate",
    "gates_passed",
    "failed_gate",
    "rollback_gates_passed",
    "rollback_failed_gate",
    "rollback",
    "stuck_safe",
    "human_stop",
    "resume_path",
    "brain_release",
    "fast_path_disarmed",
]


# --- progress fixtures, built only through the release_model public API -------------------------


def _facts(**changes: object) -> ReleaseFacts:
    values: dict[str, Any] = {
        "live_authorized": False,
        "update_hold": False,
        "brain_release": False,
        "brain_disarmed": False,
        "halt_active": False,
        "human_stop_active": False,
        "order_in_flight": False,
        "positions_verified": True,
        "snapshot_complete": True,
        "disk_free_gib": 10,
        "selfcheck_passed": True,
    }
    values.update(changes)
    return ReleaseFacts(**values)


def _gate(progress: ReleaseProgress, *, passed: bool, schema: bool = True) -> ReleaseProgress:
    assert progress.next_gate is not None
    return apply_gate(
        progress,
        progress.next_gate,
        passed=passed,
        previous_schema_supported=schema,
        crashes_in_10m=0,
    )


def _passes(progress: ReleaseProgress, count: int) -> ReleaseProgress:
    for _ in range(count):
        progress = _gate(progress, passed=True)
    return progress


def _installed() -> ReleaseProgress:
    return ReleaseProgress(
        state=ReleaseState.INSTALLED,
        next_gate=None,
        lva_at_start=False,
        update_hold=False,
        brain_release=False,
        brain_disarmed=False,
    )


def _activating(**facts: object) -> ReleaseProgress:
    return begin_activation(_facts(**facts))


def _rolling_back() -> ReleaseProgress:
    """The new release failed G3; the parent passed G1 and is at G2."""
    return _passes(_gate(_passes(_activating(), 2), passed=False), 1)


def _stuck_schema() -> ReleaseProgress:
    return _gate(_passes(_activating(), 2), passed=False, schema=False)


def _stuck_parent() -> ReleaseProgress:
    return _gate(_rolling_back(), passed=False)


_PROGRESS: Final[dict[str, Callable[[], ReleaseProgress]]] = {
    "installed": _installed,
    "activating": _activating,
    "health_wait": lambda: _passes(_activating(), 2),
    "active": lambda: _passes(_activating(), 8),
    "rolling_back": _rolling_back,
    "rolled_back": lambda: _passes(_rolling_back(), 7),
    "stuck_safe_schema": _stuck_schema,
    "stuck_safe_parent": _stuck_parent,
    "brain_activating": lambda: _activating(brain_release=True, brain_disarmed=True),
    "human_stop_health_wait": lambda: record_human_stop(_passes(_activating(), 2)),
}

_ALL: Final = ["G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"]


def _golden(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {
        "v": 1,
        "state": "INSTALLED",
        "current_gate": None,
        "gates_passed": [],
        "failed_gate": None,
        "rollback_gates_passed": [],
        "rollback_failed_gate": None,
        "rollback": False,
        "stuck_safe": False,
        "human_stop": False,
        "resume_path": "WAIT",
        "brain_release": False,
        "fast_path_disarmed": False,
    }
    base.update(changes)
    return base


_GOLDENS: Final[dict[str, dict[str, object]]] = {
    "installed": _golden(),
    "activating": _golden(state="ACTIVATING", current_gate="G1"),
    "health_wait": _golden(state="HEALTH_WAIT", current_gate="G3", gates_passed=["G1", "G2"]),
    "active": _golden(state="ACTIVE", gates_passed=_ALL, resume_path="PREDICATE"),
    "rolling_back": _golden(
        state="ROLLING_BACK",
        current_gate="G2",
        gates_passed=["G1", "G2"],
        failed_gate="G3",
        rollback_gates_passed=["G1"],
        rollback=True,
    ),
    "rolled_back": _golden(
        state="ROLLED_BACK",
        gates_passed=["G1", "G2"],
        failed_gate="G3",
        rollback_gates_passed=_ALL,
        rollback=True,
        resume_path="PREDICATE",
    ),
    "stuck_safe_schema": _golden(
        state="STUCK_SAFE",
        gates_passed=["G1", "G2"],
        failed_gate="G3",
        stuck_safe=True,
        resume_path="HUMAN",
    ),
    "stuck_safe_parent": _golden(
        state="STUCK_SAFE",
        gates_passed=["G1", "G2"],
        failed_gate="G3",
        rollback_gates_passed=["G1"],
        rollback_failed_gate="G2",
        rollback=True,
        stuck_safe=True,
        resume_path="HUMAN",
    ),
    "brain_activating": _golden(
        state="ACTIVATING", current_gate="G1", brain_release=True, fast_path_disarmed=True
    ),
    "human_stop_health_wait": _golden(
        state="HEALTH_WAIT",
        current_gate="G3",
        gates_passed=["G1", "G2"],
        human_stop=True,
        resume_path="HUMAN",
    ),
}


def test_goldens_cover_every_release_state() -> None:
    states = {ReleaseState(payload["state"]) for payload in _GOLDENS.values()}  # type: ignore[arg-type]
    assert states == set(ReleaseState)
    assert set(_GOLDENS) == set(_PROGRESS)


@pytest.mark.parametrize("name", list(_GOLDENS))
def test_golden_payload(name: str) -> None:
    progress = _PROGRESS[name]()
    status = ReleaseStatus.from_progress(progress)
    payload = status.to_payload()
    assert payload == _GOLDENS[name]
    assert list(payload) == _TOP_KEYS
    assert ReleaseStatus.from_payload(payload) == status
    assert ReleaseStatus.from_bytes(status.to_bytes()) == status
    assert status.to_bytes() == canonical_bytes(_GOLDENS[name])


def test_golden_bytes_of_installed() -> None:
    assert ReleaseStatus.from_progress(_installed()).to_bytes() == (
        b'{"brain_release":false,"current_gate":null,"failed_gate":null,'
        b'"fast_path_disarmed":false,"gates_passed":[],"human_stop":false,'
        b'"resume_path":"WAIT","rollback":false,"rollback_failed_gate":null,'
        b'"rollback_gates_passed":[],"state":"INSTALLED","stuck_safe":false,"v":1}'
    )
    assert PAYLOAD_VERSION == 1


def test_brain_installed_not_yet_disarmed_is_shown_armed() -> None:
    progress = ReleaseProgress(
        state=ReleaseState.INSTALLED,
        next_gate=None,
        lva_at_start=False,
        update_hold=False,
        brain_release=True,
        brain_disarmed=False,
    )
    payload = ReleaseStatus.from_progress(progress).to_payload()
    assert payload == _golden(brain_release=True)


# --- the planned-activation /healthz policy -------------------------------------------------------


def _at_gate(gate: ReleaseGate) -> ReleaseProgress:
    progress = _passes(_activating(), GATE_ORDER.index(gate))
    assert progress.next_gate is gate
    return progress


@pytest.mark.parametrize("gate", list(GATE_ORDER))
def test_healthz_is_200_until_exactly_the_deadline(gate: ReleaseGate) -> None:
    start = 7 * _NS
    deadline = start + gate.deadline_s * _NS
    progress = _at_gate(gate)
    assert healthz_during_activation(progress, start, start, ordinary=503) == 200
    assert healthz_during_activation(progress, start, deadline - 1, ordinary=503) == 200
    assert healthz_during_activation(progress, start, deadline, ordinary=503) == 503
    assert healthz_during_activation(progress, start, deadline + 1, ordinary=503) == 503


def test_healthz_deadlines_are_the_fn31_literals() -> None:
    literal = {"G1": 30, "G2": 60, "G3": 60, "G4": 60, "G5": 120, "G6": 120, "G7": 30, "G8": 600}
    for gate in GATE_ORDER:
        progress = _at_gate(gate)
        edge = literal[gate.value] * _NS
        assert healthz_during_activation(progress, 0, edge - 1, ordinary=500) == 200
        assert healthz_during_activation(progress, 0, edge, ordinary=500) == 500


@pytest.mark.parametrize(
    "name", ["installed", "active", "rolling_back", "rolled_back", "stuck_safe_schema"]
)
def test_healthz_outside_a_planned_activation_is_the_ordinary_answer(name: str) -> None:
    progress = _PROGRESS[name]()
    assert healthz_during_activation(progress, 0, 0, ordinary=503) == 503
    assert healthz_during_activation(progress, 0, 1, ordinary=200) == 200


def test_healthz_passes_an_ordinary_200_through() -> None:
    progress = _activating()
    assert healthz_during_activation(progress, 0, 31 * _NS, ordinary=200) == 200


# --- the STUCK_SAFE restore action ---------------------------------------------------------------


def _offer(progress: ReleaseProgress | None = None) -> RestoreOffer:
    return restore_offer(
        progress if progress is not None else _stuck_schema(),
        snapshot_id=_SNAP,
        new_release_sha256=_NEW,
        parent_release_sha256=_PARENT,
    )


def _request(**changes: object) -> RestorePreUpdateSnapshot:
    values: dict[str, Any] = {
        "snapshot_id": _SNAP,
        "new_release_sha256": _NEW,
        "parent_release_sha256": _PARENT,
        "typed": _PHRASE,
    }
    values.update(changes)
    return RestorePreUpdateSnapshot(**values)


@pytest.mark.parametrize("name", ["stuck_safe_schema", "stuck_safe_parent"])
def test_restore_is_offered_and_accepted_in_stuck_safe(name: str) -> None:
    progress = _PROGRESS[name]()
    offer = _offer(progress)
    assert offer.confirmation_phrase == _PHRASE
    assert (offer.snapshot_id, offer.new_release_sha256, offer.parent_release_sha256) == (
        _SNAP,
        _NEW,
        _PARENT,
    )
    request = _request()
    assert authorize_restore(progress, offer, request) is request


@pytest.mark.parametrize("name", [n for n in _PROGRESS if not n.startswith("stuck_safe")])
def test_restore_is_never_offered_outside_stuck_safe(name: str) -> None:
    with pytest.raises(ReleaseStatusError) as caught:
        _offer(_PROGRESS[name]())
    assert caught.value.code is _B.NOT_STUCK_SAFE
    with pytest.raises(ReleaseStatusError) as caught:
        authorize_restore(_PROGRESS[name](), _offer(), _request())
    assert caught.value.code is _B.NOT_STUCK_SAFE


# --- the refusal table ----------------------------------------------------------------------------

_Case = Callable[[ModuleType], object]


def _payload(name: str = "active", **changes: object) -> dict[str, object]:
    payload = dict(_GOLDENS[name])
    payload.update(changes)
    return payload


def _read(payload: object) -> _Case:
    return lambda m: m.ReleaseStatus.from_payload(payload)


def _read_bytes(data: object) -> _Case:
    return lambda m: m.ReleaseStatus.from_bytes(data)


def _without(key: str) -> dict[str, object]:
    payload = _payload()
    del payload[key]
    return payload


def _healthz(start: object, now: object, *, ordinary: object = 503) -> _Case:
    return lambda m: m.healthz_during_activation(_activating(), start, now, ordinary=ordinary)


def _construct(**changes: object) -> _Case:
    def run(m: ModuleType) -> object:
        status = ReleaseStatus.from_progress(_activating())
        values = {key: getattr(status, key) for key in _STATUS_FIELDS}
        values.update(changes)
        return m.ReleaseStatus(**values)

    return run


_STATUS_FIELDS: Final = (
    "state",
    "current_gate",
    "gates_passed",
    "failed_gate",
    "rollback_gates_passed",
    "rollback_failed_gate",
    "rollback",
    "stuck_safe",
    "human_stop",
    "resume_path",
    "brain_release",
    "fast_path_disarmed",
)


def _offer_with(**changes: object) -> _Case:
    def run(m: ModuleType) -> object:
        values: dict[str, Any] = {
            "snapshot_id": _SNAP,
            "new_release_sha256": _NEW,
            "parent_release_sha256": _PARENT,
        }
        values.update(changes)
        return m.restore_offer(_stuck_schema(), **values)

    return run


def _authorize(progress: Callable[[], object] = _stuck_schema, **changes: object) -> _Case:
    def run(m: ModuleType) -> object:
        offer = m.restore_offer(
            _stuck_schema(),
            snapshot_id=_SNAP,
            new_release_sha256=_NEW,
            parent_release_sha256=_PARENT,
        )
        values: dict[str, Any] = {
            "snapshot_id": _SNAP,
            "new_release_sha256": _NEW,
            "parent_release_sha256": _PARENT,
            "typed": _PHRASE,
        }
        values.update(changes)
        return m.authorize_restore(progress(), offer, m.RestorePreUpdateSnapshot(**values))

    return run


def _authorize_raw(offer: object = None, request: object = None) -> _Case:
    def run(m: ModuleType) -> object:
        real_offer = m.restore_offer(
            _stuck_schema(),
            snapshot_id=_SNAP,
            new_release_sha256=_NEW,
            parent_release_sha256=_PARENT,
        )
        real_request = m.RestorePreUpdateSnapshot(
            snapshot_id=_SNAP,
            new_release_sha256=_NEW,
            parent_release_sha256=_PARENT,
            typed=_PHRASE,
        )
        return m.authorize_restore(
            _stuck_schema(),
            real_offer if offer is None else offer,
            real_request if request is None else request,
        )

    return run


_OFFER_DICT: Final = {
    "snapshot_id": _SNAP,
    "new_release_sha256": _NEW,
    "parent_release_sha256": _PARENT,
}

_REFUSALS: Final[dict[str, tuple[ReleaseStatusBlock, _Case]]] = {
    "from_progress_not_progress": (_B.NOT_A_PROGRESS, lambda m: m.ReleaseStatus.from_progress({})),
    "healthz_not_progress": (
        _B.NOT_A_PROGRESS,
        lambda m: m.healthz_during_activation(object(), 0, 0, ordinary=200),
    ),
    "offer_not_progress": (
        _B.NOT_A_PROGRESS,
        lambda m: m.restore_offer(
            "STUCK_SAFE", snapshot_id=_SNAP, new_release_sha256=_NEW, parent_release_sha256=_PARENT
        ),
    ),
    "authorize_not_progress": (_B.NOT_A_PROGRESS, _authorize(lambda: "STUCK_SAFE")),
    "bytes_not_bytes": (
        _B.NOT_JSON,
        _read_bytes(ReleaseStatus.from_progress(_activating()).to_bytes().decode("ascii")),
    ),
    "bytes_not_json": (_B.NOT_JSON, _read_bytes(b'{"v":1')),
    "bytes_float": (_B.NOT_JSON, _read_bytes(b'{"v":1.0}')),
    "bytes_noncanonical_spacing": (
        _B.NONCANONICAL,
        _read_bytes(canonical_bytes(_payload()).replace(b'"v":1', b'"v": 1')),
    ),
    "payload_not_object": (_B.NOT_AN_OBJECT, _read([])),
    "payload_missing_key": (_B.KEYS, _read(_without("rollback"))),
    "payload_unknown_key": (_B.KEYS, _read(_payload(extra=True))),
    "payload_version_text": (_B.NATIVE_TYPE, _read(_payload(v="1"))),
    "payload_version_bool": (_B.NATIVE_TYPE, _read(_payload(v=True))),
    "payload_version_2": (_B.VERSION, _read(_payload(v=2))),
    "payload_state_int": (_B.NATIVE_TYPE, _read(_payload(state=4))),
    "payload_bool_as_int": (_B.NATIVE_TYPE, _read(_payload(rollback=0))),
    "payload_gates_text": (_B.NATIVE_TYPE, _read(_payload(gates_passed="G1"))),
    "payload_state_live": (_B.ENUM_VALUE, _read(_payload(state="LIVE"))),
    "payload_gate_g0": (_B.ENUM_VALUE, _read(_payload("activating", current_gate="G0"))),
    "payload_resume_now": (_B.ENUM_VALUE, _read(_payload(resume_path="NOW"))),
    "construct_state_text": (_B.FIELD_TYPE, _construct(state="ACTIVATING")),
    "construct_gates_list": (_B.FIELD_TYPE, _construct(gates_passed=[])),
    "payload_active_missing_g8": (_B.GATES, _read(_payload(gates_passed=_ALL[:7]))),
    "payload_gate_skipped": (
        _B.GATES,
        _read(_payload("health_wait", current_gate="G4")),
    ),
    "payload_active_with_gate": (_B.GATES, _read(_payload(current_gate="G1"))),
    "payload_rollback_without_failure": (
        _B.GATES,
        _read(_payload("rolled_back", failed_gate=None)),
    ),
    "payload_rollback_flag_on_active": (_B.ROLLBACK, _read(_payload(rollback=True))),
    "payload_rollback_flag_off": (_B.ROLLBACK, _read(_payload("rolled_back", rollback=False))),
    "payload_schema_stuck_claims_rollback": (
        _B.ROLLBACK,
        _read(_payload("stuck_safe_schema", rollback=True)),
    ),
    "payload_stuck_flag_off": (
        _B.STUCK_SAFE,
        _read(_payload("stuck_safe_schema", stuck_safe=False)),
    ),
    "payload_stuck_flag_on_active": (_B.STUCK_SAFE, _read(_payload(stuck_safe=True))),
    "payload_brain_armed_after_start": (
        _B.FAST_PATH,
        _read(_payload("brain_activating", fast_path_disarmed=False)),
    ),
    "payload_disarm_without_brain": (_B.FAST_PATH, _read(_payload(fast_path_disarmed=True))),
    "payload_resume_wait_on_active": (_B.RESUME_PATH, _read(_payload(resume_path="WAIT"))),
    "payload_stuck_resumes_by_predicate": (
        _B.RESUME_PATH,
        _read(_payload("stuck_safe_schema", resume_path="PREDICATE")),
    ),
    "payload_human_stop_without_human": (
        _B.RESUME_PATH,
        _read(_payload("human_stop_health_wait", resume_path="WAIT")),
    ),
    "healthz_now_before_start": (_B.TIME, _healthz(5, 4)),
    "healthz_negative_start": (_B.TIME, _healthz(-1, 0)),
    "healthz_bool_time": (_B.TIME, _healthz(0, now=True)),
    "healthz_status_600": (_B.HTTP_STATUS, _healthz(0, 0, ordinary=600)),
    "healthz_status_99": (_B.HTTP_STATUS, _healthz(0, 0, ordinary=99)),
    "healthz_status_bool": (_B.HTTP_STATUS, _healthz(0, 0, ordinary=True)),
    "offer_on_active": (
        _B.NOT_STUCK_SAFE,
        lambda m: m.restore_offer(
            _passes(_activating(), 8),
            snapshot_id=_SNAP,
            new_release_sha256=_NEW,
            parent_release_sha256=_PARENT,
        ),
    ),
    "offer_on_rolled_back": (
        _B.NOT_STUCK_SAFE,
        lambda m: m.restore_offer(
            _passes(_rolling_back(), 7),
            snapshot_id=_SNAP,
            new_release_sha256=_NEW,
            parent_release_sha256=_PARENT,
        ),
    ),
    "authorize_on_rolling_back": (_B.NOT_STUCK_SAFE, _authorize(_rolling_back)),
    "offer_bad_snapshot_id": (_B.SNAPSHOT_ID, _offer_with(snapshot_id="../snap")),
    "offer_empty_snapshot_id": (_B.SNAPSHOT_ID, _offer_with(snapshot_id="")),
    "request_bad_snapshot_id": (_B.SNAPSHOT_ID, _authorize(snapshot_id=7)),
    "offer_upper_hash": (_B.RELEASE_HASH, _offer_with(new_release_sha256="A" * 64)),
    "offer_short_hash": (_B.RELEASE_HASH, _offer_with(parent_release_sha256="b" * 63)),
    "request_typed_not_text": (_B.FIELD_TYPE, _authorize(typed=None)),
    "authorize_offer_dict": (_B.NOT_AN_OFFER, _authorize_raw(offer=_OFFER_DICT)),
    "authorize_request_dict": (
        _B.FIELD_TYPE,
        _authorize_raw(request={**_OFFER_DICT, "typed": _PHRASE}),
    ),
    "authorize_snapshot_mismatch": (
        _B.SNAPSHOT_MISMATCH,
        _authorize(snapshot_id="snap-older", typed="RESTORE SNAPSHOT snap-older"),
    ),
    "authorize_new_release_mismatch": (
        _B.RELEASE_MISMATCH,
        _authorize(new_release_sha256="c" * 64),
    ),
    "authorize_parent_release_mismatch": (
        _B.RELEASE_MISMATCH,
        _authorize(parent_release_sha256="c" * 64),
    ),
    "authorize_wrong_phrase": (_B.CONFIRMATION, _authorize(typed="RESTORE")),
    "authorize_phrase_lower_case": (_B.CONFIRMATION, _authorize(typed=_PHRASE.lower())),
    "authorize_phrase_trailing_space": (_B.CONFIRMATION, _authorize(typed=_PHRASE + " ")),
    "authorize_empty_phrase": (_B.CONFIRMATION, _authorize(typed="")),
}


def _refused_with(case: _Case, m: ModuleType, code: ReleaseStatusBlock) -> bool:
    """Run the subject; True only when it refuses with exactly ``code``."""
    try:
        case(m)
    except m.ReleaseStatusError as refusal:
        return bool(refusal.code == code)
    except Exception:  # noqa: BLE001 - a mutant may fail in any other way; that is not the refusal.
        return False
    return False


@pytest.mark.parametrize("name", list(_REFUSALS))
def test_refusal_table(name: str) -> None:
    code, case = _REFUSALS[name]
    with pytest.raises(ReleaseStatusError) as caught:
        case(release_status)
    assert caught.value.code is code
    assert _refused_with(case, release_status, code)


def test_every_refusal_code_has_a_case() -> None:
    assert {code for code, _ in _REFUSALS.values()} == set(ReleaseStatusBlock)


def test_refusal_error_copies_no_payload_text() -> None:
    with pytest.raises(ReleaseStatusError) as caught:
        ReleaseStatus.from_payload(_payload(state="SECRET-LOOKING-TEXT"))
    assert str(caught.value) == "ENUM_VALUE"


# --- mutation rig (lesson 81): every control runs its subject and has a mutant that turns it RED --


def _module(source: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = ModuleType("release_status_mutant")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(compile(source, str(_SOURCE), "exec"), module.__dict__)  # noqa: S102 - our own source
    return module


def _replaced(old: str, new: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    source = _SOURCE.read_text(encoding="utf-8")
    assert source.count(old) == 1, old
    return _module(source.replace(old, new), monkeypatch)


_GUARD = re.compile(r"raise ReleaseStatusError\(ReleaseStatusBlock\.([A-Z_]+)\)(?: from None)?")
_GUARD_SITES = [
    (match.start(), match.end(), match.group(1))
    for match in _GUARD.finditer(_SOURCE.read_text(encoding="utf-8"))
]
_GUARD_COUNT: Final = 34


def test_guard_census() -> None:
    assert len(_GUARD_SITES) == _GUARD_COUNT
    assert {code for _, _, code in _GUARD_SITES} == {code.value for code in ReleaseStatusBlock}


@pytest.mark.parametrize("site", range(_GUARD_COUNT))
def test_one_mutant_per_guard_turns_its_refusal_red(
    site: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    start, end, code_name = _GUARD_SITES[site]
    code = ReleaseStatusBlock(code_name)
    cases = {name: case for name, (wanted, case) in _REFUSALS.items() if wanted is code}
    assert cases
    assert all(_refused_with(case, release_status, code) for case in cases.values())
    source = _SOURCE.read_text(encoding="utf-8")
    mutant = _module(source[:start] + "pass" + source[end:], monkeypatch)
    red = [name for name, case in cases.items() if not _refused_with(case, mutant, code)]
    assert red, f"guard {code_name} at offset {start} has no case that notices its removal"


def test_unmutated_source_copy_behaves_like_the_module(monkeypatch: pytest.MonkeyPatch) -> None:
    """Control of the rig itself: an unchanged copy keeps every refusal and every golden."""
    same = _module(_SOURCE.read_text(encoding="utf-8"), monkeypatch)
    assert same is not release_status
    assert all(_refused_with(case, same, code) for code, case in _REFUSALS.values())
    for name, golden in _GOLDENS.items():
        assert same.ReleaseStatus.from_progress(_PROGRESS[name]()).to_payload() == golden


def _quiet_only_until_deadline(m: ModuleType) -> bool:
    progress = _at_gate(_G.G5)
    deadline = _G.G5.deadline_s * _NS
    before = m.healthz_during_activation(progress, 0, deadline - 1, ordinary=503)
    at = m.healthz_during_activation(progress, 0, deadline, ordinary=503)
    return bool(before == 200 and at == 503)


def _restore_only_in_stuck_safe(m: ModuleType) -> bool:
    return _refused_with(
        lambda mod: mod.restore_offer(
            _passes(_activating(), 8),
            snapshot_id=_SNAP,
            new_release_sha256=_NEW,
            parent_release_sha256=_PARENT,
        ),
        m,
        _B.NOT_STUCK_SAFE,
    )


def _confirmation_checked(m: ModuleType) -> bool:
    return _refused_with(_authorize(typed="RESTORE"), m, _B.CONFIRMATION)


# The module keeps two hand copies of private contracts (lesson 10: a copy is pinned to its source
# with an equality test, and a mutant of the copy must turn the pin RED).


def _snapshot_id_is_backup_models(m: ModuleType) -> bool:
    """The snapshot id grammar is the one ``backup_model.Snapshot`` validates (``_ID``)."""
    mine, source = m._SNAPSHOT_ID, backup_model._ID
    return bool((mine.pattern, mine.flags) == (source.pattern, source.flags))


def _http_bounds_are_release_gates(m: ModuleType) -> bool:
    """The HTTP status bounds are the ones ``release_gates.G7Observation`` validates."""
    mine = (m._HTTP_STATUS_MIN, m._HTTP_STATUS_MAX)
    return bool(mine == (release_gates._HTTP_STATUS_MIN, release_gates._HTTP_STATUS_MAX))


def test_hand_copies_equal_their_sources() -> None:
    assert release_status._SNAPSHOT_ID.pattern == backup_model._ID.pattern
    assert _snapshot_id_is_backup_models(release_status)
    assert release_status._HTTP_STATUS_MIN == release_gates._HTTP_STATUS_MIN
    assert release_status._HTTP_STATUS_MAX == release_gates._HTTP_STATUS_MAX
    assert _http_bounds_are_release_gates(release_status)


_NAMED_MUTANTS: Final = {
    "healthz_200_at_the_deadline": (
        _quiet_only_until_deadline,
        "    if elapsed_ns < deadline_ns:\n",
        "    if elapsed_ns <= deadline_ns:\n",
    ),
    "healthz_200_after_the_deadline": (
        _quiet_only_until_deadline,
        "    if elapsed_ns < deadline_ns:\n",
        "    if True:\n",
    ),
    "restore_offered_outside_stuck_safe": (
        _restore_only_in_stuck_safe,
        (
            "        raise ReleaseStatusError(ReleaseStatusBlock.NOT_STUCK_SAFE)\n"
            "    return RestoreOffer(\n"
        ),
        "        pass\n    return RestoreOffer(\n",
    ),
    "confirmation_not_checked": (
        _confirmation_checked,
        "    if request.typed != offer.confirmation_phrase:\n",
        "    if False:\n",
    ),
    "snapshot_id_grammar_drifts": (
        _snapshot_id_is_backup_models,
        '_SNAPSHOT_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")\n',
        '_SNAPSHOT_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,126}")\n',
    ),
    "http_status_min_drifts": (
        _http_bounds_are_release_gates,
        "_HTTP_STATUS_MIN: Final = 100\n",
        "_HTTP_STATUS_MIN: Final = 101\n",
    ),
    "http_status_max_drifts": (
        _http_bounds_are_release_gates,
        "_HTTP_STATUS_MAX: Final = 599\n",
        "_HTTP_STATUS_MAX: Final = 598\n",
    ),
}


@pytest.mark.parametrize("name", list(_NAMED_MUTANTS))
def test_named_mutant_turns_its_control_red(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    control, old, new = _NAMED_MUTANTS[name]
    assert control(release_status)
    assert not control(_replaced(old, new, monkeypatch))


# --- purity --------------------------------------------------------------------------------------


def test_release_status_is_pure() -> None:
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported == {
        "re",
        "dataclasses",
        "enum",
        "typing",
        "trader_domain.canonical_json",
        "trader_domain.release_gates",
        "trader_domain.release_model",
    }
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & {"open", "print", "exec", "eval", "__import__"}
    assert "release_model._" not in _SOURCE.read_text(encoding="utf-8")
