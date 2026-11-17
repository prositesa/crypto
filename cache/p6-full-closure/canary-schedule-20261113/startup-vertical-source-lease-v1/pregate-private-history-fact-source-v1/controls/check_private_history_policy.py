"""Inert policy/source controls only: no project PG, test imports or real Git."""
import ast
import contextlib
import hashlib
import io
import json
from pathlib import Path
import stat
import subprocess
import sys

E = Path(__file__).parent.parent
SOURCE = E / "src/pregate.py"
PROVIDER = E / "src/historical_blob_fact.py"
ns = {"__name__": "inert_private_tool_controls", "__file__": str(SOURCE)}
exec(compile(SOURCE.read_bytes(), str(SOURCE), "exec"), ns)
provider_path, provider_raw, fact = ns["load_history_provider"]()
assert fact["fact"](fact["OID"]) == (fact["RAW_SHA256"], 475)
rows = [{"control": "real_fixed_provider_chain", "pass": True}]


def rejects(label, function):
    try:
        function()
    except (RuntimeError, FileNotFoundError, ValueError, KeyError):
        rows.append({"control": label, "pass": True})
        return
    raise AssertionError("control did not bite: " + label)


rejects("unknown_fact", lambda: fact["fact"]("a" * 40))

# Read the same fixed public metadata snapshots. A fake Path overlays one inert
# byte fault for the provider code without modifying the actual fixed files.
data = {name: (E / "data" / name).read_bytes() for name in fact["PINS"]}
for altered in data:
    class MemoryPath:
        def __init__(self, value=""):
            self.value = str(value)
        @property
        def parent(self):
            return self
        def __truediv__(self, name):
            return MemoryPath(name)
        def is_symlink(self):
            return False
        def is_dir(self):
            return True
        def lstat(self):
            class Regular:
                st_mode = stat.S_IFREG | 0o600
            return Regular()
        def read_bytes(self):
            raw = data[self.value]
            return raw + b"!" if self.value == altered else raw
    original_path = fact["Path"]
    fact["Path"] = MemoryPath
    try:
        rejects("tampered_" + altered, fact["validate"])
    finally:
        fact["Path"] = original_path

class MissingPath(MemoryPath):
    def __truediv__(self, name):
        return MissingPath(name)
    def read_bytes(self):
        raise FileNotFoundError("inert missing metadata")
fact["Path"] = MissingPath
try:
    rejects("missing_fixed_metadata", fact["validate"])
finally:
    fact["Path"] = original_path

original_source_path = ns["Path"]
class ProviderTamperPath:
    def __init__(self, value):
        self.path = original_source_path(value)
    def with_name(self, value):
        self.path = self.path.with_name(value)
        return self
    def read_bytes(self):
        return self.path.read_bytes() + b"# wrong provider\n"
ns["Path"] = ProviderTamperPath
try:
    rejects("provider_code_tamper", ns["load_history_provider"])
finally:
    ns["Path"] = original_source_path


HEAD, BASE, DEFAULT = "1" * 40, "2" * 40, "3" * 40
PAYLOAD = "public/data.toml"
TEST = "tests/test_pin.py"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
oid = lambda raw: hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
ORIGINAL_RUN = subprocess.run


def run_case(label, stale, protected_current=False, protected_index=False, drift=False):
    current_payload = b"current public content\n"
    expected = fact["RAW_SHA256"] if stale else sha(current_payload)
    test = ('PINS = {"public/data.toml": "' + expected + '"}\n').encode()
    old_test = ('PINS = {"public/data.toml": "' + fact["RAW_SHA256"] + '"}\n').encode()
    bodies = {oid(current_payload): current_payload, oid(test): test, oid(old_test): old_test}
    current = {PAYLOAD: oid(current_payload), TEST: oid(test)}
    if protected_current:
        current["public/alias.toml"] = fact["OID"]
    baseline = {PAYLOAD: fact["OID"], TEST: oid(old_test)}
    calls = []
    drift_now = False
    def tree(rows):
        return b"".join(("100644 blob " + value + "\t" + name).encode() + b"\0" for name, value in rows.items())
    def index():
        values = dict(current)
        if protected_index:
            values["other/alias"] = fact["OID"]
        return b"".join(("100644 " + value + " 0\t" + name).encode() + b"\0" for name, value in values.items())
    def fake_git(wt, *args, binary=False):
        calls.append(list(args))
        if args[:2] == ("cat-file", "blob"):
            if args[2] == fact["OID"]:
                raise AssertionError("PROTECTED_BLOB_READER_CALLED")
            value = bodies[args[2]]
        elif args == ("rev-parse", "HEAD"):
            value = (("4" * 40) if drift_now else HEAD) + "\n"
        elif args == ("rev-parse", "origin/main"):
            value = DEFAULT + "\n"
        elif args == ("merge-base", DEFAULT, HEAD):
            value = BASE + "\n"
        elif args == ("ls-tree", "-r", "-z", HEAD):
            value = tree(current)
        elif args == ("ls-tree", "-r", "-z", BASE):
            value = tree(baseline)
        elif args == ("ls-files", "--stage", "-z"):
            value = index()
        elif args == ("status", "--porcelain"):
            value = ""
        elif args == ("diff", "--no-renames", "--name-only", "--diff-filter=AMR", BASE, HEAD):
            value = PAYLOAD + "\n" + TEST + "\n"
        elif args == ("log", "--no-renames", "--raw", "--no-abbrev", "--format=", BASE + ".." + HEAD):
            value = ":100644 100644 " + fact["OID"] + " " + current[PAYLOAD] + " M\t" + PAYLOAD + "\n"
        elif args == ("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", BASE, HEAD, "--", TEST):
            value = "@@ -1 +1 @@\n"
        else:
            raise AssertionError(("unexpected inert Git API", args))
        if binary:
            return value.encode() if isinstance(value, str) else value
        return value.decode() if isinstance(value, bytes) else value
    def fake_run(argv, **kwargs):
        if argv[:5] == ["git", "-C", "INERT", "cat-file", "--batch"]:
            ids = kwargs["input"].decode().splitlines()
            assert fact["OID"] not in ids
            raw = b"".join((x + " blob " + str(len(bodies[x])) + "\n").encode() + bodies[x] + b"\n" for x in ids)
            return subprocess.CompletedProcess(argv, 0, raw, b"")
        assert str(argv[0]).endswith(("ruff.exe", "python.exe"))
        return subprocess.CompletedProcess(argv, 0, "", "")
    ns["_raw_git"] = fake_git
    policy = ns["_PublicSourcePolicy"]("INERT", fact)
    # The full default classifier below uses source-only text. File-system checks
    # are independently tested by current/index fences; no fake static result is
    # counted as actual Ruff/Mypy acceptance.
    policy.current_bytes = policy._fence
    ns["_ACTIVE_SOURCE"] = policy
    assert policy.digest(BASE, PAYLOAD) == fact["RAW_SHA256"]
    rejects(label + "_body_old_oid", lambda: policy.body(BASE, PAYLOAD))
    rejects(label + "_body_oid_alias", lambda: policy._body("harmless/alias.py", fact["OID"]))
    rejects(label + "_protected_missing_name", lambda: policy.body(BASE, "anywhere/bootstrap.toml"))
    rejects(label + "_diff_old_oid", lambda: policy.content_diff(PAYLOAD))
    rejects(label + "_show_is_not_an_api", lambda: policy.git(("show", BASE + ":" + PAYLOAD)))
    rejects(label + "_batch_is_not_an_api", lambda: policy.git(("cat-file", "--batch")))
    rejects(label + "_unknown_fact_name", lambda: policy.historical_digests(["a" * 40], {}))
    subprocess.run = fake_run
    assert policy.historical_digests([fact["OID"], current[PAYLOAD]], {fact["OID"]: {PAYLOAD}, current[PAYLOAD]: {PAYLOAD}}) == {fact["OID"]: fact["RAW_SHA256"], current[PAYLOAD]: sha(current_payload)}
    if drift:
        drift_now = True
        rejects(label + "_mutable_ref", policy._fence)
        return
    old_argv = sys.argv
    sys.argv = [str(SOURCE), "INERT"]
    subprocess.run = fake_run
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            try:
                ns["_main_with_oracle"]({"findings": lambda *a: []})
                code = 0
            except SystemExit as exc:
                code = int(exc.code)
    finally:
        sys.argv = old_argv
        subprocess.run = ORIGINAL_RUN
    assert code == (1 if stale else 0), output.getvalue()
    if stale:
        assert "stale pin" in output.getvalue()
    assert not any(c[:2] == ["cat-file", "blob"] and c[2] == fact["OID"] for c in calls)
    rows.append({"control": label, "pass": True, "exit": code, "stdout": output.getvalue(), "protected_reader_calls": 0})


try:
    subprocess.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, b"", b"")
    rejects("current_oid_alias_before_content", lambda: run_case("current_alias", False, protected_current=True))
    rejects("index_oid_alias_before_content", lambda: run_case("index_alias", False, protected_index=True))
    run_case("mutable_ref", False, drift=True)
    run_case("real_stale_literal_bites", True)
    run_case("fresh_literal_passes_with_same_history", False)
finally:
    subprocess.run = ORIGINAL_RUN

assert SOURCE.read_bytes() and PROVIDER.read_bytes() == provider_raw
result = {"status": "PASS_INERT_PRIVATE_HISTORY_CONTROLS", "controls": rows,
          "tool_sha256": sha(SOURCE.read_bytes()), "provider_sha256": sha(provider_raw),
          "limitations": "No project PG/Ruff/Mypy/product or test imports. Static subprocesses are inert fixtures, not accepted checks. Earlier64/9 helper controls reused separately."}
(E / "CONTROLS_RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(result["status"], len(rows))
