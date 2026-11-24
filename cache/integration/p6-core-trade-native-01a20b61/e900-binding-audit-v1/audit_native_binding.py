"""CACHE-only static Git/ZIP binding audit; never imports project/controller modules."""

import ast
import datetime
import email
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import zipfile

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/integration/p6-core-trade-native-01a20b61/e900-binding-audit-v1"
HEAD = "e90035b750811f209dc832ced8363d22e07390c2"
PRIOR = ROOT / ".cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2/delivery"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


objects = {}
for entry in git("ls-tree", "-r", "-z", HEAD).split(b"\0"):
    if entry:
        metadata, name = entry.split(b"\t", 1)
        mode, kind, oid = metadata.decode().split()
        if kind == "blob":
            objects[name.decode()] = {"mode": mode, "blob": oid}

reads = []


def blobs(paths):
    paths = list(dict.fromkeys(paths))
    data = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "--batch"],
        input="".join(objects[p]["blob"] + "\n" for p in paths).encode(),
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    result = {}
    offset = 0
    for path in paths:
        end = data.index(b"\n", offset)
        oid, kind, size = data[offset:end].decode().split()
        assert kind == "blob" and oid == objects[path]["blob"]
        start = end + 1
        stop = start + int(size)
        result[path] = data[start:stop]
        assert data[stop:stop + 1] == b"\n"
        offset = stop + 1
        reads.append(path)
    assert offset == len(data)
    return result


lookup = {}
for path in objects:
    if not path.endswith(".py"):
        continue
    parts = path.removesuffix(".py").split("/")
    if parts[0] == "src":
        parts = parts[1:]
    if parts[-1] == "__init__":
        parts = parts[:-1]
    if parts:
        module = ".".join(parts)
        assert module not in lookup, (module, lookup.get(module), path)
        lookup[module] = path

dynamic = []


class Imports(ast.NodeVisitor):
    def __init__(self, name, package):
        self.name, self.package, self.names = name, package, []

    def visit_If(self, node):
        if (isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING") or (
            isinstance(node.test, ast.Attribute) and ast.unparse(node.test) == "typing.TYPE_CHECKING"
        ):
            for child in node.orelse:
                self.visit(child)
        else:
            self.generic_visit(node)

    def visit_Import(self, node):
        self.names.extend(alias.name for alias in node.names)

    def visit_ImportFrom(self, node):
        base = node.module or ""
        if node.level:
            package = self.name if self.package else self.name.rpartition(".")[0]
            parts = package.split(".")
            base = ".".join(parts[:len(parts) - node.level + 1] + ([base] if base else []))
        if base:
            self.names.append(base)
            self.names.extend(base + "." + a.name for a in node.names if base + "." + a.name in lookup)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute) and ast.unparse(node.func).endswith("importlib.import_module"):
            target = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
            dynamic.append({"from": self.name, "literal": target, "line": node.lineno})
            if isinstance(target, str):
                self.names.append(target)
        self.generic_visit(node)


seen, external, raw_source = {}, {}, {}
queue = ["tests.unit.service.trade_core_native_controls"]
while queue:
    names = sorted(set(queue) - seen.keys())
    queue = []
    available = {name: lookup[name] for name in names if name in lookup}
    source = blobs(available.values())
    raw_source.update(source)
    for name, path in available.items():
        raw = source[path]
        seen[name] = {"path": path, "sha256": sha(raw), "bytes": len(raw), "blob": objects[path]["blob"]}
        visitor = Imports(name, path.endswith("/__init__.py"))
        visitor.visit(ast.parse(raw))
        for dependency in visitor.names:
            if dependency in lookup:
                queue.append(dependency)
            elif dependency.split(".")[0] not in sys.stdlib_module_names:
                external.setdefault(dependency, set()).add(name)
        parts = name.split(".")
        queue.extend(".".join(parts[:i]) for i in range(1, len(parts)) if ".".join(parts[:i]) in lookup)

data_paths = ["tests/unit/domain/data/exchange_rows_fapi.json", "tests/unit/domain/data/exchange_rows_dapi.json"]
extra = blobs(data_paths)
controls = ["scripts/linux_core_trade_control.py", "scripts/linux_gate.py", "scripts/linux_si9_root_control.py"]
profiles = [
    "deps/locks/core.lock", "deps/locks/safebox.lock", "requirements-dev.lock",
    "deploy/router/brain_cli_install.py", "scripts/deploy/build_claude_bundle.py",
    "scripts/deploy/verify_claude_bundle.py", "deploy/router/Dockerfile",
    "src/trader_safebox/data/MANIFEST.toml",
]
fixed = blobs(controls + profiles)


def definitions(raw):
    values = {}
    for node in ast.parse(raw).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            values[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    values[target.id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            values[node.target.id] = node
    return values


core = definitions(fixed[controls[0]])
root_control = definitions(fixed[controls[2]])
pins = ast.literal_eval(core["WHEELS"].value)
fixture = ast.literal_eval(core["FIXTURE"].value)
fixture_pin = ast.literal_eval(core["FIXTURE_SHA256"].value)
assert fixture == "tests/unit/service/trade_core_native_controls.py"
assert fixture_pin == sha(raw_source[fixture])
prior_closure = json.loads((PRIOR / "CORE-ACTUAL-CLOSURE-F7.json").read_bytes())
prior_wheels = json.loads((PRIOR / "ACTUAL-WHEELS-CLOSURE.json").read_bytes())
old = prior_closure["modules"]
closure_delta = {
    "added": sorted(set(seen) - old.keys()),
    "removed": sorted(set(old) - seen.keys()),
    "changed": [{"module": n, "path": seen[n]["path"], "before": old[n]["sha256"], "after": seen[n]["sha256"]} for n in sorted(set(seen) & old.keys()) if seen[n]["sha256"] != old[n]["sha256"]],
}
closure = {
    "head": HEAD, "kind": "Git blob AST only; all function bodies, excluding TYPE_CHECKING; no product/controller imports",
    "controls_sha256": fixture_pin, "modules": dict(sorted(seen.items())),
    "third_party_importers": {n: sorted(v) for n, v in sorted(external.items())},
    "dynamic_imports": dynamic,
    "captured_data_readers": [{"path": p, "sha256": sha(raw), "bytes": len(raw)} for p, raw in extra.items()],
    "delta_from_F7": closure_delta, "runtime": "UNRUN",
}

wheel_rows, elf_rows, merged, metadata, provided_roots = [], [], {}, {}, set()
for name, pin in sorted(pins.items()):
    path = ROOT / ".cache/integration/p6-core-trade-native-01a20b61/wheels" / name
    before = path.lstat()
    assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= 32 * 1024 * 1024
    data = path.read_bytes()
    assert sha(data) == pin
    after = path.lstat()
    assert all(getattr(before, f) == getattr(after, f) for f in ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns"))
    assert pin.encode() in fixed["deps/locks/core.lock"] or pin.encode() in fixed["requirements-dev.lock"]
    with zipfile.ZipFile(path) as archive:
        rows = archive.infolist()
        assert archive.testzip() is None
        assert 0 < len(rows) <= 20000 and len({r.filename for r in rows}) == len(rows)
        assert sum(r.file_size for r in rows) <= 128 * 1024 * 1024
        for row in rows:
            p = PurePosixPath(row.filename)
            assert row.filename.isascii() and "\\" not in row.filename and not p.is_absolute()
            assert all(part not in {"", ".", ".."} for part in row.filename.rstrip("/").split("/"))
            mode = row.external_attr >> 16
            assert stat.S_IFMT(mode) in {0, stat.S_IFREG, stat.S_IFDIR}
            assert not mode & (stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX) and not row.flag_bits & 1
            assert row.file_size <= 32 * 1024 * 1024
            assert p.suffix.lower() not in {".pth", ".pyc", ".pyo", ".pyd", ".dll", ".exe"}
            assert not any(part.endswith(".data") for part in p.parts)
            if row.is_dir():
                continue
            value = archive.read(row)
            assert len(value) == row.file_size and row.filename not in merged
            merged[row.filename] = len(value)
            if p.parts[0].endswith(".py"):
                provided_roots.add(p.parts[0][:-3])
            elif ".dist-info" not in p.parts[0]:
                provided_roots.add(p.parts[0].split(".")[0])
            if row.filename.endswith(".dist-info/METADATA"):
                parsed = email.message_from_bytes(value)
                metadata[parsed["Name"].lower().replace("_", "-")] = parsed["Version"]
            if p.suffix == ".so":
                assert "aarch64" in name and len(value) >= 64 and value[:6] == b"\x7fELF\x02\x01"
                assert int.from_bytes(value[18:20], "little") == 183
                elf_rows.append({"wheel": name, "member": row.filename, "sha256": sha(value)})
        wheel_rows.append({"name": name, "sha256": pin, "bytes": len(data), "members": len(rows)})
assert sum(merged.values()) <= 128 * 1024 * 1024
external_roots = sorted({n.split(".")[0] for n in external})
assert set(external_roots) <= provided_roots, sorted(set(external_roots) - provided_roots)
same_wheels = {r["name"]: r["sha256"] for r in prior_wheels["wheels"]} == pins
same_locks = sha(fixed["deps/locks/core.lock"]) == prior_wheels["core_lock_sha256"] and sha(fixed["requirements-dev.lock"]) == prior_wheels["dev_lock_sha256"]
wheel_report = {
    "head": HEAD, "kind": "stdlib ZIP/hash/METADATA/ELF headers only; no module, native extension or project imports",
    "wheels": wheel_rows, "wheel_count": len(wheel_rows), "ELF_AARCH64_members": elf_rows,
    "merged_members": len(merged), "merged_expanded_bytes": sum(merged.values()),
    "metadata_versions": metadata, "external_roots": external_roots,
    "prior_wheel_bytes_exact": same_wheels, "prior_core_dev_lock_bytes_exact": same_locks,
    "dependency_marker_evaluation": "Prior Linux/aarch64/3.14.8 static METADATA result reused only if same raw wheels and lock hashes; no ABI/native import credit",
    "prior_metadata_missing": prior_wheels["metadata_missing"] if same_wheels and same_locks else "MUST_RECHECK_CHANGED_INPUTS",
    "ABI_runtime": "UNRUN; tags/header/platform compatibility is not actual linker/import acceptance",
}

modes = ast.literal_eval(root_control["BRAIN_CLI_LIBRARY_MODES"].value)
library = blobs("deploy/router/" + n for n in modes)
kernel_sha = sha(library["deploy/router/supervisor.py"])
image_nodes = definitions(library["deploy/router/supervisor_image.py"])
kernel_pin = ast.literal_eval(image_nodes["KERNEL_SHA"].value)
assert kernel_sha == kernel_pin
approved_table = definitions(fixed["deploy/router/brain_cli_install.py"])["_APPROVED"].value
approved = {kw.arg: ast.literal_eval(kw.value) for kw in approved_table.args[0].values[0].keywords}
expected = {
    "artifact_bytes": "BRAIN_APPROVED_ARTIFACT_BYTES", "artifact_sha256": "BRAIN_APPROVED_ARTIFACT_SHA256",
    "tar_bytes": "BRAIN_APPROVED_TAR_BYTES", "tar_sha256": "BRAIN_APPROVED_TAR_SHA256",
    "installed_tree_sha256": "BRAIN_APPROVED_TREE_SHA256",
}
for field, name in expected.items():
    assert approved[field] == ast.literal_eval(root_control[name].value)
context = {
    "format": "trader.image-context.v1", "image": {"version": "0.2.1"},
    "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
    "source": {"head": HEAD, "files": len(modes)},
    "lock_sha256": sha(fixed["deps/locks/safebox.lock"]),
    "files": {name: {"sha256": sha(library["deploy/router/" + name]), "size": len(library["deploy/router/" + name])} for name in modes},
}
canonical_context = json.dumps(context, sort_keys=True, separators=(",", ":")).encode("ascii")
bindings = {
    "head": HEAD, "fixture_actual_equals_declared": fixture_pin,
    "native_control_sources": {p: {"sha256": sha(data), "blob": objects[p]["blob"]} for p, data in fixed.items() if p in controls},
    "kernel_actual_sha256": kernel_sha, "IMAGE_Kernel_pin": kernel_pin,
    "approved_native_context": context, "approved_context_sha256": sha(canonical_context),
    "approved_original_table": approved, "approved_original_table_matches_native_constants": True,
    "approved_LIBRARY_MODES": modes,
    "approved_artifact_access": "No vendor archive/ELF read; fixed artifact metadata checked separately, no synthetic/candidate promotion",
    "runtime": "UNRUN",
}
assert not any(Path(p).name.startswith("bootstrap") and p.endswith(".toml") for p in reads)
guard_report = {
    "head": HEAD, "Git_blob_paths_read": sorted(set(reads)),
    "physical_bootstrap_files_read": 0, "Git_bootstrap_toml_content_reads": 0,
    "project_or_native_control_modules_imported": 0, "native_extensions_loaded": 0,
    "native_or_Docker_or_SSH_or_key_access": 0,
    "scope": "Source paths read from exact Git blob IDs; physical reads only public immutable prior reports and pinned wheel ZIPs",
}
for name, value in [("core-closure-e900.json", closure), ("wheel-metadata-e900.json", wheel_report), ("native-bindings-e900.json", bindings), ("read-boundaries-e900.json", guard_report)]:
    path = OUT / name
    assert not path.exists(), path
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"head": HEAD, "modules": len(seen), "F7_delta": closure_delta, "external_roots": external_roots, "dynamic_imports": dynamic, "wheels": len(wheel_rows), "ELF": len(elf_rows), "same_wheels": same_wheels, "same_locks": same_locks, "kernel_actual_equals_pin": kernel_sha, "approved_context_sha256": sha(canonical_context), "bootstrap_physical_reads": 0, "product_imports": 0}, indent=2))
