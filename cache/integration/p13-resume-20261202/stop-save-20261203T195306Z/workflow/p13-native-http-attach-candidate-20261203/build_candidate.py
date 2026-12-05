"""Cache-only text/AST proposal over exact committed source; no subprocess or product import."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
AUTHOR = ROOT.parent / "p13-resume-20261202"
SOURCE = "src/trader/sys/service/execution_bootstrap.py"
TEST = "tests/unit/service/test_phase13_native_http_attach.py"
raw = (AUTHOR / SOURCE).read_bytes()
before_blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
committed_sources = {
    "d61b137609362b2c6b6883b0ec83054c6477d5ff": "author committed 68273d81dc13ba568db0d538edaf9c12d13d2fa0",
    "5203844c5e40c8b949a438f2cd66035463d3c8b5": "Claude P6 committed 8dffbff07c8ffe7836008373e4c7dcc59a01b30d",
}
assert before_blob in committed_sources, "current source is not an inspected committed constructor/close body"
before = raw.decode("utf-8")
after = before


def edit(old: str, new: str) -> None:
    global after
    assert after.count(old) == 1, old
    after = after.replace(old, new, 1)


edit(
    "    from trader.adapters.base.face_context import RegistryInput\n",
    "    from trader.adapters.base.face_context import RegistryInput\n    from trader.adapters.paper.transport_spy import (\n        NativeSpySession,\n        ObservedHttpTransport,\n        TransportSpy,\n    )\n",
)
edit(
    "        self._http: HttpTransport | None = None\n",
    "        self._http: HttpTransport | None = None\n        self._http_observation: NativeSpySession | None = None\n",
)
edit(
    "    def market_settings(self) -> MarketConfig:\n",
    '''    def native_http_observation(self) -> NativeSpySession | None:
        """Retained original metadata handle; no physical transport or readiness grant."""
        return self._http_observation

    def market_settings(self) -> MarketConfig:
''',
)
edit(
    "        self, clock: Clock, *, coinm_host: StreamHost | None = None\n",
    "        self,\n        clock: Clock,\n        *,\n        coinm_host: StreamHost | None = None,\n        transport_spy: TransportSpy | None = None,\n",
)
edit(
    "            self._http = http\n",
    "            self._http = http\n            if transport_spy is not None:\n                self._http_observation = transport_spy.observe_native(\n                    cast(\"ObservedHttpTransport\", http)\n                )\n",
)
edit(
    "                    await http.aclose()\n                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.\n                    market_failures.append(error)\n",
    "                    await http.aclose()\n                except BaseException as error:  # noqa: BLE001 -- Preserve failures and attempt independent retirement.\n                    market_failures.append(error)\n                else:\n                    observation = self._http_observation\n                    if observation is not None:\n                        try:\n                            observation.close()\n                        except BaseException as error:  # noqa: BLE001 -- Retain metadata retirement failure beside original lifetime debt.\n                            market_failures.append(error)\n",
)
test = (ROOT / "test_input.py").read_text(encoding="utf-8")
assert not (AUTHOR / TEST).exists()
sources = {SOURCE: after, TEST: test}
for name, content in sources.items():
    compile(content, name, "exec")
    target = ROOT / "afterimages" / name
    assert target.resolve().is_relative_to(ROOT)
    if target.exists():
        assert target.read_text(encoding="utf-8") == content, name
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))

old_class = next(node for node in ast.parse(before).body if isinstance(node, ast.ClassDef) and node.name == "ProductionExecutionBootstrap")
new_class = next(node for node in ast.parse(after).body if isinstance(node, ast.ClassDef) and node.name == "ProductionExecutionBootstrap")
unchanged = []
for node in old_class.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        other = next(item for item in new_class.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == node.name)
        if node.name == "__init__":
            assert ast.dump(node.args) == ast.dump(other.args)
            retained = [item for item in other.body if not (isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Attribute) and item.target.attr == "_http_observation")]
            assert [ast.dump(item) for item in node.body] == [ast.dump(item) for item in retained]
        elif node.name != "runtime":
            assert ast.dump(node) == ast.dump(other), node.name
            unchanged.append(node.name)

patches = []
records = []
for name, content in sources.items():
    original = before if name == SOURCE else ""
    current = content.encode("utf-8")
    patches.extend(difflib.unified_diff(original.splitlines(keepends=True), content.splitlines(keepends=True), fromfile="a/" + name if name == SOURCE else "/dev/null", tofile="b/" + name))
    records.append({"path": name, "before_git_blob": before_blob if name == SOURCE else None, "before_sha256": hashlib.sha256(raw).hexdigest() if name == SOURCE else None, "after_git_blob": hashlib.sha1(b"blob " + str(len(current)).encode("ascii") + b"\0" + current).hexdigest(), "after_sha256": hashlib.sha256(current).hexdigest()})
patch_raw = "".join(patches).encode("utf-8")
(ROOT / "native-http-attach.patch").write_bytes(patch_raw)
manifest = {
    "status": "PROPOSAL_UNAPPLIED",
    "owner": "/root/p13_resume_runtime",
    "original_source": committed_sources[before_blob],
    "inspected_owner_source_blob": "5203844c5e40c8b949a438f2cd66035463d3c8b5",
    "files": records,
    "patch_sha256": hashlib.sha256(patch_raw).hexdigest(),
    "compile": "PASS",
    "statics": "UNRUN",
    "runtime_tests": "UNRUN",
    "source_import_execution": False,
    "child_processes_created": False,
    "constructor_signature_unchanged": True,
    "all_original_constructor_statements_retained": True,
    "unchanged_original_methods": unchanged,
    "named_hunks": ["TYPE_CHECKING observer types only", "one additive None metadata field", "retained metadata-only getter", "optional runtime keyword with no default spy/budget", "attach after original http assignment before all parts/workers", "observation closes only after successful original HTTP close; preserve failed/unretired debt"],
    "scope": "attach/expose only; no automatic role wrapping or new deadlines; actual caller-owned TransportSpy supplies its original resource bound",
    "coverage": "No completed PAPER/SHADOW/CALIBRATION operation inferred. Unattributed background work and absent genuine consumers stay UNKNOWN.",
    "causal_controls": "Actual Settings/ExecutionStoreRuntime/SystemClock/bootstrap and original HTTP factory, cutoff before first stream worker, optional/default binding, successful physical close ordering and retained observation on close failure; controls UNRUN.",
    "application": "Named content hunks only. Preserve every current Claude P6 guard, native_source, exchange-clock binding, channel and worker retirement hunk; no whole-file adoption.",
}
(ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(ROOT), "patch_sha256": manifest["patch_sha256"], "manifest_sha256": hashlib.sha256((ROOT / "manifest.json").read_bytes()).hexdigest(), "compile": "PASS", "files": records, "unchanged_original_methods": len(unchanged), "tests": "UNRUN"}, indent=2))
