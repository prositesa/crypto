"""Pure text/type-import successor. No child process, product import or test execution."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / "p13-native-http-attach-candidate-20261203"
AUTHOR = ROOT.parent / "p13-resume-20261202"
SOURCE = "src/trader/sys/service/execution_bootstrap.py"
TEST = "tests/unit/service/test_phase13_native_http_attach.py"
manifest_raw = (PREVIOUS / "manifest.json").read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest() == "49d9832e1976374350019064b050e21636648ab72074f567998a94a8b36757ee"
previous = json.loads(manifest_raw)
before_sources = {}
after_sources = {}
for item in previous["files"]:
    raw = (PREVIOUS / "afterimages" / item["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"], item["path"]
    before_sources[item["path"]] = raw.decode("utf-8")
    after_sources[item["path"]] = raw.decode("utf-8")


def edit(path: str, old: str, new: str) -> None:
    assert after_sources[path].count(old) == 1, old
    after_sources[path] = after_sources[path].replace(old, new, 1)


observer_types = "    from trader.adapters.paper.transport_spy import (\n        NativeSpySession,\n        ObservedHttpTransport,\n        TransportSpy,\n    )\n"
edit(SOURCE, observer_types, "")
edit(SOURCE, "    from trader.adapters.binance.settings import BinanceReadSettings\n", "    from trader.adapters.binance.settings import BinanceReadSettings\n" + observer_types)
edit(
    TEST,
    "from trader.adapters.base.transport import (\n    HttpTransport,\n    Scrubber,\n    StreamSettings,\n    TransportKind,\n    TransportSettings,\n)\n",
    "from trader.adapters.base.transport import create_transport\n",
)
edit(TEST, "from trader_domain.clock import Clock, SystemClock\n", "from trader_domain.clock import SystemClock\n")
edit(
    TEST,
    "    from trader.adapters.paper.transport_spy import ObservedHttpTransport\n",
    "    from trader.adapters.base.transport import (\n        HttpTransport,\n        Scrubber,\n        StreamSettings,\n        TransportKind,\n        TransportSettings,\n    )\n    from trader.adapters.paper.transport_spy import ObservedHttpTransport\n    from trader_domain.clock import Clock\n",
)
edit(TEST, "    original_factory = bootstrap_module.create_transport\n", "    original_factory = create_transport\n")
edit(
    TEST,
    "            context = owner.runtime(clock) if spy is None else owner.runtime(clock, transport_spy=spy)\n",
    "            context = (\n                owner.runtime(clock)\n                if spy is None\n                else owner.runtime(clock, transport_spy=spy)\n            )\n",
)
edit(
    TEST,
    "                with pytest.raises(RuntimeError, match=\"declared cutoff before first stream worker\"):\n",
    "                with pytest.raises(\n                    RuntimeError, match=\"declared cutoff before first stream worker\"\n                ):\n",
)

old_class = next(node for node in ast.parse(before_sources[SOURCE]).body if isinstance(node, ast.ClassDef) and node.name == "ProductionExecutionBootstrap")
new_class = next(node for node in ast.parse(after_sources[SOURCE]).body if isinstance(node, ast.ClassDef) and node.name == "ProductionExecutionBootstrap")
assert ast.dump(old_class) == ast.dump(new_class), "source class or a method body changed"
records = []
patches = []
for item in previous["files"]:
    name = item["path"]
    content = after_sources[name]
    compile(content, name, "exec")
    raw = content.encode("utf-8")
    target = ROOT / "afterimages" / name
    if target.exists():
        assert target.read_bytes() == raw, name
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    if item["before_git_blob"] is None:
        assert not (AUTHOR / name).exists()
        original = ""
    else:
        original_raw = (AUTHOR / name).read_bytes()
        assert hashlib.sha256(original_raw).hexdigest() == item["before_sha256"], name
        original = original_raw.decode("utf-8")
    records.append({**item, "after_sha256": hashlib.sha256(raw).hexdigest(), "after_git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()})
    patches.extend(difflib.unified_diff(original.splitlines(keepends=True), content.splitlines(keepends=True), fromfile="a/" + name if item["before_git_blob"] else "/dev/null", tofile="b/" + name))
patch_raw = "".join(patches).encode("utf-8")
(ROOT / "native-http-attach.patch").write_bytes(patch_raw)
manifest = {**previous, "predecessor_patch_sha256": previous["patch_sha256"], "predecessor_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(), "patch_sha256": hashlib.sha256(patch_raw).hexdigest(), "files": records, "source_class_ast_identical_to_reviewed_candidate": True, "repairs": ["test delegates through original public transport.create_transport export; still monkeypatches the actual bootstrap consumer name", "TYPE_CHECKING import order and test type-only imports", "two test formatting changes"], "compile": "PASS", "statics": "UNRUN", "runtime_tests": "UNRUN"}
(ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(ROOT), "patch_sha256": manifest["patch_sha256"], "manifest_sha256": hashlib.sha256((ROOT / "manifest.json").read_bytes()).hexdigest(), "compile": "PASS", "source_class_ast_identical": True, "files": records, "tests": "UNRUN"}, indent=2))
