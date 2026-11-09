"""The root.sock first-frame descriptor rule for the SI9 init verb (portable DATA controls).

A stub stands in for the admitted native connection's ancillary-aware reads; the descriptor
numbers are DATA and are never opened or closed here. The native admission, SCM_RIGHTS and
closing of actual received descriptors are covered by the Linux-only transport tests.
"""

import json

import pytest

from trader_safebox.gate.admission import AdmissionError
from trader_safebox.gate.conn import FrameError, Request, _ImportFrameReader

FDS = (101, 102, 103)


class Clock:
    def __init__(self) -> None:
        self.now = 0

    def monotonic_ns(self) -> int:
        self.now += 1
        return self.now

    def now_utc_ns(self) -> int:
        return self.now


class Stub:
    """The receive_import_piece contract: rights only ever arrive with the first byte."""

    max_frame_bytes = 65_536
    frame_deadline_ms = 1_000
    idle_close_s = 300

    def __init__(self, verb: str, descriptors: tuple[int, ...]) -> None:
        payload = {
            "format": "trader.sbox-init-request.v1",
            "intent_sha256": "b" * 64,
            "state_id": "a" * 32,
        }
        body = json.dumps(
            {"payload": payload, "v": 1, "verb": verb}, sort_keys=True, separators=(",", ":")
        ).encode("ascii")
        self.data = len(body).to_bytes(4, "big") + body
        self.descriptors = descriptors
        self.first = True

    def receive_import_piece(self, count: int, _timeout_s: float) -> tuple[bytes, tuple[int, ...]]:
        chunk, self.data = self.data[:count], self.data[count:]
        if self.first:
            self.first = False
            return chunk, self.descriptors
        return chunk, ()

    def require_verb(self, verb: str) -> None:
        if verb not in {"init", "vault.import_legacy", "restore"}:
            raise AdmissionError("verb unavailable to this kernel peer")


def read(verb: str, descriptors: tuple[int, ...], verbs: frozenset[str]) -> _ImportFrameReader:
    reader = _ImportFrameReader(Stub(verb, descriptors), Clock(), verbs)  # type: ignore[arg-type]
    request = reader.request()
    assert type(request) is Request
    assert request.verb == verb
    return reader


def test_init_with_exactly_three_descriptors_reaches_its_composed_owner() -> None:
    reader = read("init", FDS, frozenset({"init"}))
    assert reader.descriptors == FDS
    both = read("init", FDS, frozenset({"init", "vault.import_legacy"}))
    assert both.descriptors == FDS


@pytest.mark.parametrize("count", [0, 1, 2])
def test_init_without_three_descriptors_is_refused(count: int) -> None:
    with pytest.raises(FrameError, match=r"^root init needs three descriptors$"):
        read("init", FDS[:count], frozenset({"init"}))


def test_without_a_composed_init_owner_init_descriptors_stay_refused() -> None:
    # The existing import-only listener: unchanged closed refusal.
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        read("init", FDS, frozenset({"vault.import_legacy"}))
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        _ImportFrameReader(Stub("init", FDS), Clock()).request()  # type: ignore[arg-type]


def test_import_descriptors_need_the_composed_import_owner() -> None:
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        read("vault.import_legacy", FDS, frozenset({"init"}))
    assert read("vault.import_legacy", FDS, frozenset({"vault.import_legacy"})).descriptors == FDS


def test_any_other_verb_with_descriptors_is_refused() -> None:
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        read("restore", FDS, frozenset({"init", "vault.import_legacy"}))


@pytest.mark.parametrize("verbs", [frozenset({"restore"}), frozenset({"init", "vault"}), {"init"}])
def test_descriptor_verbs_are_only_the_closed_pair(verbs: object) -> None:
    with pytest.raises(FrameError, match=r"^root descriptor verbs refused$"):
        _ImportFrameReader(Stub("init", FDS), Clock(), verbs)  # type: ignore[arg-type]
