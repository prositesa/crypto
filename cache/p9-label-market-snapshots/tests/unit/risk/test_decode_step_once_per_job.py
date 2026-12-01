"""DECODE-STEP-ONCE-PER-JOB-20261121: one Writer job decodes each exact PAPER step once.

Measured DIAG-NATIVE-COMMIT-7e385ae3-B (trader-test): one native decision commit spent 12.3 s in
its Writer publish job, ~43% of the samples in decode_paper_step, which the job ran on the same
step bytes at encode, at prepare and in its publication checks. Inside one job the second
decode of the same bytes reuses the first checked step (RED if every call decodes again);
outside a job, and for different bytes, every call is the full decode; a failed decode is never
reused.
"""

from __future__ import annotations

import pytest

from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit
from trader_domain.financial_job_scope import financial_job_scope


def test_one_job_decodes_each_exact_step_once(monkeypatch: pytest.MonkeyPatch) -> None:
    decoded: list[bytes] = []

    def counted(data: bytes) -> object:
        decoded.append(data)
        if data == b"bad":
            raise InvalidCommit("native PAPER step bytes are not canonical")
        return ("step", data)

    monkeypatch.setattr(native_paper, "_decode_paper_step_full", counted)
    with financial_job_scope():
        first = native_paper.decode_paper_step(b"one")
        assert native_paper.decode_paper_step(b"one") is first
        second: object = native_paper.decode_paper_step(b"two")
        assert second == ("step", b"two")
        for _attempt in range(2):
            with pytest.raises(InvalidCommit):
                native_paper.decode_paper_step(b"bad")
    assert decoded == [b"one", b"two", b"bad", b"bad"]
    native_paper.decode_paper_step(b"one")
    native_paper.decode_paper_step(b"one")
    assert decoded[4:] == [b"one", b"one"]
