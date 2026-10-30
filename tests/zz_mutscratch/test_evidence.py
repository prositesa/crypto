"""Scratch evidence for the review of claude/p5-paper-delta. Never committed."""

import asyncio
from pathlib import Path

import pytest

import trader.store.repos.paper as paper_repo
from tests.unit.paper import rig
from tests.unit.paper.test_delta_storage import _filled, _history, _market, _rows
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_delta


def test_a_wrong_own_delta_is_accepted_live_and_refused_only_at_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A writer-side delta defect: the live repository keeps reading and committing on top of
    a row that no reader can re-derive; only the next restart refuses the whole journal."""
    original = paper_delta.diff

    def lossy(old: object, new: object) -> list[object]:
        change = original(old, new)  # type: ignore[arg-type]
        return change[:-1] if len(change) > 1 else change

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            await _history(r, 8)
            monkeypatch.setattr(paper_repo.paper_delta, "diff", lossy)
            bad = await _market(r)
            monkeypatch.setattr(paper_repo.paper_delta, "diff", original)
            assert _rows(r)[-1].get("delta") is not None
            assert r.repo.latest(scope) == bad
            for _ in range(3):
                await _market(r)
            latest = r.repo.latest(scope)
            assert latest is not None
            assert latest.revision == bad.revision + 3
            try:
                outcome = repr(r.repo.batches(scope, after=bad.sequence - 1, limit=1)[0] == bad)
            except AuditIntegrityError as error:
                outcome = f"raised {error}"
            print(f"EVIDENCE|historical batches over the bad row: {outcome}", flush=True)
            with pytest.raises(AuditIntegrityError, match="PAPER_TRANSITION_DIGEST_CHANGED"):
                r.restart()

    asyncio.run(scenario())
