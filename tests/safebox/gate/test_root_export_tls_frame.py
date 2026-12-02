"""Closed framing DATA controls; no Stub grants native Root or slot authority.

Positive three-FD/UID1010 custody remains an actual native acceptance obligation.
These controls distinguish the parser's composed operation cases from generic vault.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from trader_safebox.gate.conn import FrameError, Request, _ImportFrameReader

if TYPE_CHECKING:
    from collections.abc import Mapping

FDS = (101, 102, 103)


class Clock:
    def __init__(self) -> None:
        self.now = 0

    def monotonic_ns(self) -> int:
        self.now += 1
        return self.now

    def now_utc_ns(self) -> int:
        return self.now


class FrameData:
    max_frame_bytes = 65_536
    frame_deadline_ms = 1000
    idle_close_s = 300

    def __init__(
        self, verb: str, payload: Mapping[str, object], descriptors: tuple[int, ...]
    ) -> None:
        raw = json.dumps(
            {"payload": dict(payload), "v": 1, "verb": verb}, sort_keys=True, separators=(",", ":")
        ).encode()
        self.raw = len(raw).to_bytes(4, "big") + raw
        self.descriptors = descriptors
        self.first = True

    def receive_import_piece(self, count: int, _timeout_s: float) -> tuple[bytes, tuple[int, ...]]:
        part, self.raw = self.raw[:count], self.raw[count:]
        if self.first:
            self.first = False
            return part, self.descriptors
        return part, ()

    def require_verb(self, _verb: str) -> None:
        pass  # DATA parser fixture only; actual native admission is never claimed.


def read(
    verb: str, payload: Mapping[str, object], descriptors: tuple[int, ...], *, tls: bool = True
) -> Request:
    reader = _ImportFrameReader(
        FrameData(verb, payload, descriptors),  # type: ignore[arg-type]  # Deliberate DATA mechanics only.
        Clock(),
        frozenset({"init", "vault.import_legacy", "release.export", "charter.confirm"}),
        descriptor_operations=frozenset({("vault", "tls.initialize")}) if tls else frozenset(),
    )
    return reader.request()


def test_export_exact_three_reaches_its_composed_descriptor_case() -> None:
    assert read("release.export", {}, FDS).verb == "release.export"
    assert read("charter.confirm", {}, FDS).verb == "charter.confirm"


def test_tls_exact_three_reaches_only_the_explicit_composed_vault_operation() -> None:
    answer = read("vault", {"operation": "tls.initialize"}, FDS)
    assert answer.verb == "vault"
    assert answer.payload == {"operation": "tls.initialize"}


@pytest.mark.parametrize(
    ("verb", "payload"),
    [
        ("release.export", {}),
        ("charter.confirm", {}),
        ("vault", {"operation": "tls.initialize"}),
    ],
)
@pytest.mark.parametrize("count", [0, 1, 2, 4])
def test_export_and_tls_refuse_every_non_three_descriptor_count(
    verb: str, payload: Mapping[str, object], count: int
) -> None:
    with pytest.raises(FrameError, match=r"^root (export|TLS) needs three descriptors$"):
        read(verb, payload, (*FDS, 104)[:count])


@pytest.mark.parametrize(
    "payload", [{}, {"operation": "other"}, {"operation": "tls.initialize.extra"}]
)
def test_generic_vault_cannot_receive_any_descriptors(payload: Mapping[str, object]) -> None:
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        read("vault", payload, FDS)
    assert read("vault", payload, ()).payload == payload


def test_uncomposed_tls_owner_does_not_enable_descriptor_delivery() -> None:
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        read("vault", {"operation": "tls.initialize"}, FDS, tls=False)


def test_explicit_approval_key_initialization_remains_a_plain_no_descriptor_action() -> None:
    assert read("approval.initialize", {}, ()).verb == "approval.initialize"
    with pytest.raises(FrameError, match=r"^root import control verb refused$"):
        read("approval.initialize", {}, FDS)
