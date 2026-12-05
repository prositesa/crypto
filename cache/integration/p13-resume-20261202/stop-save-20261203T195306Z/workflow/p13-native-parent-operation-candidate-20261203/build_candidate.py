"""Cache afterimages only; no subprocess, product import or runtime execution."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
AUTHOR = ROOT.parent / "p13-resume-20261202"
SPY = "src/trader/adapters/paper/transport_spy.py"
BOOTSTRAP = "src/trader/sys/service/execution_bootstrap.py"
expected = {
    SPY: "d1c083086a465a6db9e0cd6cf2306644184bb292",
    BOOTSTRAP: "b7c06d03b8c5623cff2fbdd32bdcfafabf878c14",
}
before = {}
for name, git_blob in expected.items():
    raw = (AUTHOR / name).read_bytes()
    assert hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == git_blob, name
    before[name] = raw.decode("utf-8")
after = dict(before)


def edit(name: str, old: str, new: str) -> None:
    assert after[name].count(old) == 1, old
    after[name] = after[name].replace(old, new, 1)


edit(SPY, '        "_max_requests",\n', '        "_max_requests",\n        "_native_scope",\n')
edit(SPY, "        self._max_requests = max_requests\n", "        self._max_requests = max_requests\n        self._native_scope: ContextVar[_NativeScope | None] = ContextVar(\n            \"native_http_observation\", default=None\n        )\n")
edit(
    SPY,
    '    def observe_native(self, transport: "ObservedHttpTransport") -> "NativeSpySession":\n',
    '''    def native_operation[T](
        self,
        origin: RequestOrigin,
        *,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[int], Awaitable[T]],
    ) -> "NativeSpyOperation[T]":
        """Begin before the original factory and retain its whole owned runtime lifetime."""
        return NativeSpyOperation(None, origin, clock, deadline_ns, operation, spy=self)

    def _lose_native(self, scope: "_NativeScope | None", event: str) -> HttpObservationError:
        self._complete = False
        origins = tuple(RequestOrigin) if scope is None else (scope.origin,)
        self._lost_origins.update(origins)
        return HttpObservationError("IncompleteTraceError", event)

    def observe_native(self, transport: "ObservedHttpTransport") -> "NativeSpySession":
''',
)
head, separator, _old_tail = after[SPY].partition("class NativeSpySession:\n")
assert separator
after[SPY] = head + (ROOT / "native_tail.py").read_text(encoding="utf-8")
edit(BOOTSTRAP, "                            observation.close()\n", "                            observation.retire_resource()\n")

records, patches = [], []
for name, content in after.items():
    compile(content, name, "exec")
    raw = content.encode("utf-8")
    target = ROOT / "afterimages" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == raw, name
    else:
        target.write_bytes(raw)
    old_raw = before[name].encode("utf-8")
    records.append({"path": name, "before_git_blob": expected[name], "before_sha256": hashlib.sha256(old_raw).hexdigest(), "after_git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest(), "after_sha256": hashlib.sha256(raw).hexdigest()})
    patches.extend(difflib.unified_diff(before[name].splitlines(keepends=True), content.splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name))

old_tree = ast.parse(before[SPY])
new_tree = ast.parse(after[SPY])
legacy = []
for name in ("SpyOperation", "SpyTransport", "ObservedHttpTransport"):
    old = next(node for node in old_tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    new = next(node for node in new_tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    assert ast.dump(old) == ast.dump(new), name
    legacy.append(name)
patch_raw = "".join(patches).encode("utf-8")
(ROOT / "native-parent-operation.patch").write_bytes(patch_raw)
manifest = {"status": "PROPOSAL_UNAPPLIED", "owner": "/root/p13_resume_runtime", "base": "16b4dd70c32e3c838b33ce68160d75a7a95639c0", "files": records, "patch_sha256": hashlib.sha256(patch_raw).hexdigest(), "compile": "PASS", "statics": "UNRUN", "runtime_tests": "UNRUN", "source_import_execution": False, "child_processes_created": False, "legacy_class_ast_unchanged": legacy, "scope": "SAME NativeSpyOperation; shared task context; active binding ancestry only; actual original Bootstrap HTTP-close producer retires metadata; no Httpx/protocol/source-authority/clock/math changes", "active_reference_cleanup": "NativeSpyOperation settlement removes scope from each binding, clears its binding list and drops its parent reference. Recorder retains no resource history, callbacks, operation results or raw exceptions.", "controls": "Source first; test controls being assembled separately; all UNRUN"}
(ROOT / "source-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(ROOT), "patch_sha256": manifest["patch_sha256"], "manifest_sha256": hashlib.sha256((ROOT / "source-manifest.json").read_bytes()).hexdigest(), "compile": "PASS", "files": records, "tests": "UNRUN"}, indent=2))
