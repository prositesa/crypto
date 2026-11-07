"""TEMPORARY measurement (Claude 85437152, 2026-11-07): is H2-M09 an equivalent mutant after H2-D1?

Not for merge. Three mutants of EmergencyJournal._reload against the same H2 physical-reopen check:
only the torn_tail clause removed, only the H2-D1 unterminated-row refusal disabled, and both.
Backslashes are built with chr(92) so no shell or editor layer can rewrite the escapes.
"""

from pathlib import Path

import pytest

from tests.hardening.h2 import test_ejournal_tail
from tests.hardening.h2.mutants import install
from tests.unit.execution.test_ejournal import private_directory
from trader.execution.ejournal import EmergencyJournal

BS = chr(92)
NL = chr(10)
TORN = "if not checked.verified or checked.torn_tail:"
D1 = "if end and data[end - 1 : end] != b" + '"' + BS + "n" + '":'
FIND = "    end = data.find(b" + '"' + BS + "x00" + '")'
RAISE = '        raise SinkFailureError("JOURNAL_REPLAY_REQUIRED")'
CLAMP = "    end = len(data) if end < 0 else end"
BOTH_OLD = NL.join([TORN, RAISE, FIND, CLAMP, "    " + D1])
BOTH_NEW = NL.join(["if not checked.verified:", RAISE, FIND, CLAMP, "    if False:"])


def _bites(directory: Path, content: bytes, starts: list[int]) -> bool:
    try:
        test_ejournal_tail.check_physical_reopen_refuses(directory, content, starts)
    except AssertionError:
        return True
    return False


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (TORN, "if not checked.verified:", False),
        (D1, "if False:", False),
        (BOTH_OLD, BOTH_NEW, True),
    ],
    ids=["torn_tail_only", "h2_d1_only", "both"],
)
def test_probe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, old: str, new: str, expected: bool
) -> None:
    directory = private_directory(tmp_path)
    content, starts, _first, _second = test_ejournal_tail.written(directory)
    install(monkeypatch, EmergencyJournal, "_reload", old, new)
    assert _bites(directory, content, starts) is expected
