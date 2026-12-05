"""Pure Path/AST static repairs over the frozen parent candidate; no product imports."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / "p13-native-parent-operation-candidate-20261203"
SPY = "src/trader/adapters/paper/transport_spy.py"
BOOTSTRAP = "src/trader/sys/service/execution_bootstrap.py"
POSITIVE = "tests/unit/service/test_phase13_native_parent_full_path.py"
LIFETIMES = "tests/unit/service/test_phase13_native_parent_lifetimes.py"
previous_raw = (PREVIOUS / "manifest.json").read_bytes()
assert hashlib.sha256(previous_raw).hexdigest() == "be92b2595e64aed708aa007b566bd563a0bac951d1bbfd5419095c8de9bb1336"
previous = json.loads(previous_raw)
before = {}
after = {}
for item in previous["files"]:
    raw = (PREVIOUS / "afterimages" / item["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"], item["path"]
    before[item["path"]] = raw.decode("utf-8")
    after[item["path"]] = raw.decode("utf-8")


def edit(name: str, old: str, new: str) -> None:
    assert after[name].count(old) == 1, old
    after[name] = after[name].replace(old, new, 1)


edit(SPY, "        self, session: NativeSpySession, scope: _NativeScope, completed: bool\n", "        self, session: NativeSpySession, scope: _NativeScope, *, completed: bool\n")
edit(SPY, "        self, scope: _NativeScope, completed: bool\n", "        self, scope: _NativeScope, *, completed: bool\n")
edit(SPY, "self._finish_lifetime(scope, completed)\n", "self._finish_lifetime(scope, completed=completed)\n")
edit(SPY, "self._finish_component(session, scope, completed)\n", "self._finish_component(session, scope, completed=completed)\n")
edit(LIFETIMES, "from trader_domain.clock import NS_PER_MS\n", "from trader_domain.clock import NS_PER_MS, SystemClock\n")
edit(LIFETIMES, "    deadline: int\n", "    deadline: int\n    clock: SystemClock\n")
edit(
    LIFETIMES,
    "    with loopback_rig() as rig, peer.LoopbackStreams() as streams:\n        peer.serve_rest(rig)\n",
    "    with loopback_rig() as rig, peer.LoopbackStreams() as streams:\n        clock = rig.clock\n        assert isinstance(clock, SystemClock)\n        peer.serve_rest(rig)\n",
)
edit(LIFETIMES, "input_cases._offloop_actual_core(tmp_path, rig.clock)", "input_cases._offloop_actual_core(tmp_path, clock)")
edit(LIFETIMES, "            deadline = rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS\n", "            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS\n")
edit(LIFETIMES, "                yield _PublicCase((rig, streams, settings, store), spy, patch, deadline)\n", "                yield _PublicCase((rig, streams, settings, store), spy, patch, deadline, clock)\n")
assert after[LIFETIMES].count("clock=rig.clock,") == 6
after[LIFETIMES] = after[LIFETIMES].replace("clock=rig.clock,", "clock=case.clock,")
edit(
    LIFETIMES,
    "                assert operation.result is public_slot[0]\n                assert not captures[0].resource_retired\n",
    "                assert operation.result is public_slot[0]\n                before_retirement = captures[0].resource_retired\n                assert not before_retirement\n",
)
edit(
    LIFETIMES,
    "                    await context.__aexit__(None, None, None)\n            assert captures[0].resource_retired\n",
    "                    await context.__aexit__(None, None, None)\n            after_retirement = captures[0].resource_retired\n            assert after_retirement\n",
)
edit(
    LIFETIMES,
    "                    except BaseException as error:\n                        failures.append(error)\n",
    "                    except BaseException as error:  # noqa: BLE001 -- Retire every original owned resource and preserve cancellation/close failures.\n                        failures.append(error)\n",
)
after[POSITIVE] = (ROOT / "control-inputs" / "positive_native.py").read_text(encoding="utf-8")

old_class = next(node for node in ast.parse(before[SPY]).body if isinstance(node, ast.ClassDef) and node.name == "NativeSpyOperation")
new_class = next(node for node in ast.parse(after[SPY]).body if isinstance(node, ast.ClassDef) and node.name == "NativeSpyOperation")
for name in ("_finish_component", "_finish_lifetime"):
    old_method = next(node for node in old_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
    new_method = next(node for node in new_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert [ast.dump(node) for node in old_method.body] == [ast.dump(node) for node in new_method.body], name
assert after[BOOTSTRAP] == before[BOOTSTRAP]
baseline_paths = {
    SPY: ROOT.parent / "p13-transport-observer-lateattach-v2-20261203" / "afterimages" / SPY,
    BOOTSTRAP: ROOT.parent / "p13-native-http-attach-v2-20261203" / "afterimages" / BOOTSTRAP,
}
records = []
patches = []
source_patches = []
for item in previous["files"]:
    name = item["path"]
    content = after[name]
    compile(content, name, "exec")
    raw = content.encode("utf-8")
    target = ROOT / "afterimages" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == raw, name
    else:
        target.write_bytes(raw)
    if item["before_git_blob"] is None:
        original = ""
    else:
        original_raw = baseline_paths[name].read_bytes()
        assert hashlib.sha256(original_raw).hexdigest() == item["before_sha256"], name
        original = original_raw.decode("utf-8")
    records.append({**item, "after_git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest(), "after_sha256": hashlib.sha256(raw).hexdigest()})
    delta = list(difflib.unified_diff(original.splitlines(keepends=True), content.splitlines(keepends=True), fromfile="a/" + name if item["before_git_blob"] else "/dev/null", tofile="b/" + name))
    patches.extend(delta)
    if name in (SPY, BOOTSTRAP):
        source_patches.extend(delta)
patch_raw = "".join(patches).encode("utf-8")
(ROOT / "native-parent-with-controls.patch").write_bytes(patch_raw)
source_patch_raw = "".join(source_patches).encode("utf-8")
(ROOT / "native-parent-operation.patch").write_bytes(source_patch_raw)
source_manifest = {"status": "PROPOSAL_UNAPPLIED", "base": previous["base"], "files": [item for item in records if item["path"] in (SPY, BOOTSTRAP)], "patch_sha256": hashlib.sha256(source_patch_raw).hexdigest(), "compile": "PASS2", "runtime_tests": "UNRUN", "source_finish_bodies_ast_unchanged": True, "bootstrap_byte_unchanged_from_predecessor": True}
source_manifest_raw = (json.dumps(source_manifest, indent=2) + "\n").encode("utf-8")
(ROOT / "source-manifest.json").write_bytes(source_manifest_raw)
(ROOT / "source-static-error.json").write_bytes((PREVIOUS / "source-static-error.json").read_bytes())
manifest = {**previous, "predecessor_patch_sha256": previous["patch_sha256"], "predecessor_manifest_sha256": hashlib.sha256(previous_raw).hexdigest(), "files": records, "patch_sha256": hashlib.sha256(patch_raw).hexdigest(), "source_patch_sha256": source_manifest["patch_sha256"], "source_manifest_sha256": hashlib.sha256(source_manifest_raw).hexdigest(), "compile": "PASS4", "statics": "UNRUN", "runtime_tests": "UNRUN", "repairs": ["Private completed flags keyword-only; call values unchanged", "Original rig-created SystemClock narrowed exactly like original positive case and passed as the same object; no clock constructor, cast or fixture change", "Full-path fixture/class refactor retains original actions/assertions/cleanup/H", "Unretired witness uses distinct pre/post actual retirement snapshots around original context close; no assertion or cleanup removed", "Owned close/cancellation collection retains its original rationale and complete cleanup"], "source_finish_bodies_ast_unchanged": True, "bootstrap_byte_unchanged_from_predecessor": True, "author_read_or_written_by_builder": False}
(ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(ROOT), "patch_sha256": manifest["patch_sha256"], "manifest_sha256": hashlib.sha256((ROOT / "manifest.json").read_bytes()).hexdigest(), "compile": "PASS4", "files": records, "tests": "UNRUN"}, indent=2))
