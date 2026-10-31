"""Cache-only exact D2 diagnostic rebind. Never source/native/Gate/Docker."""

import ast
import base64
import copy
import hashlib
import importlib.util
import json
import shutil
import stat
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache")
OLD = CACHE / "clock-ir23-d/bound"
NEW = CACHE / "clock-ir23-d2"
FROZEN = CACHE / "p6-clock-ir23"
HEAD = "c0758016577324c92c0ec52c7227e5e2f858bf7f"
ARCHIVE = "c7e6759943ae6a4f9d5a8b7e8147a84a0afac1c0619c2e6a6d65fe8e875abd01"
CLAIM = "f376758393a5d0f94c69f30f9736e6cc393241e2ad7b4587ef27c43285428f71"
TEST = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
KERNEL = "deploy/router/supervisor.py"
HELPER = "deploy/router/brain_spawn_helper.py"
STEP = "native-root-clock-ir23-packet-predicate-diagnostic"
LABEL = "P6-CLOCK-ROOT-IR23-packet-predicate-diagnostic"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def assignment(tree, name):
    nodes = [
        n
        for n in tree.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)
    ]
    assert len(nodes) == 1, name
    return nodes[0]


def replace(tree, name, value):
    assignment(tree, name).value = ast.parse(repr(value), mode="eval").body


def functions(tree):
    return [
        dump(n) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def inventory(source):
    codes = set()
    frames = {}
    for relative in (TEST, KERNEL):
        tree = ast.parse((source / relative).read_text(encoding="utf-8"))
        frames["/work/" + relative] = [
            (n.name, min([n.lineno, *[d.lineno for d in n.decorator_list]]), n.end_lineno)
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if relative == TEST:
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
    return codes, frames


def extend_packet(tree, *, worker):
    """Exact claimed capture call and closed judge integration only."""
    helper = ast.parse((HERE / "packet_helper.py").read_text(encoding="utf-8"))
    added_imports = []
    existing = {dump(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))}
    additions = []
    for node in helper.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            if dump(node) not in existing:
                tree.body.insert(2, copy.deepcopy(node))
                added_imports.append(dump(node))
                existing.add(dump(node))
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.FunctionDef)):
            additions.append(copy.deepcopy(node))
    tree.body[-1:-1] = additions
    judge = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "diagnostic_judge"
    )
    keysets = [
        n
        for n in ast.walk(judge)
        if isinstance(n, ast.Set)
        and any(isinstance(x, ast.Constant) and x.value == "paths_before" for x in n.elts)
    ]
    assert len(keysets) == 1
    keysets[0].elts.append(ast.Constant("packet_predicates"))
    body = next(n for n in judge.body if isinstance(n, ast.Try)).body
    assert isinstance(body[-1], ast.Return) and body[-1].value.value is True
    body.insert(
        -1,
        ast.parse(
            'if not packet_predicate_judge(row["packet_predicates"]):\n    return False'
        ).body[0],
    )
    if worker:
        function = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "worker"
        )
        packets = [
            n
            for n in ast.walk(function)
            if isinstance(n, ast.Dict)
            and any(
                isinstance(x, ast.Constant) and x.value == "CLOCK_EARLY_FAILURE_DIAGNOSTIC"
                for x in n.values
            )
        ]
        assert len(packets) == 1
        packets[0].keys.append(ast.Constant("packet_predicates"))
        packets[0].values.append(ast.parse("packet_predicates(error, namespace)", mode="eval").body)
    return added_imports, {dump(n) for n in additions}


def restore_packet(tree, added_imports, additions, *, worker):
    tree.body = [n for n in tree.body if dump(n) not in additions and dump(n) not in added_imports]
    judge = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "diagnostic_judge"
    )
    for node in ast.walk(judge):
        if isinstance(node, ast.Set):
            node.elts = [
                x
                for x in node.elts
                if not (isinstance(x, ast.Constant) and x.value == "packet_predicates")
            ]
    body = next(n for n in judge.body if isinstance(n, ast.Try)).body
    expected = ast.parse(
        'if not packet_predicate_judge(row["packet_predicates"]):\n    return False'
    ).body[0]
    assert sum(dump(n) == dump(expected) for n in body) == 1
    body[:] = [n for n in body if dump(n) != dump(expected)]
    if worker:
        function = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "worker"
        )
        packets = [
            n
            for n in ast.walk(function)
            if isinstance(n, ast.Dict)
            and any(
                isinstance(x, ast.Constant) and x.value == "CLOCK_EARLY_FAILURE_DIAGNOSTIC"
                for x in n.values
            )
        ]
        assert len(packets) == 1
        packet = packets[0]
        index = [
            i
            for i, key in enumerate(packet.keys)
            if isinstance(key, ast.Constant) and key.value == "packet_predicates"
        ]
        assert len(index) == 1
        assert dump(packet.values[index[0]]) == dump(
            ast.parse("packet_predicates(error, namespace)", mode="eval").body
        )
        del packet.keys[index[0]]
        del packet.values[index[0]]
    return tree


def main():
    assert sys.dont_write_bytecode
    assert sha(HERE / "CLAIM.json") == CLAIM
    assert not NEW.exists()
    oldpins = {p.name: sha(p) for p in OLD.iterdir() if p.is_file()}
    raw = (FROZEN / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    assert (
        manifest["head"] == HEAD
        and manifest["file_count"] == 2031
        and manifest["all_git_blobs_match"] is True
    )
    assert sha(FROZEN / "frozen.zip") == manifest["archive_sha256"] == ARCHIVE
    frozenpins = {n: sha(FROZEN / n) for n in ("manifest.json", "frozen.zip")}
    original = CACHE / "clock-ir23-d/bound/P6-CLOCK-ROOT-IR23-post-ready-diagnostic"
    redpins = {
        "result.json": "ae69622dd092f4b8106fcfa197803ffebceff85b78861e6c3349f848018549ba",
        "raw.log": "9c96ae05b69951f5250e318d33254124ef8ccb2185e0466be0f0dc072a34b96b",
    }
    assert {n: sha(original / n) for n in redpins} == redpins
    files = manifest["files"]
    assert files[TEST] == "e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e"
    assert files[HELPER] == "4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096"
    NEW.mkdir()
    source = NEW / "source"
    source.mkdir()
    with zipfile.ZipFile(FROZEN / "frozen.zip") as archive:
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
    shutil.copyfile(FROZEN / "frozen.zip", NEW / "frozen.zip")
    codes, frames = inventory(source)
    oldcodes, oldframes = inventory(OLD.parent / "source")
    assert codes == oldcodes and frames == oldframes
    assert len(codes) == 77 and sum(map(len, frames.values())) == 208
    inner_old = ast.parse((OLD / "container_driver.py").read_text(encoding="utf-8"))
    outer_old = ast.parse((OLD / "runner.py").read_text(encoding="utf-8"))
    assert ast.literal_eval(assignment(inner_old, "DIAG_CODES").value) == codes
    assert ast.literal_eval(assignment(inner_old, "DIAG_FRAMES").value) == frames
    oldproof = json.loads((OLD / "frozen-proof.json").read_text(encoding="utf-8"))
    binding = copy.deepcopy(oldproof["binding"])
    binding.update(
        frozen=str(NEW),
        head=HEAD,
        archive_sha256=ARCHIVE,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
    )
    binding["critical_pins"] = {name: files[name] for name in binding["critical_pins"]}
    binding["stage_hashes"]["/usr/local/lib/trader-vps/brain_spawn_helper.py"] = files[HELPER]
    requirements = json.loads((OLD / "requirements.json").read_text(encoding="utf-8"))
    requirements.update(expected_step=STEP, expected_head=HEAD, expected_archive_sha256=ARCHIVE)
    requirements["expected_critical_pins"] = binding["critical_pins"]
    requirements["stage_hashes"] = binding["stage_hashes"]
    assert (
        sha(Path(requirements["inspector_path"]))
        == requirements["inspector_sha256"]
        == "71c73a4e42111520269089d9447c4031f442bb5fa1c241d6d6374607a7c9ebf6"
    )
    inner = copy.deepcopy(inner_old)
    outer = copy.deepcopy(outer_old)
    replace(inner, "BINDING", binding)
    replace(outer, "BINDING", binding)
    replace(outer, "STEP", STEP)
    inner_add = extend_packet(inner, worker=True)
    outer_add = extend_packet(outer, worker=False)
    innertext = ast.unparse(ast.fix_missing_locations(inner)) + "\n"
    replace(outer, "CONTAINER_DRIVER", innertext)
    outertext = ast.unparse(ast.fix_missing_locations(outer)) + "\n"
    held = {}
    for label, old, new, globals_ in (
        ("inner", inner_old, inner, ("BINDING",)),
        ("outer", outer_old, outer, ("BINDING", "STEP", "CONTAINER_DRIVER")),
    ):
        normalized = restore_packet(
            copy.deepcopy(new),
            *(inner_add if label == "inner" else outer_add),
            worker=label == "inner",
        )
        assert functions(old) == functions(normalized)
        for name in globals_:
            assignment(normalized, name).value = copy.deepcopy(assignment(old, name).value)
        assert dump(normalized) == dump(old)
        held[label] = {
            n.name: hashlib.sha256(dump(n).encode()).hexdigest()
            for n in old.body
            if isinstance(n, ast.FunctionDef)
        }
    commonold = ast.parse((OLD / "frozen_inputs.py").read_text(encoding="utf-8"))
    replacements = {
        "C:/Users/NSDAA/CRYPTO/.cache/clock-ir23-d": NEW.as_posix(),
        oldproof["binding"]["head"]: HEAD,
    }

    class ExactBindings(ast.NodeTransformer):
        def visit_Constant(self, node):
            if type(node.value) is str and node.value in replacements:
                return ast.copy_location(ast.Constant(replacements[node.value]), node)
            return node

    common = ExactBindings().visit(copy.deepcopy(commonold))
    inverse = {b: a for a, b in replacements.items()}

    class RestoreBindings(ast.NodeTransformer):
        def visit_Constant(self, node):
            if type(node.value) is str and node.value in inverse:
                return ast.copy_location(ast.Constant(inverse[node.value]), node)
            return node

    assert dump(RestoreBindings().visit(copy.deepcopy(common))) == dump(commonold)
    destination = NEW / "bound"
    destination.mkdir()
    for name, text in (
        ("runner.py", outertext),
        ("container_driver.py", innertext),
        ("frozen_inputs.py", ast.unparse(ast.fix_missing_locations(common)) + "\n"),
    ):
        compile(text, name, "exec")
        (destination / name).write_bytes(text.encode("utf-8"))
    write_json(destination / "requirements.json", requirements)
    moduleproof = json.loads((OLD / "module-AST-proof.json").read_text(encoding="utf-8"))
    moduleproof["critical_pins"] = binding["critical_pins"]
    write_json(destination / "module-AST-proof.json", moduleproof)
    write_json(HERE / "binding-request.json", binding)
    proof = {
        **oldproof,
        "binding": binding,
        "binding_request_sha256": sha(HERE / "binding-request.json"),
        "runner_sha256": sha(destination / "runner.py"),
        "inner_sha256": sha(destination / "container_driver.py"),
        "inputs_sha256": sha(destination / "frozen_inputs.py"),
        "requirements_sha256": sha(destination / "requirements.json"),
        "module_AST_proof_sha256": sha(destination / "module-AST-proof.json"),
    }
    write_json(destination / "frozen-proof.json", proof)
    spec = importlib.util.spec_from_file_location(
        "closed_ir23_frozen_inputs", destination / "frozen_inputs.py"
    )
    assert spec is not None and spec.loader is not None
    inputs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inputs)
    checked, pins, measured = inputs.validate(NEW, binding, requirements)
    assert (
        checked == manifest
        and pins == binding["critical_pins"]
        and measured == binding["native_ast"]
    )
    envelope = next(
        n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": innertext}
    exec(
        compile(ast.Module(body=[envelope], type_ignores=[]), "<pure-rebound-envelope>", "exec"),
        namespace,
    )
    margin = len(subprocess.list2cmdline([namespace["envelope"]()])) + 8000
    assert margin < 30000
    prepared = {
        "state": "PREPARED_STRICT_V5_PACKET_PREDICATE_DIAGNOSTIC_NATIVE_UNRUN",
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
            LABEL,
        ],
        "command_margin": margin,
        "claim_sha256": CLAIM,
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "source_unchanged": True,
        "preserve_actual_failure_nonzero": True,
    }
    write_json(destination / "PREPARED.json", prepared)
    assert oldpins == {p.name: sha(p) for p in OLD.iterdir() if p.is_file()}
    assert frozenpins == {n: sha(FROZEN / n) for n in frozenpins}
    assert redpins == {n: sha(original / n) for n in redpins}
    write_json(
        HERE / "AST-D2-rebind-proof.json",
        {
            "all_other_runner_driver_functions_AST_exact": held,
            "changed_old_functions": {
                "inner": ["worker", "diagnostic_judge"],
                "outer": ["diagnostic_judge"],
            },
            "new_functions": ["packet_predicates", "packet_predicate_judge"],
            "exact_delta": "worker adds only packet_predicates(error, namespace) field. diagnostic_judge adds only closed key and packet_predicate_judge guard. Added only helper imports/constants/functions. Removing these exact nodes restores full prior module AST.",
            "remote_EOF206_unobserved": True,
            "whole_runner_driver_AST_exact_after_claimed_packet_capture_judge_and_binding_normalization": True,
            "frozen_inputs_whole_AST_exact_after_exact_origin_and_head_normalization": True,
            "unchanged_resource_passed_driver_proof_conjunctions": True,
            "before_codes": sorted(oldcodes),
            "current_codes": sorted(codes),
            "before_frames": oldframes,
            "current_frames": frames,
            "whitelist_expansion": False,
            "reason_codes": 77,
            "function_ranges": 208,
            "fixed_paths": ast.literal_eval(assignment(inner, "DIAG_PATHS").value),
            "context4_frame8_scan64_held": True,
            "original_D2_artifacts_held": oldpins,
            "original_red_held": redpins,
            "frozen_inputs_held": frozenpins,
            "margin": margin,
            "native_executed": False,
        },
    )
    write_json(
        HERE / "DATA-export-proof.json",
        {
            "pure_ZIP_2031_source_checked_by_unchanged_validator": True,
            "same_actual_archive_and_manifest_before_after": True,
            "all_native_literal_selectors_and_reserved_request_checked": True,
            "same_D2_diagnostic_DATA_proofs_reused_no_logic_change": True,
            "codes": 77,
            "ranges": 208,
            "paths": 5,
            "no_source_test_Gate_import_native_Docker_Git": True,
            "resource_inspector_sha256": requirements["inspector_sha256"],
            "qualified": False,
        },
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
