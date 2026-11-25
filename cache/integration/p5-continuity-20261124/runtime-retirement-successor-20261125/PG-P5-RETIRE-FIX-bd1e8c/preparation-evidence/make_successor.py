"""CACHE-only physical-join fix plus precise pytest9 ExceptionGroup match repair."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Retirement successor cwd differs")
HEAD = "328696256266a61843d373894e96d5005561dfd3"
RUNTIME = "src/trader/sys/service/paper_runtime.py"
FIXTURE = "tests/unit/service/test_native_paper_initial_state.py"
original_runtime = subprocess.check_output(["git", "show", HEAD + ":" + RUNTIME], cwd=ROOT)
original_fixture = subprocess.check_output(["git", "show", HEAD + ":" + FIXTURE], cwd=ROOT)
runtime = (ROOT / ".cache/runtime-retirement-test-20261125/proposal/paper_runtime.py").read_bytes()
if hashlib.sha256(runtime).hexdigest() != "2d2c37d41ace3da860ac3caf9cd3f4373e7e3684d9e24349cec5ba92110f6227":
    raise RuntimeError("Exact previously reviewed product69e candidate changed")
old = '''                                    error = case.close_error
                                    with pytest.raises(
                                        type(error), match="^" + re.escape(str(error)) + "$"
'''
new = '''                                    error = case.close_error
                                    message = (
                                        error.message
                                        if isinstance(error, BaseExceptionGroup)
                                        else str(error)
                                    )
                                    with pytest.raises(
                                        type(error), match="^" + re.escape(message) + "$"
'''
text = original_fixture.decode()
if text.count(old) != 1:
    raise RuntimeError("Expected single existing cleanup match boundary")
fixture = text.replace(old, new, 1).encode()
ast.parse(runtime)
ast.parse(fixture)
(HERE / "base_paper_runtime.py").write_bytes(original_runtime)
(HERE / "paper_runtime.py").write_bytes(runtime)
(HERE / "base_test_native_paper_initial_state.py").write_bytes(original_fixture)
(HERE / "test_native_paper_initial_state.py").write_bytes(fixture)
patch = ""
for path, before, after in ((RUNTIME, original_runtime, runtime), (FIXTURE, original_fixture, fixture)):
    patch += "".join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
(HERE / "successor.patch").write_text(patch, encoding="utf-8", newline="\n")
wheel = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/wheels/pytest-9.1.1-py3-none-any.whl")
with zipfile.ZipFile(wheel) as source:
    raises = source.read("_pytest/raises.py").decode()
    offset = raises.index("    def _check_match(")
    excerpt = raises[offset:offset + 3100]
    if "include_subexception_msg=False" not in excerpt:
        raise RuntimeError("Actual pinned pytest matcher contract differs")
    (HERE / "pytest9-check-match.txt").write_text(excerpt, encoding="utf-8")
    code = source.read("_pytest/_code/code.py").decode()
    offset = code.index("def stringify_exception(")
    (HERE / "pytest9-stringify-exception.txt").write_text(code[offset:offset + 2100], encoding="utf-8")
proof = {
    "status": "CACHE_ONLY_NO_EXPANDED_SOURCE_ACK_NO_RUNTIME",
    "base": HEAD,
    "runtime_candidate_sha256": hashlib.sha256(runtime).hexdigest(),
    "fixture_candidate_sha256": hashlib.sha256(fixture).hexdigest(),
    "two_file_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
    "old_actual": {"head": HEAD, "result": "RED1_44.27s", "archive": "b713b173f02ee20dc39afff7a375edf69a71ccbbd36c2d55f56c604f99af586d", "cycle_scalar": {"original_writer_error_stored": True, "writer_calls": 1, "publisher_reaped": True, "full_close_entered": True, "error_reached_child": False, "pending": 1, "retirement_done": False, "fully_retired": False}},
    "fixture_semantics": "Only expected match string chooses BaseExceptionGroup.message; ordinary str(error), pytest.raises(type(error)), caught.value is error and all real teardown remain",
    "runtime_semantics": "Exact Runtime69e: terminal original error waits sole RetainedJob.reap physical owner, then propagates; original outer full retirement joins child/loan/Source and retains error/debt",
    "regression_unchanged_sha256": "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9",
    "other_product_store_tests": "UNCHANGED",
}
(HERE / "successor-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
