"""The SafeBox's published guard snapshot, without renewing its freshness."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_safebox.gate.admission import AcceptedConnection
    from trader_safebox.guard.shell import GuardShell


class GuardFactsGet:
    """Return the original publication or refuse when none is available."""

    def __init__(self, shell: GuardShell) -> None:
        self._shell = shell

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        del lease
        if payload:
            return None
        with self._shell.locked():
            published = self._shell.state.published
        if published is None:
            return None
        return {"facts": json.loads(published.raw), "sha256": published.sha256}
