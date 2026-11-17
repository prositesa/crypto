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
        elif args == ("diff", "--no-renames", "--raw", "-z", "--no-abbrev", BASE, HEAD):
            value = b"".join((":100644 100644 " + baseline[n] + " " + current[n] + " M\0" + n + "\0").encode() for n in current if baseline.get(n) != current[n])
        elif args == ("log", "--no-renames", "--raw", "-z", "--no-abbrev", "--format=", BASE + ".." + HEAD):
            value = (":100644 100644 " + fact["OID"] + " " + current[PAYLOAD] + " M\0" + PAYLOAD + "\0").encode()
        elif args == ("--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", BASE, HEAD, "--", TEST):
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

# PH1: reject all unrepresentable metadata before any source Path method.
Policy = ns["_PublicSourcePolicy"]
for path in ("deploy/router/bootstrap.toml.", "deploy/router/bootstrap.toml ",
             "public/CON.py", "public/NUL", "public/COM1.txt", "public/LPT9",
             "public/a:stream", "public/a\\b", "public/short~1",
             "tests/test_é.py", 'tests/test_"quoted".py', "tests/test_tab\tname.py",
             "tests/test_vertical\vname.py"):
    original_path_class = ns["Path"]
    def no_path(*args, **kwargs):
        raise AssertionError("SOURCE_PATH_TOUCHED_BEFORE_METADATA_REFUSAL")
    ns["Path"] = no_path
    try:
        rejects("unrepresentable_metadata_" + repr(path), lambda: Policy._path(path))
        unsafe = object.__new__(Policy)
        unsafe.current = {path: ("100644", "a" * 40)}
        unsafe.wt = "INERT"
        unsafe._fence = lambda: None
        rejects("physical_prepath_" + repr(path), unsafe.current_bytes)
    finally:
        ns["Path"] = original_path_class

# PH2: exact NUL parser refuses unknown/truncated/status/quoted names and does
# not silently discard a changed row, even when the retained name is valid.
policy = object.__new__(Policy)
good_row = (":100644 100644 " + "a" * 40 + " " + "b" * 40 + " M\0tests/test_ok.py\0").encode()
assert policy._raw_rows(good_row)[0][-1] == "tests/test_ok.py"
rows.append({"control": "exact_NUL_raw_metadata", "pass": True})
for label, raw in (("truncated", good_row[:-1]), ("unknown", b"junk\0name\0"),
                   ("rename_unknown", good_row.replace(b" M\0", b" R100\0")),
                   ("quoted_name", good_row.replace(b"tests/test_ok.py", b'"tests/test_ok.py"')),
                   ("TAB_name", good_row.replace(b"tests/test_ok.py", b"tests/test_\t.py")),
                   ("unicode_name", good_row.replace(b"tests/test_ok.py", "tests/test_é.py".encode()))):
    rejects("raw_" + label, lambda raw=raw: policy._raw_rows(raw))
policy.wt, policy.head, policy.base = "INERT", HEAD, BASE
policy.current = {"tests/test_ok.py": ("100644", "b" * 40)}
policy.baseline = {"tests/test_ok.py": ("100644", "a" * 40)}
saved_git = ns["_raw_git"]
ns["_raw_git"] = lambda *a, **kw: b""
try:
    rejects("omitted_changed_row", policy._changed_paths)
finally:
    ns["_raw_git"] = saved_git
for label, raw in (("duplicate", good_row + good_row),
                   ("unexpected_target", good_row.replace(b"tests/test_ok.py", b"tests/test_extra.py"))):
    ns["_raw_git"] = lambda *a, raw=raw, **kw: raw
    try:
        rejects("changed_" + label, policy._changed_paths)
    finally:
        ns["_raw_git"] = saved_git

# PH3: a bracket filename must be passed literally. Its wildcard match in the
# baseline intentionally points to the protected OID and must remain untouched.
policy = object.__new__(Policy)
policy.wt, policy.head, policy.base = "INERT", HEAD, BASE
literal = "tests/test_[x].py"
policy.current = {literal: ("100644", "b" * 40)}
policy.baseline = {literal: ("100644", "a" * 40), "tests/test_x.py": ("100644", fact["OID"])}
policy._fence = lambda: None
diff_calls = []
def literal_diff(wt, *args, **kw):
    assert args == ("--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", BASE, HEAD, "--", literal)
    diff_calls.append(args)
    return "@@ -1 +1 @@\n"
ns["_raw_git"] = literal_diff
try:
    assert policy.content_diff(literal) == "@@ -1 +1 @@\n"
finally:
    ns["_raw_git"] = saved_git
assert len(diff_calls) == 1
rows.append({"control": "bracket_path_literal_no_other_reader", "pass": True})

# Actual current_bytes on an exclusively owned synthetic public directory.
# This executes the real Path/stat/read/GitBlob comparison rather than replacing
# current_bytes with a stub. No real repository source or protected path exists.
scratch = Path("\\\\?\\" + str(E / "control-public-scratch-final"))
scratch.mkdir(exist_ok=False)
leaf = scratch / "public.txt"
leaf.write_bytes(b"public synthetic bytes\n")
policy = object.__new__(Policy)
policy.wt = str(scratch)
policy.current = {"public.txt": ("100644", oid(leaf.read_bytes()))}
policy._fence = lambda: None
policy.current_bytes()
rows.append({"control": "real_current_bytes_public_scratch", "pass": True})
leaf.write_bytes(b"changed public synthetic bytes\n")
rejects("real_current_bytes_wrong_GitBlob", policy.current_bytes)

assert SOURCE.read_bytes() and PROVIDER.read_bytes() == provider_raw
result = {"status": "PASS_INERT_PRIVATE_HISTORY_CONTROLS", "controls": rows,
          "tool_sha256": sha(SOURCE.read_bytes()), "provider_sha256": sha(provider_raw),
          "limitations": "No project PG/Ruff/Mypy/product or test imports. Static subprocesses are inert fixtures, not accepted checks. Earlier64/9 helper controls reused separately."}
(E / "CONTROLS_RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(result["status"], len(rows))
