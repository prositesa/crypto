"""INCREMENTAL-AFTER-OWN-FULL-20261122 for the native PAPER JOURNAL publication.

Measured DIAG-NEVERSENT-3a6c3c58-B (trader-test, 4 path tests): the never-sent settlement's
JOURNAL FULL committed 2.6-2.8 s into its Writer job; the post-commit sync then replayed the
whole history again (29.9-30.6 s, 9 full context replays) and the job missed its 30 s window.
Like the native work publish, the journal now extends the verified prefix only after this same
original Writer's own FULL (same Writer, the trust captured before the FULL still installed, the
pre-FULL fingerprint, data_version unchanged), so the sync verifies only the new rows. RED if the
extension disappears, loses one of those conditions, or moves after the post-commit sync.
"""

from __future__ import annotations

import ast
import inspect
import textwrap

from trader.store.repos import paper

EXTENSION = "self._trust = _Trust(weakref.ref(writer), after)"
CONDITIONS = (
    "still_trusted",
    "trusted is not None",
    "trusted.writer() is writer",
    "trusted.fingerprint == before",
    "after[1] == before[1]",
)


def _journal_publish() -> ast.FunctionDef:
    source = textwrap.dedent(inspect.getsource(paper.PaperRepository._publish_native_journal))
    outer = ast.parse(source).body[0]
    return next(
        node
        for node in ast.walk(outer)
        if isinstance(node, ast.FunctionDef) and node.name == "publish"
    )


def _guard_of_extension(publish: ast.FunctionDef) -> ast.If:
    guards = [
        node
        for node in ast.walk(publish)
        if isinstance(node, ast.If)
        and any(ast.unparse(statement) == EXTENSION for statement in node.body)
    ]
    assert len(guards) == 1
    return guards[0]


def test_the_journal_extends_its_verified_prefix_only_after_its_own_full() -> None:
    publish = _journal_publish()
    test = ast.unparse(_guard_of_extension(publish).test)
    for condition in CONDITIONS:
        assert condition in test


def test_the_extension_follows_the_full_and_precedes_the_post_commit_sync() -> None:
    publish = _journal_publish()
    text = ast.unparse(publish)
    full = text.index("with writer.transaction():")
    captured = text.index("still_trusted = self._trust is trusted")
    extension = text.index(EXTENSION)
    post_sync = text.index("self._sync(writer, self._financial_scopes)", extension)
    assert text.index("trusted = self._trust") < full < captured < extension < post_sync
    assert text.count(EXTENSION) == 1
