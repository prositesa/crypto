"""Create a separate cache candidate using text/AST only; no child process or product import."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
AUTHOR = ROOT.parent / "p13-resume-20261202"
TARGET = ROOT.parent / "p13-transport-observer-lateattach-candidate-20261203"
PROTOCOL = "src/trader/adapters/base/transport/protocol.py"
HTTPX = "src/trader/adapters/base/transport/httpx2_transport.py"
SPY = "src/trader/adapters/paper/transport_spy.py"
TEST = "tests/contract/transport/test_attempt_observation.py"
assert ROOT == Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/integration/p13-transport-observer-proposal-20261203")
assert TARGET.parent == ROOT.parent


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def blob(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def edit(source: str, before: str, after: str) -> str:
    assert source.count(before) == 1, before
    return source.replace(before, after, 1)


old_manifest_raw = (ROOT / "manifest.json").read_bytes()
old_manifest = json.loads(old_manifest_raw)
assert old_manifest["patch_sha256"] == "25dd65db108b23ae4bf4f51877d319b056d9700ffc116cf1ab13f02df632c676"
assert sha((ROOT / "native-observer.patch").read_bytes()) == old_manifest["patch_sha256"]
before: dict[str, str] = {}
after: dict[str, str] = {}
for item in old_manifest["files"]:
    name = item["path"]
    raw = (ROOT / "afterimages" / name).read_bytes()
    assert sha(raw) == item["after_sha256"], name
    after[name] = raw.decode("utf-8")
    if item["before_git_blob"] is not None:
        original = (AUTHOR / name).read_bytes()
        assert sha(original) == item["before_sha256"], name
        assert blob(original) == item["before_git_blob"], name
        before[name] = original.decode("utf-8")
    else:
        assert not (AUTHOR / name).exists(), name

after[PROTOCOL] = edit(
    after[PROTOCOL],
    "    def _call(self, event: str, call: Callable[[], None]) -> None:\n",
    '''    def mark_incomplete_start(self) -> None:
        """Retain the missing metadata of sends already active at installation."""
        if self._error is None:
            self._error = HttpObservationError(
                "IncompleteTraceError", "ATTACHED_DURING_ACTIVE_ATTEMPT"
            )

    def _call(self, event: str, call: Callable[[], None]) -> None:
''',
)
after[HTTPX] = edit(
    after[HTTPX],
    "        observation = HttpAttemptObservation(observer)\n        self._attempt_observation = observation\n",
    "        observation = HttpAttemptObservation(observer)\n        if self._in_flight > 0:\n            observation.mark_incomplete_start()\n        self._attempt_observation = observation\n",
)
after[SPY] = edit(
    after[SPY],
    "        self._observation = transport.observe_attempts(self)\n",
    "        self._observation = transport.observe_attempts(self)\n        self._sync_error()\n",
)
test_input = (ROOT / "test_input.py").read_text(encoding="utf-8")
test_node = next(
    node
    for node in ast.parse(test_input).body
    if isinstance(node, ast.FunctionDef)
    and node.name == "test_late_native_capture_keeps_actual_local_shadow_unknown_after_existing_send_finishes"
)
assert test_node.end_lineno is not None
test_lines = test_input.splitlines(keepends=True)
test_start = min([test_node.lineno, *(item.lineno for item in test_node.decorator_list)]) - 1
after[TEST] += "\n\n" + "".join(test_lines[test_start : test_node.end_lineno])

records = []
patches: list[str] = []
for item in old_manifest["files"]:
    name = item["path"]
    content = after[name]
    compile(content, name, "exec")
    raw = content.encode("utf-8")
    path = TARGET / "afterimages" / name
    assert path.resolve().is_relative_to(TARGET)
    if path.exists():
        assert path.read_bytes() == raw, f"existing candidate differs: {name}"
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    records.append(
        {
            **item,
            "after_sha256": sha(raw),
            "after_git_blob": blob(raw),
        }
    )
    patches.extend(
        difflib.unified_diff(
            before.get(name, "").splitlines(keepends=True),
            content.splitlines(keepends=True),
            fromfile="a/" + name if name in before else "/dev/null",
            tofile="b/" + name,
        )
    )

original_httpx = next(
    node for node in ast.parse(before[HTTPX]).body
    if isinstance(node, ast.ClassDef) and node.name == "Httpx2Transport"
)
candidate_httpx = next(
    node for node in ast.parse(after[HTTPX]).body
    if isinstance(node, ast.ClassDef) and node.name == "Httpx2Transport"
)
untouched = []
for node in original_httpx.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in {"send", "send_in_session"}:
        other = next(
            item for item in candidate_httpx.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == node.name
        )
        assert ast.dump(node, include_attributes=False) == ast.dump(other, include_attributes=False), node.name
        untouched.append(node.name)

patch_raw = "".join(patches).encode("utf-8")
(TARGET / "native-observer.patch").write_bytes(patch_raw)
manifest = {
    **old_manifest,
    "status": "PROPOSAL_UNAPPLIED",
    "owner": "/root/p13_resume_runtime",
    "predecessor_manifest_sha256": sha(old_manifest_raw),
    "predecessor_patch_sha256": old_manifest["patch_sha256"],
    "patch_sha256": sha(patch_raw),
    "files": records,
    "source_review": "Late-attach P2 source repair; same integrated review pending",
    "late_attach_coverage": "Original _in_flight > 0 seeds a sticky constant diagnostic; P13 synchronizes it immediately, before the first scoped operation. Finishing the old send cannot turn this observation into complete zero-HTTP evidence.",
    "runtime_tests": "UNRUN",
    "source_import_execution": False,
    "child_processes_created": False,
    "compile": "PASS",
    "original_httpx_methods_unchanged": untouched,
    "prior_builder": {
        "session_id": 21502,
        "exit_code": 1,
        "callsite": "build_proposal.py:344, unexpected Ruff check status; fixed.stderr empty",
        "cancellation_requested": "write_stdin Ctrl-C; terminal cause not inferred from request",
    },
}
(TARGET / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(TARGET), "patch_sha256": sha(patch_raw), "manifest_sha256": sha((TARGET / "manifest.json").read_bytes()), "compile": "PASS", "files": records, "unchanged_original_httpx_methods": len(untouched), "tests": "UNRUN"}, indent=2))
