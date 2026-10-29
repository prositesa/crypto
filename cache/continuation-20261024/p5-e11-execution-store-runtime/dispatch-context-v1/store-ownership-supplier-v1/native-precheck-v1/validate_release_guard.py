"""Pure actual-authorize AST controls; no gate import, tests, Docker or approval."""
from pathlib import Path
from tempfile import TemporaryDirectory
import ast
import hashlib
import json
HERE = Path(__file__).resolve().parent

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path, value): path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

def main():
    source = (HERE / "run_native.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = {"sha", "require", "authorize"}
    selected = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(selected) == 3
    results = []
    with TemporaryDirectory(prefix="pure-guard-", dir=HERE) as temp:
        root = Path(temp).resolve()
        assert root.is_relative_to(HERE.resolve())
        scope = {"Path": Path, "hashlib": hashlib, "json": json, "HERE": root}
        exec(compile(ast.Module(body=selected, type_ignores=[]), "actual_authorize_AST", "exec"), scope)
        def setup():
            dump(root / "native-spec.json", {"source_head": "SYNTHETIC_ONLY"})
            controls = {"native-spec.json": sha(root / "native-spec.json")}
            dump(root / "native-control-pins.json", controls)
            ready = {"control_pins": controls, "control_pins_sha256": sha(root / "native-control-pins.json")}
            dump(root / "prepared-for-review.json", ready)
            release = {"status": "RELEASED_ONE_STOCK_OWNERSHIP_A30_B20", "source_head": "SYNTHETIC_ONLY", "prepared_sha256": sha(root / "prepared-for-review.json"), "control_pins_sha256": sha(root / "native-control-pins.json")}
            dump(root / "ROOT-native-release.json", release)
            return ready, release
        setup()
        controls, binding = scope["authorize"]()
        assert binding["release"] == sha(root / "ROOT-native-release.json")
        results.append({"case": "synthetic_exact_binding", "accepted": True})
        cases = ["control_bytes", "ready_controls", "ready_pins_sha", "release_status", "release_source", "release_ready_sha", "release_pins_sha", "missing_release"]
        for case in cases:
            ready, release = setup()
            if case == "control_bytes": dump(root / "native-spec.json", {"source_head": "CHANGED"})
            elif case == "ready_controls":
                ready["control_pins"] = {}; dump(root / "prepared-for-review.json", ready)
            elif case == "ready_pins_sha":
                ready["control_pins_sha256"] = "wrong"; dump(root / "prepared-for-review.json", ready)
            elif case == "missing_release": (root / "ROOT-native-release.json").unlink()
            else:
                key = {"release_status": "status", "release_source": "source_head", "release_ready_sha": "prepared_sha256", "release_pins_sha": "control_pins_sha256"}[case]
                release[key] = "wrong"; dump(root / "ROOT-native-release.json", release)
            try: scope["authorize"]()
            except (ValueError, FileNotFoundError) as exc:
                results.append({"case": case, "accepted": False, "exception": type(exc).__name__})
            else: raise AssertionError("bad authorization accepted: " + case)
    result = {"status": "PURE_ACTUAL_AUTHORIZE_AST_ONE_POSITIVE_EIGHT_NEGATIVES_PASS", "helper_sha256": sha(HERE / "run_native.py"), "cases": results, "synthetic_only_not_a_Root_release": True, "gate_imports": 0, "Docker_calls": 0, "native_runs": 0}
    dump(HERE / "release-guard-check.json", result)
    print(json.dumps({"status": result["status"], "report_sha256": sha(HERE / "release-guard-check.json")}))
    return 0
if __name__ == "__main__": raise SystemExit(main())
