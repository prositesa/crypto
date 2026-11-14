"""Only selected metadata functions and artificial inputs; no project/test import."""

import ast
import dataclasses
import fnmatch
import hashlib
import json
import re
from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-native-release-facts")
E = Path(__file__).parent
data = (W / "scripts/linux_gate.py").read_bytes()
tree = ast.parse(data.decode("utf-8"))
wanted = {
    "snapshot_refusal", "_PublicSource", "_public_source_name", "_public_metadata_rows",
    "_public_metadata_filter", "_public_source_metadata", "_public_source_bytes",
    "_PUBLIC_SOURCE_FILE_LIMIT", "PRUNED_DIRECTORIES", "TOOL_CACHE_DIRECTORIES",
    "SECRET_DIRS", "SECRET_NAMES",
}
nodes = [x for x in tree.body if
         (isinstance(x, (ast.FunctionDef, ast.ClassDef)) and x.name in wanted) or
         (isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name) and x.target.id in wanted)]
namespace = {"__name__": "__main__", "dataclass": dataclasses.dataclass, "Final": object,
             "fnmatch": fnmatch, "re": re, "hashlib": hashlib,
             "InfraError": type("InfraError", (Exception,), {})}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<metadata-only-source3>", "exec"), namespace)
refusal = namespace["InfraError"]
passed = []


def rejects(call):
    try:
        call()
    except refusal:
        return
    raise AssertionError("MUST_REFUSE")


def metadata(names):
    raw, index, blobs = b"", b"", {}
    for name, content in names.items():
        oid = hashlib.sha1(b"blob " + str(len(content)).encode("ascii") + b"\0" + content,
                           usedforsecurity=False).hexdigest()
        raw += f"100644 blob {oid}\t{name}\0".encode("ascii")
        index += f"100644 {oid} 0\t{name}\0".encode("ascii")
        blobs[oid] = content
    return raw, index, blobs


names = {"public/alias": b"opaque artificial DATA", "deploy/router/bootstrap.toml":
         b"opaque artificial DATA", "public/keep": b"admitted"}
for reverse in (False, True):
    raw, index, blobs = metadata(dict(reversed(list(names.items()))) if reverse else names)
    rows = namespace["_public_metadata_rows"](raw)
    assert rows == namespace["_public_metadata_rows"](index, index=True)
    assert [row[0] for row in namespace["_public_metadata_filter"](rows, b"")] == ["public/keep"]
    passed.append("two-pass-alias-order-" + str(reverse))
for name in ("../escape", "public\\alias", "public/NUL.txt", "public/trailing.",
             "public/control\nname", "--option", "public//child", "/absolute", "public/a:stream"):
    rejects(lambda: namespace["_public_metadata_rows"](
        b"100644 blob " + b"a" * 40 + b"\t" + name.encode("ascii") + b"\0"))
    passed.append("invalid-name-" + repr(name))
for raw in (b"120000 blob " + b"a" * 40 + b"\tx\0",
            b"160000 commit " + b"a" * 40 + b"\tx\0", b"100644 blob --help\tx\0",
            b"100644 blob " + b"a" * 40 + b"\tx", b""):
    rejects(lambda: namespace["_public_metadata_rows"](raw))
    passed.append("invalid-mode-framing-" + str(len(passed)))
for pair in (("x", "X"), ("x", "x/y")):
    raw, index, blobs = metadata(dict.fromkeys(pair, b"DATA"))
    rejects(lambda: namespace["_public_metadata_rows"](raw))
    passed.append("invalid-collision-" + repr(pair))
raw, index, blobs = metadata(names)
seen = []


def artificial_git(*arguments):
    seen.append(arguments)
    records = {
        ("rev-parse", "HEAD"): b"a" * 40,
        ("rev-parse", "a" * 40 + "^{tree}"): b"b" * 40,
        ("ls-tree", "-r", "--full-tree", "-z", "a" * 40): raw,
        ("ls-files", "--stage", "-z"): index,
        ("ls-files", "--cached", "--ignored", "--exclude-standard", "-z"): b"",
        ("ls-files", "--others", "--exclude-standard", "-z"): b"",
    }
    if arguments in records:
        return records[arguments]
    if len(arguments) == 3 and arguments[:2] == ("cat-file", "blob"):
        return blobs[arguments[2]]
    raise AssertionError("FORBIDDEN_REAL_GIT_OR_ARCHIVE")


namespace["_role_git_bytes"] = artificial_git
rejects(lambda: namespace["_public_source_metadata"](all_public=True))
assert not any(args[0] in {"archive", "cat-file"} for args in seen)
passed.append("all-public-guard-precontent-refusal")
sealed = namespace["_public_source_metadata"]()
assert namespace["_public_source_bytes"](sealed) == {"public/keep": b"admitted"}
assert [args for args in seen if args[0] == "cat-file"] == [("cat-file", "blob", sealed.public[0][2])]
passed.append("literal-public-oid-only-final-metadata")
result = {"format": "p6.source3.finite-artificial-data.v1", "source_sha256":
          hashlib.sha256(data).hexdigest(), "checks": passed, "passed": len(passed),
          "project_or_test_imports": False, "real_git_archive_or_blob": False,
          "protected_path_operations": False, "native_runtime_acceptance": "UNRUN"}
(E / "PUBLIC_METADATA_DATA_RESULT.json").write_text(json.dumps(result, indent=2) + "\n",
                                                    encoding="utf-8")
print(json.dumps(result))
