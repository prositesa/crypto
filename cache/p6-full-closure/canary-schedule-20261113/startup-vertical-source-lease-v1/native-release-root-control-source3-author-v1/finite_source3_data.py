"""Actual selected source functions with finite inert DATA; no project/test imports or runtime."""
import ast
import dataclasses
import fnmatch
import gzip
import hashlib
import io
import json
import re
import stat
import tarfile
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from types import MethodType, ModuleType, SimpleNamespace
from typing import Any, Final

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-native-release-facts"
E = Path(__file__).parent
D = E / "data-007-final-source3"
D.mkdir(exist_ok=False)
gate_bytes = (W / "scripts/linux_gate.py").read_bytes()
root_bytes = (W / "scripts/linux_si9_root_control.py").read_bytes()
test_bytes = (W / "tests/unit/scaffold/test_linux_gate_router.py").read_bytes()
gate_tree = ast.parse(gate_bytes.decode("utf-8"))
root_tree = ast.parse(root_bytes.decode("utf-8"))
test_tree = ast.parse(test_bytes.decode("utf-8"))
functions = {
    "snapshot_refusal", "_PublicSource", "_public_source_name", "_public_metadata_rows",
    "_public_metadata_filter", "_public_source_metadata", "_public_source_bytes",
    "_release_public_pack", "_role_pack_inputs", "_tar_member", "write_pack", "venv_key",
    "job_document", "_router_role_run", "_role_fresh_artifacts", "_role_record_pairs",
    "_role_canonical", "_release_child_findings", "_release_reply_findings",
    "_release_inputs_refused", "release_native_findings",
    "validate_root_role_run", "validate_label", "validate_venv_key", "_role_windows_artifact_reader",
}
constants = {
    "_PUBLIC_SOURCE_FILE_LIMIT", "_PUBLIC_DENIED_OIDS", "SECRET_DIRS", "SECRET_NAMES",
    "TOOL_CACHE_DIRECTORIES", "PRUNED_DIRECTORIES", "FILE_MODE", "DIRECTORY_MODE", "PACK_UID",
    "ROUTER_PACK", "ROUTER_JOB", "ROUTER_JOB_SCHEMA", "IMAGE_LOCKS", "ROUTER_MACHINE", "RELEASE_NATIVE_CASE",
    "_ROOT_ROLE_RUN_RE", "_LABEL_RE", "_VENV_KEY_RE",
}
nodes = [x for x in gate_tree.body if
         (isinstance(x, (ast.FunctionDef, ast.ClassDef)) and x.name in functions) or
         (isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name) and x.target.id in constants)]
ns = dict(globals(), __name__="__main__", dataclass=dataclasses.dataclass,
          InfraError=type("InfraError", (Exception,), {}), UsageError=type("UsageError", (Exception,), {}),
          RouterJob=SimpleNamespace, RouterLink=object)
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<actual-source3-public-DATA>", "exec"), ns)
refusal = ns["InfraError"]
passed = []


def refuses(label, call, kind=refusal):
    try:
        call()
    except kind:
        passed.append(label)
        return
    raise AssertionError("MUST_REFUSE " + label)


def metadata(names, aliases=None):
    raw, index, blobs = b"", b"", {}
    for name, body in names.items():
        oid = hashlib.sha1(b"blob " + str(len(body)).encode("ascii") + b"\0" + body,
                           usedforsecurity=False).hexdigest()
        if aliases and name in aliases:
            oid = aliases[name]
        else:
            blobs[oid] = body
        raw += f"100644 blob {oid}\t{name}\0".encode("ascii")
        index += f"100644 {oid} 0\t{name}\0".encode("ascii")
    return raw, index, blobs


def install_git(names, aliases=None):
    raw, index, blobs = metadata(names, aliases)
    seen = []
    records = {
        ("rev-parse", "HEAD"): b"a" * 40,
        ("rev-parse", "a" * 40 + "^{tree}"): b"b" * 40,
        ("ls-tree", "-r", "--full-tree", "-z", "a" * 40): raw,
        ("ls-files", "--stage", "-z"): index,
        ("ls-files", "--cached", "--ignored", "--exclude-standard", "-z"): b"",
        ("ls-files", "--others", "--exclude-standard", "-z"): b"",
    }

    def git(*args):
        seen.append(args)
        if args in records:
            return records[args]
        if len(args) == 3 and args[:2] == ("cat-file", "blob") and args[2] in blobs:
            return blobs[args[2]]
        raise AssertionError("FORBIDDEN_UNADMITTED_BLOB_OR_REAL_GIT " + repr(args))
    ns["_role_git_bytes"] = git
    return seen, records


for reverse in (False, True):
    names = {"public/alias": b"opaque DATA", "deploy/router/bootstrap.toml": b"opaque DATA",
             "public/keep": b"keep"}
    if reverse:
        names = dict(reversed(list(names.items())))
    seen, _records = install_git(names)
    sealed = ns["_public_source_metadata"]()
    assert ns["_public_source_bytes"](sealed) == {"public/keep": b"keep"}
    assert len([args for args in seen if args[0] == "cat-file"]) == 1
    passed.append("actual-loader-two-pass-alias-order-" + str(reverse))
denied = next(iter(ns["_PUBLIC_DENIED_OIDS"]))
seen, _records = install_git({"public/alias": b"NO DENIED BODY PROVIDED", "public/keep": b"keep"},
                            {"public/alias": denied})
sealed = ns["_public_source_metadata"]()
assert ns["_public_source_bytes"](sealed) == {"public/keep": b"keep"}
assert not any(args == ("cat-file", "blob", denied) for args in seen)
passed.append("actual-loader-known-denied-alias-only-zero-forbidden-read")
refuses("old-all-public-known-denied-alias-only", lambda: ns["_public_source_metadata"](all_public=True))
reader_names = {"scripts/deploy/build_image_context.py": b"NO DENIED BODY PROVIDED",
                "scripts/deploy/build_sbox_bootstrap.py": b"public builder DATA",
                "deploy/router/release_manifest.py": b"public verifier DATA"}
seen, _records = install_git(reader_names, {"scripts/deploy/build_image_context.py": denied})
refuses("actual-windows-reader-admitted-oid-policy-before-helper-content",
        lambda: ns["_role_windows_artifact_reader"]())
assert not any(args[0] in {"cat-file", "show", "archive"} for args in seen)
for edge in ("head", "index"):
    seen, records = install_git({"public/keep": b"keep"})
    sealed = ns["_public_source_metadata"]()
    if edge == "head":
        records[("rev-parse", "HEAD")] = b"c" * 40
    else:
        key = ("ls-files", "--stage", "-z")
        records[key] = records[key].replace(b" 0\t", b" 1\t")
    refuses("actual-loader-" + edge + "-drift-before-first-read", lambda: ns["_public_source_bytes"](sealed))
    assert not any(args[0] == "cat-file" for args in seen)
for name in ("../escape", "public\\alias", "public/NUL.txt", "public/trailing.",
             "public/control\nname", "--option", "public//child", "/absolute", "public/a:stream"):
    raw = b"100644 blob " + b"a" * 40 + b"\t" + name.encode("ascii") + b"\0"
    refuses("invalid-name-" + repr(name), lambda: ns["_public_metadata_rows"](raw))
for raw in (b"120000 blob " + b"a" * 40 + b"\tx\0", b"160000 commit " + b"a" * 40 + b"\tx\0",
            b"100644 blob --help\tx\0", b"100644 blob " + b"a" * 40 + b"\tx", b""):
    refuses("invalid-mode-framing-" + str(len(passed)), lambda: ns["_public_metadata_rows"](raw))
for pair in (("x", "X"), ("x", "x/y")):
    raw, _index, _blobs = metadata(dict.fromkeys(pair, b"DATA"))
    refuses("invalid-alias-prefix-" + repr(pair), lambda: ns["_public_metadata_rows"](raw))

with tempfile.TemporaryDirectory(prefix="source3-public-DATA-", dir=D) as temporary:
    path = Path(temporary)
    names = {"requirements.lock": b"lock DATA", "requirements-dev.lock": b"dev DATA", "public/keep": b"keep"}
    seen, records = install_git(names)
    effects = []

    def target_window(*_args):
        oid = denied.encode("ascii")
        records[("ls-tree", "-r", "--full-tree", "-z", "a" * 40)] += b"100644 blob " + oid + b"\tpublic/alias\0"
        records[("ls-files", "--stage", "-z")] += b"100644 " + oid + b" 0\tpublic/alias\0"

    def no_content(*_args):
        effects.append("FORBIDDEN_MUTABLE_OR_DENIED_CONTENT")
        raise AssertionError("FORBIDDEN_CONTENT")
    ns["check_target"] = target_window
    original_writer, original_venv = ns["write_pack"], ns["venv_key"]
    ns["write_pack"], ns["venv_key"] = no_content, no_content
    refuses("actual-old-entry-target-window-alias-before-pack-and-venv",
            lambda: ns["_router_role_run"](None, "DATA", SimpleNamespace(root_control="sbox-installed-role"), path))
    assert not effects and not any(args[0] in {"cat-file", "archive"} for args in seen)
    ns["write_pack"], ns["venv_key"] = original_writer, original_venv
    seen, _records = install_git(names)
    public = path / "pack-stage"
    public.mkdir()
    job = SimpleNamespace(mode="pytest", leg="A", args=(), root_control="sbox-installed-role")
    counts, sealed, source = ns["_release_public_pack"](public, public / "pack.tar.gz", "DATA", job, all_public=True)
    captured, _rows = ns["_role_pack_inputs"](public / "pack.tar.gz")
    assert captured == source == names and counts["files"] == len(names)
    assert counts["skipped"] == 0 and counts["refused"] == {}
    passed.append("actual-unchanged-writer-and-pack-parser-over-immutable-public-only-bytes")

gate_data = SimpleNamespace(RELEASE_NATIVE_CASE=ns["RELEASE_NATIVE_CASE"])
helper = next(x for x in test_tree.body if isinstance(x, ast.FunctionDef) and x.name == "_native_release_report_data")
report_ns = {"Any": Any, "gate": gate_data}
exec(compile(ast.Module(body=[helper], type_ignores=[]), "<report-grammar-DATA-only>", "exec"), report_ns)
with tempfile.TemporaryDirectory(prefix="source3-missing-public-input-DATA-", dir=D) as temporary:
    path = Path(temporary)
    seen, _records = install_git({"public/keep": b"DATA"})
    refuses("actual-native-case-missing-admitted-template-before-any-content-or-build",
            lambda: ns["_release_public_pack"](path, path / "pack.tar.gz", "DATA",
                SimpleNamespace(root_control=ns["RELEASE_NATIVE_CASE"])))
    assert not any(args[0] in {"cat-file", "show", "archive"} for args in seen)
    assert not list(path.iterdir())

for field in ("observed_schemas", "root_reply", "build_child", "consumer_child", "image_child", "cleanup",
              "source_before_after_held", "platform_facts_constructed", "selfcheck_accepted", "activation_accepted",
              "full_native_image_accepted", "phase_accepted"):
    result, inputs, run = report_ns["_native_release_report_data"]()
    assert ns["release_native_findings"](result, inputs, run) == []
    value = result["root_control"][field]
    result["root_control"][field] = ({"core.db": 0, "market.db": 0} if field == "observed_schemas"
                                      else not value if type(value) is bool else True)
    assert ns["release_native_findings"](result, inputs, run)
    passed.append("inert-report-refuses-promotion-" + field)
for field in ("head", "source_sha256", "source_files", "root_control_source"):
    result, inputs, run = report_ns["_native_release_report_data"]()
    inputs[field] = None
    assert ns["release_native_findings"](result, inputs, run)
    passed.append("inert-report-source-binding-" + field)
result, inputs, run = report_ns["_native_release_report_data"]()
result["root_control"]["root_reply"]["observation"]["schemas"] = {"core.db": 0, "market.db": 0}
assert ns["release_native_findings"](result, inputs, run)
passed.append("declared-zero-ranges-never-observed-schema-zero")

prefix = next(x for x in root_tree.body if isinstance(x, ast.ClassDef) and x.name == "_ReleasePrefix")
methods = [x for x in prefix.body if isinstance(x, ast.FunctionDef) and x.name in {"admit", "file_limit", "check_size"}]
source_name = next(x for x in root_tree.body if isinstance(x, ast.FunctionDef) and x.name == "_role_source_name")
root_constants = {"ROLE_ARTIFACT_LIMIT", "RELEASE_BUNDLE_LIMIT", "RELEASE_MEMBER_LIMIT"}
root_nodes = [x for x in root_tree.body if isinstance(x, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id in root_constants for t in x.targets)]
root_ns = dict(globals(), require=lambda value: None if value else (_ for _ in ()).throw(refusal("REFUSED")))
exec(compile(ast.Module(body=[*root_nodes, source_name, *methods], type_ignores=[]), "<pure-leaf-bound-DATA>", "exec"), root_ns)
policy = SimpleNamespace(purpose="build", artifacts={})
policy.file_limit = MethodType(root_ns["file_limit"], policy)
root_ns["admit"](policy, "spot/bundle.tar", b"DATA", bundle=True)
root_ns["admit"](policy, "spot/runtime-wheels/public.whl", b"DATA")
root_ns["check_size"](policy, "spot/bundle.tar", root_ns["RELEASE_BUNDLE_LIMIT"])
root_ns["check_size"](policy, "spot/runtime-wheels/public.whl", root_ns["RELEASE_MEMBER_LIMIT"])
passed.append("declared-known-leaf-original-bundle-and-member-limits")
refuses("declared-known-bundle-oversize", lambda: root_ns["check_size"](policy, "spot/bundle.tar", root_ns["RELEASE_BUNDLE_LIMIT"] + 1))
refuses("declared-other-leaf-remains-original32", lambda: root_ns["check_size"](policy, "spot/unrelated", root_ns["ROLE_ARTIFACT_LIMIT"] + 1))
refuses("no-prefix-wide-bundle-limit", lambda: root_ns["admit"](policy, "spot/unrelated/bundle.tar", b"DATA", bundle=True))
policy.purpose = "other"
refuses("wrong-purpose-never-gets-bundle-limit", lambda: root_ns["admit"](policy, "spot/bundle.tar", b"DATA", bundle=True))

copy_node = next(x for x in root_tree.body if isinstance(x, ast.FunctionDef) and x.name == "_release_copy_artifacts")
copy_calls = [x for x in ast.walk(copy_node) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name)
              and x.func.id == "_release_stage_bytes"]
assert len(copy_calls) == 2
assert {ast.unparse(x.args[-1]) for x in copy_calls} == {
    "min(RELEASE_MEMBER_LIMIT, remaining)", "min(RELEASE_BUNDLE_LIMIT, remaining)"}
passed.append("source-fstat-budget-bound-supplied-before-each-read")
qualify = next(x for x in root_tree.body if isinstance(x, ast.FunctionDef) and x.name == "_release_qualify")
assert any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "_release_backend"
           for x in ast.walk(qualify))
passed.append("source-independent-root-backend-lock-recheck-present")
result = {"format": "p6.source3.finite-inert-data.v1", "status": "PASS", "passed": len(passed), "checks": passed,
          "source3": {"scripts/linux_gate.py": hashlib.sha256(gate_bytes).hexdigest(),
                      "scripts/linux_si9_root_control.py": hashlib.sha256(root_bytes).hexdigest(),
                      "tests/unit/scaffold/test_linux_gate_router.py": hashlib.sha256(test_bytes).hexdigest()},
          "project_or_test_module_imports": False, "real_git_or_protected_path_operations": False,
          "actual_native_Root_UID_caps_FD_build_runtime": "ALL_UNRUN", "pytest": "ALL_UNRUN",
          "source_class_methods_and_report_fields": "Inert metadata/grammar DATA only; never a Root authority or phase result"}
(D / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
