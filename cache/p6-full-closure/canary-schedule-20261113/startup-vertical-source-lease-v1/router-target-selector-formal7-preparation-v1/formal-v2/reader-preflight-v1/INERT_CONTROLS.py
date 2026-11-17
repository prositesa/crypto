"""All Git responses are public literals; no project or subprocess is executed."""
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

P = Path(__file__).parent
helper = P / "READER_PREFLIGHT.py"
raw_helper = helper.read_bytes()
compile(raw_helper, str(helper), "exec")
spec = importlib.util.spec_from_file_location("reader_preflight_inert_subject", helper)
assert spec is not None and spec.loader is not None
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)

H, O, B, T, PARENT = (str(i) * 40 for i in range(1, 6))
NAMES = sorted(subject.SOURCE3 | {"docs/HANDOFF.md"})
OLD = {path: ("100644", format(i + 10, "040x")) for i, path in enumerate(NAMES)}
NEW = {path: ("100644", format(i + 20, "040x")) for i, path in enumerate(NAMES)}
CONTRACT = {"head": H, "tree": T, "origin_main": O, "merge_base": B, "count": len(NAMES),
            "expected_changed_paths": NAMES, "qualified_document_paths": ["docs/HANDOFF.md"]}


def tree(mapping, *, index=False):
    return b"".join((mode + (" " + oid + " 0" if index else " blob " + oid) + "\t" + path).encode()
                    + b"\0" for path, (mode, oid) in sorted(mapping.items()))


def changes(*, text=False, changed=NAMES):
    rows = []
    for path in changed:
        header = f":100644 100644 {OLD[path][1]} {NEW[path][1]} M"
        rows.append((header + "\t" + path + "\n").encode() if text
                    else header.encode() + b"\0" + path.encode() + b"\0")
    return b"".join(rows)


class FakeGit:
    def __init__(self, *, protected_tree=None, protected_index=False, default_changed=False,
                 names_missing=False, drift=False, truncated_revisions=False):
        self.calls = []
        self.head_reads = 0
        self.protected_tree = protected_tree
        self.protected_index = protected_index
        self.default_changed = default_changed
        self.names_missing = names_missing
        self.drift = drift
        self.truncated_revisions = truncated_revisions

    def __call__(self, *args):
        self.calls.append(args)
        assert args[0] not in {"show", "cat-file", "status", "config", "checkout", "worktree"}
        if args == ("rev-parse", "HEAD"):
            self.head_reads += 1
            return (("6" * 40 if self.drift and self.head_reads > 1 else H) + "\n").encode()
        if args == ("rev-parse", "origin/main"):
            return (O + "\n").encode()
        if args[0] == "merge-base":
            return (B + "\n").encode()
        if args[0] == "rev-parse" and args[1].endswith("^{tree}"):
            return (T + "\n").encode()
        if args == ("ls-files", "--stage", "-z"):
            mapping = dict(NEW)
            if self.protected_index:
                mapping[NAMES[0]] = ("100644", subject.DENIED)
            return tree(mapping, index=True)
        if args[0] == "rev-list":
            result = f"{H} {PARENT}\n".encode()
            return result[:-1] if self.truncated_revisions else result
        if args[:4] == ("ls-tree", "-r", "-z", args[-1]):
            mapping = dict(NEW if args[-1] == H else OLD)
            if args[-1] == self.protected_tree:
                mapping[NAMES[0]] = ("100644", subject.DENIED)
            return tree(mapping)
        if args[:3] == ("diff", "--name-only", "--diff-filter=AMR"):
            names = NAMES[:-1] if self.names_missing else NAMES
            return ("\n".join(names) + "\n").encode()
        if args[0] == "diff":
            if self.default_changed and "--no-renames" not in args:
                return changes(changed=NAMES[:-1])
            return changes()
        if args[0] == "log":
            return changes(text="-z" not in args)
        raise AssertionError("unrecognized inert command " + repr(args))


records = []


def run(name, fake=None, contract=None, *, expected="HOLD", no_diff=False, no_git=False):
    fake = fake or FakeGit()
    result = subject.evaluate(fake, copy.deepcopy(CONTRACT if contract is None else contract))
    assert result["status"] == expected, (name, result)
    if no_diff:
        assert not any(call[0] in {"diff", "log"} for call in fake.calls), (name, fake.calls)
    if no_git:
        assert not fake.calls, (name, fake.calls)
    records.append({"control": name, "pass": True, "status": result["status"],
                    "calls": len(fake.calls), "primary_error": result["primary_error"],
                    "finalization_errors": result["finalization_errors"]})


try:
    run("healthy_public_metadata", expected="METADATA_ELIGIBLE_ONLY_NOT_C0_OR_PG")
    run("protected_current_tree_before_diff", FakeGit(protected_tree=H), no_diff=True)
    run("protected_parent_tree_before_diff", FakeGit(protected_tree=PARENT), no_diff=True)
    run("protected_base_tree_before_diff", FakeGit(protected_tree=B), no_diff=True)
    run("protected_stage_zero_before_diff", FakeGit(protected_index=True), no_diff=True)
    run("original_default_diff_cannot_drop_row", FakeGit(default_changed=True))
    run("original_name_parser_cannot_drop_row", FakeGit(names_missing=True))
    run("context_drift_is_terminal_hold", FakeGit(drift=True))
    run("truncated_revision_list", FakeGit(truncated_revisions=True), no_diff=True)
    invalid = copy.deepcopy(CONTRACT)
    invalid["count"] = True
    run("boolean_count_rejected_before_git", contract=invalid, no_git=True)
    invalid = copy.deepcopy(CONTRACT)
    invalid["head"] = "not-an-oid"
    run("invalid_head_rejected_before_git", contract=invalid, no_git=True)
    invalid = copy.deepcopy(CONTRACT)
    invalid["qualified_document_paths"] += ["docs/unreviewed.md"]
    run("arbitrary_document_rejected_before_git", contract=invalid, no_git=True)
    invalid = copy.deepcopy(CONTRACT)
    invalid["expected_changed_paths"] += ["src/unowned.py"]
    run("unowned_source_rejected_before_git", contract=invalid, no_git=True)
    for label, raw in (
        ("protected_raw_object", b":100644 100644 " + subject.DENIED.encode() + b" " + b"1" * 40 + b" M\0public.py\0"),
        ("raw_rename_refused", b":100644 100644 " + b"1" * 40 + b" " + b"2" * 40 + b" R100\0a.py\0b.py\0"),
        ("raw_truncated_refused", changes()[:-1]),
    ):
        try:
            subject.raw_changes(raw)
        except subject.Refusal:
            records.append({"control": label, "pass": True})
        else:
            raise AssertionError(label)
    for value in ("deploy/router/bootstrap.toml", "public/CON.txt", "public/a[1].py", "a/../b.py"):
        try:
            subject.name(value)
        except subject.Refusal:
            records.append({"control": "name_refusal_" + value, "pass": True})
        else:
            raise AssertionError(value)
    with patch.object(Path, "read_bytes", side_effect=AssertionError("contract body reader must not be reached")):
        try:
            subject.read_contract(P / ".." / "unowned.json")
        except subject.Refusal:
            records.append({"control": "contract_traversal_before_read", "pass": True})
        else:
            raise AssertionError("contract traversal accepted")
    with (patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=0o100644, st_file_attributes=0x400)),
          patch.object(Path, "read_bytes", side_effect=AssertionError("reparse contract body must not be read"))):
        try:
            subject.read_contract(P / "public.json")
        except subject.Refusal:
            records.append({"control": "contract_reparse_before_read", "pass": True})
        else:
            raise AssertionError("reparse contract accepted")
    with tempfile.TemporaryDirectory(dir=P) as directory:
        contract = copy.deepcopy(CONTRACT)
        contract.update(status="REVIEWED_CURRENT_METADATA_CONTRACT",
                        helper_sha256=hashlib.sha256(raw_helper).hexdigest(),
                        original_prover_sha256=subject.ORIGINAL_PROVER)
        path = Path(directory) / "public.json"
        public = (json.dumps(contract) + "\n").encode("utf-8")
        path.write_bytes(public)
        parsed, retained = subject.read_contract(path)
        assert parsed == contract and retained == public
        records.append({"control": "exact_public_contract_reader", "pass": True})
    assert helper.read_bytes() == raw_helper
    result = {"status": "PASS_INERT_PUBLIC_METADATA_ONLY", "helper_sha256": hashlib.sha256(raw_helper).hexdigest(),
              "controls": records, "actual_project_git_invoked": False, "protected_body_reads": False,
              "standalone_C0": False}
    (P / "INERT_RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"status": result["status"], "count": len(records), "helper_sha256": result["helper_sha256"]}))
except BaseException as error:
    (P / "INERT_FAILURE.json").write_bytes((json.dumps({"completed": records, "error_type": type(error).__name__,
                                                     "error": str(error)}, indent=2) + "\n").encode("utf-8"))
    raise
