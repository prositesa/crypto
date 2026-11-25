"""VALIDATE-ONCE-AT-PUBLISH-20261122 for the native PAPER risk publication.

Measured DIAG-DCOMMIT-8cda3c8d-B (trader-test): ``publish_pending`` validated the event it was
given four times (to_bytes, from_bytes's validation and its to_bytes check, then the payload's
own to_bytes), 0.34-0.40 s for the round trip alone in a decision commit. It now validates once
(to_bytes) and reads the checked model and the payload from exactly those canonical bytes; the
durable row keeps its canonical-bytes decode when it is replayed. RED if a second validation of
the given event returns, or if the payload stops coming from the validated bytes.
"""

from __future__ import annotations

import ast
import inspect
import textwrap

from trader.store.repos import paper_risk


def _calls(name: str) -> list[str]:
    method = getattr(paper_risk.PaperRiskRepository, name)
    tree = ast.parse(textwrap.dedent(inspect.getsource(method)))
    return [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, ast.Call)]


def test_publish_pending_validates_the_given_event_once() -> None:
    calls = _calls("publish_pending")
    assert calls.count("value.to_bytes()") == 1
    assert "PaperRiskEvent.model_validate_json(raw, strict=True)" in calls
    assert "loads_strict(raw)" in calls
    assert not [call for call in calls if "from_bytes(" in call or "checked.to_bytes()" in call]


def test_the_replayed_durable_row_keeps_its_canonical_decode() -> None:
    assert "PaperRiskEvent.from_bytes(canonical_bytes(actual.payload))" in _calls("verify")
