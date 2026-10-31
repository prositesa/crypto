"""Cache-only exact D1 copy plus one fixed lstat path; never native/Docker."""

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
OLD = Path("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-d/bound")
NEW = Path("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-d2")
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


def paths_only(tree):
    nodes = [
        n
        for n in tree.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "DIAG_PATHS" for t in n.targets)
    ]
    assert len(nodes) == 1
    before = ast.literal_eval(nodes[0].value)
    assert before == ("/usr/local/lib", "/run", "/usr/local/lib/trader-vps", "/run/brain")
    nodes[0].value = ast.parse(repr((*before, "/run/brain/calls")), mode="eval").body


def main():
    assert (
        sha(HERE / "CLAIM.json")
        == "a0cb3d7756842706dc94687fd59f095d4d7f3b4ea24ca6986d7a367e5739fddb"
    )
    original = OLD / "P6-CLOCK-ROOT-DIAG-18c-early"
    assert (
        sha(original / "result.json")
        == "d8a8c13b2989815709196e4fa88f4c609d3f6ef709e1579acbb26e9eb1d77234"
    )
    assert (
        sha(original / "raw.log")
        == "8061ee3e5cff5c869c68397b9f2d64f5e356cab76748f7d37e36aa54bf68b489"
    )
    oldpins = {p.name: sha(p) for p in OLD.iterdir() if p.is_file()}
    frozen = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-clock-relay1")
    raw = (frozen / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    assert (
        manifest["head"] == "18c626f10464b4ae83a642239598b9bf2eff711a"
        and manifest["file_count"] == 2031
        and manifest["all_git_blobs_match"] is True
    )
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
    inner_old = ast.parse((OLD / "container_driver.py").read_text(encoding="utf-8"))
    inner = copy.deepcopy(inner_old)
    outer_old = ast.parse((OLD / "runner.py").read_text(encoding="utf-8"))
    outer = copy.deepcopy(outer_old)
    paths_only(inner)
    paths_only(outer)
    oldproof = json.loads((OLD / "frozen-proof.json").read_text(encoding="utf-8"))
    binding = {**oldproof["binding"], "frozen": str(NEW)}
    replace(inner, "BINDING", binding)
    replace(outer, "BINDING", binding)
    requirements = json.loads((OLD / "requirements.json").read_text(encoding="utf-8"))
    requirements["expected_step"] = "native-root-clock-calls-path-diagnostic"
    replace(outer, "STEP", requirements["expected_step"])
    innertext = ast.unparse(ast.fix_missing_locations(inner)) + "\n"
    replace(outer, "CONTAINER_DRIVER", innertext)
    outertext = ast.unparse(ast.fix_missing_locations(outer)) + "\n"
    held = {}
    for label, a, b in (("inner", inner_old, inner), ("outer", outer_old, outer)):
        aa = {n.name: n for n in a.body if isinstance(n, ast.FunctionDef)}
        bb = {n.name: n for n in b.body if isinstance(n, ast.FunctionDef)}
        assert aa.keys() == bb.keys() and all(dump(aa[name]) == dump(bb[name]) for name in aa)
        held[label] = list(aa)
    commonold = ast.parse((OLD / "frozen_inputs.py").read_text(encoding="utf-8"))
    common = copy.deepcopy(commonold)

    class ExactOrigin(ast.NodeTransformer):
        def visit_Constant(self, node):
            if node.value == "C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-d":
                return ast.copy_location(
                    ast.Constant("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-d2"), node
                )
            return node

    common = ExactOrigin().visit(common)
    destination = NEW / "bound"
    destination.mkdir()
    for name, text in (
        ("runner.py", outertext),
        ("container_driver.py", innertext),
        ("frozen_inputs.py", ast.unparse(ast.fix_missing_locations(common)) + "\n"),
    ):
        compile(text, name, "exec")
        (destination / name).write_text(text, encoding="utf-8", newline="\n")
    (destination / "requirements.json").write_text(
        json.dumps(requirements, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    shutil.copyfile(OLD / "module-AST-proof.json", destination / "module-AST-proof.json")
    proof = {
        **oldproof,
        "binding": binding,
        "runner_sha256": sha(destination / "runner.py"),
        "inner_sha256": sha(destination / "container_driver.py"),
        "inputs_sha256": sha(destination / "frozen_inputs.py"),
        "requirements_sha256": sha(destination / "requirements.json"),
        "module_AST_proof_sha256": sha(destination / "module-AST-proof.json"),
    }
    (destination / "frozen-proof.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    helper = ast.parse((HERE.parent / "diagnostic.py").read_text(encoding="utf-8"))
    nodes = [
        n
        for n in helper.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "DIAG_PATHS" for t in n.targets)
    ]
    assert len(nodes) == 1
    nodes[0].value = ast.parse(
        repr(
            (
                "/usr/local/lib",
                "/run",
                "/usr/local/lib/trader-vps",
                "/run/brain",
                "/run/brain/calls",
            )
        ),
        mode="eval",
    ).body
    (HERE / "diagnostic.py").write_text(
        ast.unparse(ast.fix_missing_locations(helper)) + "\n", encoding="utf-8", newline="\n"
    )
    envelope = next(
        n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": innertext}
    exec(
        compile(ast.Module(body=[envelope], type_ignores=[]), "<pure-D2-envelope>", "exec"),
        namespace,
    )
    margin = len(subprocess.list2cmdline([namespace["envelope"]()])) + 8000
    assert margin < 30000
    prepared = {
        "state": "PREPARED_CLOSED_FIFTH_CALLS_PATH_DIAGNOSTIC_NATIVE_UNRUN",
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
            "P6-CLOCK-ROOT-DIAG2-18c-calls",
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
    rootproof = {
        "all_D1_outer_inner_function_AST_exact": held,
        "only_runtime_delta": "DIAG_PATHS appends exactly /run/brain/calls; same dynamic typed count schema. All77codes/208ranges/4chain/8frames/64scan held.",
        "metadata_delta": "Exact named d2 cache origin/step/binding only",
        "no_source_Gate_native_Docker_Git": True,
        "old_D1_artifacts_held": oldpins,
        "envelope_margin": margin,
    }
    (HERE / "AST-D1-copy-proof.json").write_text(
        json.dumps(rootproof, indent=2) + "\n", encoding="utf-8", newline="\n"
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
