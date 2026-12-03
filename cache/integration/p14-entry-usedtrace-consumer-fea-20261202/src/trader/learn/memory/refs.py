"""Read specific committed AUTOPSY references through the same original Core owner."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.learn.memory.native_store import original_owner_job

if TYPE_CHECKING:
    from trader.store.repos.learn_training import LearnTrainingRepository
    from trader_domain.brain_autopsy import AutopsyExampleRef, AutopsyStorePass1Ref


class OriginalAutopsyStore:
    """Read-only adapter; deadlines and cancellation share the existing Writer lifetime."""

    def __init__(self, repository: LearnTrainingRepository) -> None:
        self.repository = repository

    async def autopsy_example_ref(
        self, example_id: str, *, deadline_ns: int
    ) -> AutopsyExampleRef | None:
        return await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            lambda: self.repository.autopsy_example_ref(example_id),
            deadline_ns=deadline_ns,
        )

    async def autopsy_pass1_ref(
        self, example_id: str, pass1_record_sha256: str, *, deadline_ns: int
    ) -> AutopsyStorePass1Ref | None:
        return await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            lambda: self.repository.autopsy_pass1_ref(example_id, pass1_record_sha256),
            deadline_ns=deadline_ns,
        )
