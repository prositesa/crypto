"""Pure cache diagnostic preparation; original package/source/result immutable."""

import ast
import base64
import copy
import hashlib
import json
import shutil
import stat
import subprocess
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = Path("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-p/bound")
NEW = Path("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-d")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)


def replace(tree, name, value):
    nodes = [
        n
        for n in tree.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)
    ]
    assert len(nodes) == 1, name
    nodes[0].value = ast.parse(repr(value), mode="eval").body


def main():
    assert (
        sha(HERE / "CLAIM.json")
        == "35533b7d9f6347207984b937c22560eacb992bbdcb1f5bf8b1470b92c6121c80"
    )
    first = OLD / "P6-CLOCK-ROOT-RELAY-18c-positive"
    assert (
        sha(first / "result.json")
        == "7cfb1012f92cb345a1f2b061d875f5ba03f8473b8a653812c4860924015b1165"
    )
    assert (
        sha(first / "raw.log") == "4cb3d63ff065d2eb17c93bbb6ca1c4b96c3a9d149d206ef80ed72a0e9a5fef4f"
    )
    oldpins = {p.name: sha(p) for p in OLD.iterdir() if p.is_file()}
    frozen = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-clock-relay1")
    raw = (frozen / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    assert (
        manifest["head"] == "18c626f10464b4ae83a642239598b9bf2eff711a"
        and manifest["file_count"] == 2031
    )
    assert manifest["all_git_blobs_match"] is True
    assert (
        sha(frozen / "frozen.zip")
        == manifest["archive_sha256"]
        == "6def5a03bf1284d7cce60e45ca2926bc882e16dc48067663a17bac8ccbca80b5"
    )
    NEW.mkdir()
    source = NEW / "source"
    source.mkdir()
    files = manifest["files"]
    with zipfile.ZipFile(frozen / "frozen.zip") as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        assert len(members) == len({m.filename for m in members}) == len(files) == 2031
        assert {m.filename for m in members} == set(files)
        parents = {
            p.as_posix() + "/" for name in files for p in Path(name).parents if p.as_posix() != "."
        }
        for member in archive.infolist():
            name = member.filename.rstrip("/")
            assert name and not name.startswith("/") and "\\" not in name
            assert all(p not in {"", ".", ".."} for p in name.split("/"))
            assert not stat.S_ISLNK(member.external_attr >> 16)
            if member.is_dir():
                assert member.filename in parents
        for member in members:
            data = archive.read(member)
            assert hashlib.sha256(data).hexdigest() == files[member.filename]
            path = source / member.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            assert path.resolve().is_relative_to(source.resolve())
            with path.open("xb") as output:
                output.write(data)
    (NEW / "manifest.json").write_bytes(raw)
    shutil.copyfile(frozen / "frozen.zip", NEW / "frozen.zip")
    path = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
    assert files[path] == "bda59945e56725e85b42dd09e1e043b966b29aeed538bb38ac23af9e91669644"
    codes = set()
    frames = {}
    for relative in (path, "deploy/router/supervisor.py"):
        tree = ast.parse((source / relative).read_text(encoding="utf-8"))
        frames["/work/" + relative] = [
            (n.name, min([n.lineno, *[d.lineno for d in n.decorator_list]]), n.end_lineno)
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if relative == path:
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "_require"
                    and len(node.args) == 2
                    and isinstance(node.args[1], ast.Constant)
                    and type(node.args[1].value) is str
                ):
                    codes.add(node.args[1].value)
                if (
                    isinstance(node, ast.Raise)
                    and isinstance(node.exc, ast.Call)
                    and isinstance(node.exc.func, ast.Name)
                    and node.exc.func.id == "AssertionError"
                    and len(node.exc.args) == 1
                    and isinstance(node.exc.args[0], ast.Constant)
                    and type(node.exc.args[0].value) is str
                ):
                    codes.add(node.exc.args[0].value)
    diagnostic = ast.parse((HERE / "diagnostic.py").read_text(encoding="utf-8"))
    # Convert typed whitelist declarations to actual frozen AST-derived literals.
    for node in diagnostic.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "DIAG_CODES":
                node.value = ast.parse(repr(codes), mode="eval").body
            if node.target.id == "DIAG_FRAMES":
                node.value = ast.parse(repr(frames), mode="eval").body
    (HERE / "diagnostic-bound-whitelist.py").write_text(
        ast.unparse(ast.fix_missing_locations(diagnostic)) + "\n", encoding="utf-8", newline="\n"
    )
    inner_old = ast.parse((OLD / "container_driver.py").read_text(encoding="utf-8"))
    inner = copy.deepcopy(inner_old)
    outer_old = ast.parse((OLD / "runner.py").read_text(encoding="utf-8"))
    outer = copy.deepcopy(outer_old)
    for tree in (inner, outer):
        imported = {dump(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))}
        for node in diagnostic.body:
            if (
                isinstance(node, (ast.Import, ast.ImportFrom))
                and not (isinstance(node, ast.ImportFrom) and node.module == "__future__")
                and dump(node) not in imported
            ):
                tree.body.insert(2, copy.deepcopy(node))
                imported.add(dump(node))
        additions = [
            copy.deepcopy(n)
            for n in diagnostic.body
            if isinstance(n, (ast.FunctionDef, ast.Assign, ast.AnnAssign))
        ]
        for node in additions:
            if isinstance(node, ast.AnnAssign):
                node = ast.Assign(targets=[node.target], value=node.value)
            tree.body.insert(-1, node)
    worker = next(n for n in inner.body if isinstance(n, ast.FunctionDef) and n.name == "worker")
    before = next(
        i
        for i, n in enumerate(worker.body)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "failure" for t in n.targets)
    )
    worker.body.insert(before, ast.parse("directory_before = diagnostic_paths()").body[0])
    handler = next(
        n
        for n in worker.body
        if isinstance(n, ast.Try)
        and n.handlers
        and ast.unparse(n.handlers[0].type) == "BaseException"
        and any(
            isinstance(x, ast.Expr)
            and isinstance(x.value, ast.Call)
            and ast.unparse(x.value.func) == "control"
            for x in n.body
        )
    ).handlers[0]
    handler.body += ast.parse("""
print(json.dumps({"status":"CLOCK_EARLY_FAILURE_DIAGNOSTIC","function":function,
    "failure":diagnostic_chain(error),"paths_before":directory_before,
    "paths_after":diagnostic_paths(),"source_unchanged":digest(WORK/path)==FILES[path],
    "diagnostic_only":True,"qualified":False}),flush=True)
""").body
    proof_old = json.loads((OLD / "frozen-proof.json").read_text(encoding="utf-8"))
    binding = {**proof_old["binding"], "frozen": str(NEW)}
    replace(inner, "BINDING", binding)
    requirements = json.loads((OLD / "requirements.json").read_text(encoding="utf-8"))
    requirements["expected_step"] = "native-root-clock-early-failure-diagnostic"
    replace(outer, "STEP", requirements["expected_step"])
    main_outer = next(n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    update = next(
        n.value
        for n in main_outer.body
        if isinstance(n, ast.Expr)
        and isinstance(n.value, ast.Call)
        and ast.unparse(n.value.func) == "receipt.update"
    )
    for keyword in update.keywords:
        if keyword.arg == "qualified":
            keyword.value = ast.Constant(False)
        if keyword.arg == "state":
            keyword.value = ast.Constant("DIAGNOSTIC_CAPTURE_ONLY_NO_ACCEPTANCE")
    update.keywords += [
        ast.keyword(
            arg="diagnostic_reports",
            value=ast.parse(
                "[row for row in objects if type(row) is dict and row.get('status') == 'CLOCK_EARLY_FAILURE_DIAGNOSTIC']",
                mode="eval",
            ).body,
        ),
        ast.keyword(arg="diagnostic_only", value=ast.Constant(True)),
        ast.keyword(
            arg="diagnostic_captured",
            value=ast.parse(
                "bool(resources and len([row for row in objects if type(row) is dict and diagnostic_judge(row)]) == 1)",
                mode="eval",
            ).body,
        ),
    ]
    replace(outer, "BINDING", binding)
    inner_text = ast.unparse(ast.fix_missing_locations(inner)) + "\n"
    replace(outer, "CONTAINER_DRIVER", inner_text)
    outer_text = ast.unparse(ast.fix_missing_locations(outer)) + "\n"
    # All old helpers stay exact except the observation-only worker and receipt main.
    held = {}
    for label, a, b, allow in (
        ("inner", inner_old, inner, {"worker"}),
        ("outer", outer_old, outer, {"main"}),
    ):
        aa = {n.name: n for n in a.body if isinstance(n, ast.FunctionDef)}
        bb = {n.name: n for n in b.body if isinstance(n, ast.FunctionDef)}
        held[label] = [name for name in aa if name not in allow]
        assert all(dump(aa[name]) == dump(bb[name]) for name in held[label])

    def assigned(t, name):
        return next(
            n
            for n in next(
                n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == "main"
            ).body
            if isinstance(n, ast.Assign)
            and any(isinstance(a, ast.Name) and a.id == name for a in n.targets)
        )

    for name in ("resources", "passed", "driver", "proof_ok"):
        assert dump(assigned(outer_old, name)) == dump(assigned(outer, name))
    common = ast.parse((OLD / "frozen_inputs.py").read_text(encoding="utf-8"))

    class OutputLease(ast.NodeTransformer):
        def visit_Set(self, node):
            if "clock-relay18c-p" in ast.unparse(node) and "clock-relay18c-n" in ast.unparse(node):
                return ast.parse(
                    "{Path('C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-d').resolve()}", mode="eval"
                ).body
            return self.generic_visit(node)

    common = OutputLease().visit(common)
    destination = NEW / "bound"
    destination.mkdir()
    (destination / "runner.py").write_text(outer_text, encoding="utf-8", newline="\n")
    (destination / "container_driver.py").write_text(inner_text, encoding="utf-8", newline="\n")
    (destination / "frozen_inputs.py").write_text(
        ast.unparse(ast.fix_missing_locations(common)) + "\n", encoding="utf-8", newline="\n"
    )
    (destination / "requirements.json").write_text(
        json.dumps(requirements, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    module = json.loads((OLD / "module-AST-proof.json").read_text(encoding="utf-8"))
    module["diagnostic_only"] = True
    (destination / "module-AST-proof.json").write_text(
        json.dumps(module, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    frozen_proof = {
        **proof_old,
        "binding": binding,
        "runner_sha256": sha(destination / "runner.py"),
        "inner_sha256": sha(destination / "container_driver.py"),
        "inputs_sha256": sha(destination / "frozen_inputs.py"),
        "requirements_sha256": sha(destination / "requirements.json"),
        "module_AST_proof_sha256": sha(destination / "module-AST-proof.json"),
    }
    (destination / "frozen-proof.json").write_text(
        json.dumps(frozen_proof, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    envelope = next(
        n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": inner_text}
    exec(
        compile(ast.Module(body=[envelope], type_ignores=[]), "<pure-diagnostic-envelope>", "exec"),
        namespace,
    )
    margin = len(subprocess.list2cmdline([namespace["envelope"]()])) + 8000
    assert margin < 30000
    prepared = {
        "state": "PREPARED_CLOSED_EARLY_FAILURE_DIAGNOSTIC_NATIVE_UNRUN",
        "qualified": False,
        "native_executed": False,
        "phase_ready": False,
        "binding": binding,
        "execute_argv": [
            "C:/Python314/python.exe",
            "-I",
            "-B",
            str(destination / "runner.py"),
            "--label",
            "P6-CLOCK-ROOT-DIAG-18c-early",
        ],
        "command_margin": margin,
        "claim_sha256": sha(HERE / "CLAIM.json"),
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "source_unchanged": True,
        "preserve_actual_failure_nonzero": True,
    }
    (destination / "PREPARED.json").write_text(
        json.dumps(prepared, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    assert oldpins == {p.name: sha(p) for p in OLD.iterdir() if p.is_file()}
    assert (
        sha(first / "result.json")
        == "7cfb1012f92cb345a1f2b061d875f5ba03f8473b8a653812c4860924015b1165"
        and sha(first / "raw.log")
        == "4cb3d63ff065d2eb17c93bbb6ca1c4b96c3a9d149d206ef80ed72a0e9a5fef4f"
    )
    (HERE / "AST-whitelist-proof.json").write_text(
        json.dumps(
            {
                "helpers_AST_exact": held,
                "resource_passed_driver_proof_conjunction_AST_exact": True,
                "code_whitelist": sorted(codes),
                "frame_registry": frames,
                "four_paths_only": True,
                "no_f_locals_str_repr_trace_or_source_edits": True,
                "original_package_pins_held": oldpins,
                "envelope_margin": margin,
                "native_executed": False,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        json.dumps(
            {
                "PREPARED": str(destination / "PREPARED.json"),
                "sha256": sha(destination / "PREPARED.json"),
                "margin": margin,
                "native_executed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
