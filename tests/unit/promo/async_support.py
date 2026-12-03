"""Plain bounded driver for P16's original coroutine cases.

Pytest entries stay synchronous under the existing project configuration. This
helper installs no plugin or marker and supplies no product permission or facts.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Awaitable


def run_case(operation: Awaitable[None]) -> None:
    """Run the unchanged case under the existing functional test wait."""

    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await operation

    asyncio.run(bounded())
