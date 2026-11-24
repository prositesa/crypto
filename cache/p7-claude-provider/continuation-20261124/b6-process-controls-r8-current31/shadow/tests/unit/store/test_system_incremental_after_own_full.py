"""INCREMENTAL-AFTER-OWN-FULL-20261122 for the native PAPER SYSTEM publication.

Measured DIAG-SYSPUB-cf49d1d2-B (x86, 3 setting tests): the SYSTEM Writer job spent 11-15 ms
in its pre-sync, 39-51 ms on machine/source, 58-70 ms preparing and 220-649 ms in its FULL,
then 5283-6002 ms in the post-commit sync and source capture, because it dropped the trust
before that sync and so replayed the whole history; the job overran its ~5.9 s budget
(TimeoutError in retained_job.collect, then PAPER_RUNTIME_LIFETIME_CHANGED). Like the JOURNAL
and native work publishes, the SYSTEM publish now extends the verified prefix only after this
same original Writer's own FULL (same Writer, the trust captured after the pre-sync still
installed, the pre-FULL fingerprint, data_version unchanged), so the sync verifies only the new
rows. RED if the extension disappears, loses one of those conditions, or moves after the sync.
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


def _system_publish() -> ast.FunctionDef:
    source = textwrap.dedent(inspect.getsource(paper.PaperRepository._publish_native_system))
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


def test_the_system_publish_extends_its_verified_prefix_only_after_its_own_full() -> None:
    test = ast.unparse(_guard_of_extension(_system_publish()).test)
    for condition in CONDITIONS:
        assert condition in test


def test_the_extension_follows_the_full_and_precedes_the_post_commit_sync() -> None:
    text = ast.unparse(_system_publish())
    captured = text.index("trusted = self._trust")
    full = text.index("with writer.transaction():")
    still = text.index("still_trusted = self._trust is trusted")
    extension = text.index(EXTENSION)
    post_sync = text.index("self._sync(writer, self._financial_scopes)", extension)
    assert captured < full < still < extension < post_sync
    assert text.count(EXTENSION) == 1
