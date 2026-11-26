"""Pure metadata build: no old assembler import or generated-program execution."""

from __future__ import annotations
import ast
import base64
import copy
import hashlib
import importlib.util
import io
import json
import lzma
import shlex
import tokenize
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1")
NEW = Path(__file__).resolve().parent
OLD = BASE / "cleanup_bbf8_current15_once.py"
ANALYSIS = BASE / "STATIC-DOCSTRINGS-CAPACITY-ANALYSIS.json"
SAVED = BASE / "bbf8-original-contract-cleanup/native-program.py.txt"
RESOURCE = BASE / "bbf8-current15-repair-guard-r1/native_current_resources.py"
W = BASE / "bbf8-public-read/same-call-target-witness.json"
FACTS = BASE / "bbf8-public-read/public-facts.json"
RESOURCE_SHA = "41ee5ac86dd196d8f84f43f6bedbf5ed9c884e5df8232977ea6d77d9e6b7fe2a"
PINS = {
    OLD: "4818eb4e698148ed1cc4235e0f5062f43ea503427004d488629cca1fbfef8a44",
    ANALYSIS: "30600bb24426e78557ac65ede685a10f46a6145651b5a8421ea584cf97996d2b",
    SAVED: "800255e20a973ee266e6fab7c7337ecf457dfbdb9eebd13b6223a87875a80b60",
    RESOURCE: RESOURCE_SHA,
    W: "279bbe52520d1e814f6b4c9bd607e78466d9c2124853dd8b3548c76658914eb4",
    FACTS: "841408c529f1fd8948aa7ddc1cc35ad876028d73880f4fe0ab4aabb89290c4ea",
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(tree: ast.AST) -> str:
    return ast.dump(tree, include_attributes=False)


def save(name: str, value: object) -> None:
    path = NEW / name
    assert path.parent == NEW
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def assign(tree: ast.Module, name: str) -> ast.Assign:
    return next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.Assign)
            and any((isinstance(t, ast.Name) and t.id == name for t in n.targets))
        )
    )


def render(tree: ast.Module) -> bytes:
    raw = ast.unparse(ast.fix_missing_locations(tree))
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(raw).readline):
        if token.type == tokenize.STRING:
            value = ast.literal_eval(token.string)
            if isinstance(value, str) and len(value) > 512:
                delim = chr(39) * 3
                literal = delim + value.replace("\\", "\\\\").replace(delim, "\\'\\'\\'") + delim
                assert ast.literal_eval(literal) == value
                edits.append(
                    (
                        offsets[token.start[0] - 1] + token.start[1],
                        offsets[token.end[0] - 1] + token.end[1],
                        literal,
                    )
                )
    encoded = raw
    for left, right, literal in reversed(edits):
        encoded = encoded[:left] + literal + encoded[right:]
    assert dump(ast.parse(encoded)) == dump(ast.parse(raw))
    compile(encoded, "<STATIC-ONLY-NOT-EXECUTED>", "exec")
    return encoded.encode("utf-8")


def measure(program: bytes) -> dict[str, object]:
    compressed = lzma.compress(program, format=lzma.FORMAT_XZ, preset=6)
    encoded = base64.b85encode(compressed).decode("ascii")
    assert lzma.decompress(base64.b85decode(encoded)) == program
    wrapper = "import base64,lzma;exec(lzma.decompress(base64.b85decode(" + repr(encoded) + ")))"
    argv = ("exec", "/usr/local/bin/python3.14", "-I", "-S", "-B", "-c", wrapper)
    command = shlex.join(argv)
    assert shlex.split(command) == list(argv)
    return {
        "program_bytes": len(program),
        "program_sha256": sha(program),
        "xz_bytes": len(compressed),
        "command_chars": len(command),
        "fits_strict_lt32000": len(command) < 32000,
    }


def compose(tree: ast.Module, sources: dict[str, str], witness: object) -> bytes:
    working = copy.deepcopy(tree)
    assign(working, "SOURCES").value = ast.parse(repr(sources), mode="eval").body
    assign(working, "witness").value = ast.parse(
        "json.loads(" + repr(json.dumps(witness, sort_keys=True, separators=(",", ":"))) + ")",
        mode="eval",
    ).body
    return render(working)


def main() -> None:
    for path, expected in PINS.items():
        assert sha(path.read_bytes()) == expected, str(path)
    spec = importlib.util.spec_from_file_location(
        "pure_metadata_doc_helper", NEW / "documentation_minify.py"
    )
    assert spec is not None and spec.loader is not None
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    old_text = OLD.read_text(encoding="utf-8")
    old_ast = ast.parse(old_text)
    minifier = copy.deepcopy(
        next(
            (
                n
                for n in ast.parse((NEW / "documentation_minify.py").read_bytes()).body
                if isinstance(n, ast.FunctionDef) and n.name == "transform"
            )
        )
    )
    minifier.name = "minify_documentation"
    added = ast.parse(
        "documentation_proof = {}\nfor helper_name, helper_source in sources.items():\n sources[helper_name], documentation_proof[helper_name] = minify_documentation(helper_source)\nwrite(NEW_WRITE_BASE / 'DOCUMENTATION-TRANSFORM-AT-ASSEMBLY.json', documentation_proof)\n"
    ).body
    text = old_text.replace(
        "A=Path(__file__).resolve().parent",
        "READONLY_BASE=Path("
        + repr(str(BASE))
        + ");NEW_WRITE_BASE=Path(__file__).resolve().parent;A=READONLY_BASE",
    )
    text = text.replace(
        "OUT=A/'bbf8-current15-cleanup'", "OUT=NEW_WRITE_BASE/'prospective-r1-output'"
    )
    text = text.replace(
        "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-CURRENT15-20261126",
        "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-GUARD-R1-20261126",
    )
    text = text.replace(
        "bbf8-current15-repair/native_current_resources.py",
        "bbf8-current15-repair-guard-r1/native_current_resources.py",
    ).replace("7b2b51eaa4166c1e606ba26dabc1962fc3547c31226614538601c730910b4fd9", RESOURCE_SHA)
    text = text.replace("A/'CASEBBF8", "NEW_WRITE_BASE/'CASEBBF8")
    text = text.replace(
        "def load(p,n):",
        "from typing import Any\n" + ast.unparse(minifier) + "\n\ndef load(p,n):",
        1,
    )
    needle = "sources_node.value=ast.parse(repr(sources),mode='eval').body"
    pos = text.rfind(needle)
    assert pos >= 0
    text = text[:pos] + ast.unparse(ast.Module(body=added, type_ignores=[])) + "\n" + text[pos:]
    variant = ast.parse(text)
    inverse = copy.deepcopy(variant)
    keep = []
    for node in inverse.body:
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            continue
        if isinstance(node, ast.FunctionDef) and node.name == "minify_documentation":
            continue
        if isinstance(node, ast.Assign) and any(
            (
                isinstance(t, ast.Name)
                and t.id in {"READONLY_BASE", "NEW_WRITE_BASE", "documentation_proof"}
                for t in node.targets
            )
        ):
            continue
        if (
            isinstance(node, ast.For)
            and isinstance(node.target, ast.Tuple)
            and any((isinstance(x, ast.Name) and x.id == "helper_name" for x in node.target.elts))
        ):
            continue
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and (node.value.func.id == "write")
            and any(
                (
                    isinstance(x, ast.Constant)
                    and x.value == "DOCUMENTATION-TRANSFORM-AT-ASSEMBLY.json"
                    for x in ast.walk(node)
                )
            )
        ):
            continue
        keep.append(node)
    inverse.body = keep
    for inverse_node in ast.walk(inverse):
        if (
            isinstance(inverse_node, ast.Assign)
            and len(inverse_node.targets) == 1
            and isinstance(inverse_node.targets[0], ast.Name)
        ):
            if inverse_node.targets[0].id == "A":
                inverse_node.value = ast.parse("Path(__file__).resolve().parent", mode="eval").body
            elif inverse_node.targets[0].id == "OUT":
                inverse_node.value = ast.parse("A/'bbf8-current15-cleanup'", mode="eval").body
        if isinstance(inverse_node, ast.Name) and inverse_node.id == "NEW_WRITE_BASE":
            inverse_node.id = "A"
        if isinstance(inverse_node, ast.Constant):
            if inverse_node.value == "bbf8-current15-repair-guard-r1/native_current_resources.py":
                inverse_node.value = "bbf8-current15-repair/native_current_resources.py"
            elif inverse_node.value == RESOURCE_SHA:
                inverse_node.value = (
                    "7b2b51eaa4166c1e606ba26dabc1962fc3547c31226614538601c730910b4fd9"
                )
            elif inverse_node.value == "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-GUARD-R1-20261126":
                inverse_node.value = "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-CURRENT15-20261126"
    assert dump(inverse) == dump(old_ast)
    candidate = NEW / "cleanup_bbf8_current15_guard_r1_candidate.py"
    candidate.write_text(ast.unparse(ast.fix_missing_locations(variant)) + "\n", encoding="utf-8")
    compile(candidate.read_bytes(), str(candidate), "exec")
    tree = ast.parse(SAVED.read_bytes())
    saved_sources = ast.literal_eval(assign(tree, "SOURCES").value)
    source_7b = dict(saved_sources)
    source_7b["resources"] = ast.unparse(
        ast.parse((BASE / "bbf8-current15-repair/native_current_resources.py").read_bytes())
    )
    historical = json.loads(W.read_bytes())
    analysis = json.loads(ANALYSIS.read_bytes())
    for name, witness in [("template", None), ("historical_W", historical)]:
        measured = measure(compose(tree, source_7b, witness))
        for key in ["program_sha256", "command_chars", "xz_bytes"]:
            assert measured[key] == analysis["baseline"][name][key], (name, key)
    sources = dict(saved_sources)
    sources["resources"] = ast.unparse(ast.parse(RESOURCE.read_bytes()))
    docs = {}
    before = dict(sources)
    for key, source in list(sources.items()):
        sources[key], docs[key] = helper.transform(source)
    assert set(sources) == {
        "probe",
        "core",
        "namespace",
        "coordinator",
        "geometry",
        "resources",
        "runner",
    }
    metrics = {
        name: measure(compose(tree, sources, witness))
        for name, witness in [("template", None), ("historical_W", historical)]
    }
    assert all((row["fits_strict_lt32000"] for row in metrics.values()))
    expected_value = assign(tree, "expected").value
    assert isinstance(expected_value, ast.Call)
    context = json.loads(ast.literal_eval(expected_value.args[0]))
    assert (
        context["source_head"] == "02c0f397e9075ca959c5da71d3ee2c9a992db608"
        and context["ino"] == 23074460
    )
    assert (
        context["public_records"]["owner"]["public"]["pid"] == 7343
        and context["public_records"]["owner"]["public"]["leader_start"] == 38003325
    )
    assert context["public_records"]["data_before"]["public"]["entry_count"] == 4
    for variant_node in ast.walk(variant):
        if (
            isinstance(variant_node, ast.Call)
            and isinstance(variant_node.func, ast.Name)
            and (variant_node.func.id == "write")
            and variant_node.args
        ):
            assert not any(
                (
                    isinstance(n, ast.BinOp) and isinstance(n.left, ast.Name) and (n.left.id == "A")
                    for n in ast.walk(variant_node.args[0])
                )
            )
    save("DOCUMENTATION-PROOF.json", docs)
    save(
        "STATIC-BUILD.json",
        {
            "status": "STATIC_ONLY_NO_EFFECT_AUTHORITY",
            "variant": str(candidate),
            "variant_sha256": sha(candidate.read_bytes()),
            "input_pins": {str(p): v for p, v in PINS.items()},
            "metrics": metrics,
            "removed_documentation": sum((len(d["removed"]) for d in docs.values())),
            "retained_documentation": {
                k: v["preserved"] for k, v in docs.items() if v["preserved"]
            },
            "whole_host_AST_inverse_exact": True,
            "all_helper_AST_inverse_after_docs_only": True,
            "original_serializer_baseline_hashes_reproduced": True,
            "old_six_helpers_unchanged_except_documentation": {
                k: sha(v.encode()) for k, v in saved_sources.items() if k != "resources"
            },
            "source_serialized_before": {k: sha(v.encode()) for k, v in before.items()},
            "source_serialized_after": {k: sha(v.encode()) for k, v in sources.items()},
            "SOURCE": "C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P6-CORE-PORTAL-02C0-TEST-20261126",
            "Tool": "53273bd3d0af12ccabe84f97cc61ba5d7d422948",
            "original_case_facts_context_unchanged": True,
            "original_codec_and_strict_32000_guard_unchanged": True,
            "future_actual_fresh_W_bound_mandatory": True,
            "old_host_import_or_execution": False,
            "bound_tool_called": False,
            "generated_program_execution": False,
            "network_router_target_process_or_resource_actions": False,
            "all_new_output_paths": str(NEW),
        },
    )
    print(
        json.dumps(
            {
                "variant": str(candidate),
                "variant_sha256": sha(candidate.read_bytes()),
                "metrics": metrics,
                "removed_documentation": sum((len(d["removed"]) for d in docs.values())),
            }
        )
    )


if __name__ == "__main__":
    main()
