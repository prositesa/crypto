from __future__ import annotations
import ast, base64, copy, hashlib, importlib.util, io, json, lzma, shlex, tokenize
from pathlib import Path
from typing import Any


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(tree: ast.AST) -> str:
    return ast.dump(tree, include_attributes=False)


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


def assign(tree: ast.Module, name: str) -> ast.Assign:
    return next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.Assign)
            and any((isinstance(t, ast.Name) and t.id == name for t in n.targets))
        )
    )


BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1")
NEW = Path(__file__).resolve().parent
OLD_HOST = BASE / "bbf8-current15-static-guard-r1/cleanup_bbf8_current15_guard_r1_candidate.py"
OLD_PROGRAM = BASE / "bbf8-current15-static-guard-r1/prospective-r1-output/native-program.py.txt"
RESOURCE = BASE / "bbf8-partial-public-resource-r2/native_current_resources.py"
RUNNER = NEW / "native_run_partial.py"
FACTS = BASE / "bbf8-after-prefix-deadline-read-r1/observation/public-facts.json"
HISTORICAL_W = FACTS.parent / "same-call-target-witness.json"
RESOURCE_SHA = "091f873b04db47be02f0ba252a4f4bc3bb6f674f6ac777f3d3a5d255fce4de73"
RUNNER_SHA = "86da7dad96e66171f443b806cf6b502c055c509b1da45daae8552837e0d108cd"
FACTS_SHA = "7505e1c3aa69342c8fd05d89dbcf68e8be7b193e10c929a1a4204f403727380d"


def save(name: str, value: object) -> None:
    path = NEW / name
    assert path.parent == NEW
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def expected_projection(facts: dict[str, Any]) -> dict[str, Any]:
    expected = copy.deepcopy(facts)
    context = expected["same_call_target_verifier"]
    assert context["before"] == context["after"]
    assert expected["observer_ancestry_before"] == expected["observer_ancestry_after"]
    rows = [r["process"] for r in context["after"] if r["state"] == "OBSERVED"]
    for item in expected["observer_ancestry_before"]["processes"]:
        row = {key: item[key] for key in ("pid", "ppid", "pgid", "session", "start_ticks")}
        row.update(uid=item["credentials"]["Uid"], gid=item["credentials"]["Gid"])
        rows.append(row)
    rows = list(
        {
            json.dumps(row, sort_keys=True): row for row in rows if row["start_ticks"] >= 38003325
        }.values()
    )
    expected["verified_owned_readonly_invocation"] = {
        "purpose": expected["purpose"],
        "effects": False,
        "source_head": expected["source_head"],
        "tool_head": "53273bd3d0af12ccabe84f97cc61ba5d7d422948",
        "boot_id": expected["native_boot_id"],
        "namespaces": expected["native_namespaces"],
        "ancestry": rows,
    }
    return expected


def birth_records(expected: dict[str, Any]) -> dict[str, Any]:
    return {
        record["public"]["path"]: record["public"]["identity"]
        for name, record in expected["public_records"].items()
        if name.startswith(("native-default-prefix-", "trade-portal-prefix-"))
    }


def main() -> None:
    pins = {
        OLD_HOST: "064ca00d571047dceb45efec5e9ed94de0bc58a749d6d7f2d943a565af8f058e",
        OLD_PROGRAM: "1501c5dd26965ac87fa1b5b0e223d0ea7815a7f962dd515fca838b8240407c38",
        RESOURCE: RESOURCE_SHA,
        RUNNER: RUNNER_SHA,
        FACTS: FACTS_SHA,
        NEW
        / "documentation_minify.py": "9a6c1f8c1afc891424a5288644d69dc5c50f049003ffcea40411bcd776186498",
    }
    for path, expected_sha in pins.items():
        assert sha(path.read_bytes()) == expected_sha, str(path)
    old_text = OLD_HOST.read_text(encoding="utf-8")
    old_host_tree = ast.parse(old_text)
    text = old_text.replace("prospective-r1-output", "prospective-r2-output").replace(
        "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-GUARD-R1-20261126",
        "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-PUBLIC-R2-20261126",
    )
    text = text.replace(
        "bbf8-current15-repair-guard-r1/native_current_resources.py",
        "bbf8-partial-public-resource-r2/native_current_resources.py",
    ).replace("41ee5ac86dd196d8f84f43f6bedbf5ed9c884e5df8232977ea6d77d9e6b7fe2a", RESOURCE_SHA)
    text = text.replace(
        "bbf8-public-read/public-facts.json",
        "bbf8-after-prefix-deadline-read-r1/observation/public-facts.json",
    ).replace("841408c529f1fd8948aa7ddc1cc35ad876028d73880f4fe0ab4aabb89290c4ea", FACTS_SHA)
    host_tree = ast.parse(text)
    insertion = ast.parse(
        "runner_path = NEW_WRITE_BASE / 'native_run_partial.py'\nrunner_raw = runner_path.read_bytes()\nassert hashlib.sha256(runner_raw).hexdigest() == "
        + repr(RUNNER_SHA)
        + "\nsources['runner'] = ast.unparse(ast.parse(runner_raw))\n"
    ).body
    position = next(
        i
        for i, n in enumerate(host_tree.body)
        if isinstance(n, ast.Assign)
        and any(isinstance(x, ast.Name) and x.id == "documentation_proof" for x in n.targets)
    )
    host_tree.body[position:position] = insertion
    public_progress_added = []
    for n in ast.walk(host_tree):
        if isinstance(n, ast.Set) and {
            "preflight",
            "retire_present",
            "restore_data",
            "verify_final",
        }.issubset({x.value for x in n.elts if isinstance(x, ast.Constant)}):
            n.elts.append(ast.Constant("public_progress"))
            public_progress_added.append(n)
    assert len(public_progress_added) == 1
    inverse = copy.deepcopy(host_tree)
    inverse.body = [n for n in inverse.body if dump(n) not in {dump(x) for x in insertion}]
    for n in ast.walk(inverse):
        if isinstance(n, ast.Set) and any(
            isinstance(x, ast.Constant) and x.value == "public_progress" for x in n.elts
        ):
            n.elts = [
                x
                for x in n.elts
                if not (isinstance(x, ast.Constant) and x.value == "public_progress")
            ]
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            n.value = (
                n.value.replace("prospective-r2-output", "prospective-r1-output")
                .replace(
                    "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-PUBLIC-R2-20261126",
                    "DISPOSE-P6-CORE-PORTAL-02C0-BBF8-GUARD-R1-20261126",
                )
                .replace(
                    "bbf8-partial-public-resource-r2/native_current_resources.py",
                    "bbf8-current15-repair-guard-r1/native_current_resources.py",
                )
                .replace(
                    RESOURCE_SHA, "41ee5ac86dd196d8f84f43f6bedbf5ed9c884e5df8232977ea6d77d9e6b7fe2a"
                )
                .replace(
                    "bbf8-after-prefix-deadline-read-r1/observation/public-facts.json",
                    "bbf8-public-read/public-facts.json",
                )
                .replace(
                    FACTS_SHA, "841408c529f1fd8948aa7ddc1cc35ad876028d73880f4fe0ab4aabb89290c4ea"
                )
            )
    assert dump(inverse) == dump(old_host_tree)
    candidate = NEW / "cleanup_bbf8_partial_public_r2_candidate.py"
    candidate.write_text(ast.unparse(ast.fix_missing_locations(host_tree)) + "\n", encoding="utf-8")
    compile(candidate.read_bytes(), str(candidate), "exec")
    source_tree = ast.parse(OLD_PROGRAM.read_bytes())
    old_sources = ast.literal_eval(assign(source_tree, "SOURCES").value)
    old_expected_value = assign(source_tree, "expected").value
    assert isinstance(old_expected_value, ast.Call)
    old_expected = json.loads(ast.literal_eval(old_expected_value.args[0]))
    facts = json.loads(FACTS.read_bytes())
    assert (
        facts["source_head"]
        == old_expected["source_head"]
        == "02c0f397e9075ca959c5da71d3ee2c9a992db608"
    )
    assert (facts["run"], facts["dev"], facts["ino"]) == (old_expected["run"], 19, 23074460)
    assert (
        facts["native_boot_id"] == old_expected["native_boot_id"]
        and facts["native_namespaces"] == old_expected["native_namespaces"]
    )
    assert birth_records(facts) == birth_records(old_expected) and len(birth_records(facts)) == 15
    assert (
        facts["public_records"]["data_before"]["public"]
        == old_expected["public_records"]["data_before"]["public"]
    )
    states = facts["fixed_prefix_metadata_only"]
    assert {name for name, row in states.items() if row["state"] == "PRESENT"} == {
        "/run/trader-trade-portal-control",
        "/run/trader-trade-portal-control/default-ca",
    }
    assert sum(row["state"] == "ABSENT" for row in states.values()) == 13
    expected = expected_projection(facts)
    assign(source_tree, "expected").value = ast.parse(
        "json.loads(" + repr(json.dumps(expected, sort_keys=True, separators=(",", ":"))) + ")",
        mode="eval",
    ).body
    spec = importlib.util.spec_from_file_location(
        "pure_partial_documentation_helper", NEW / "documentation_minify.py"
    )
    assert spec is not None and spec.loader is not None
    doc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doc)
    modules = dict(old_sources)
    modules["resources"] = ast.unparse(ast.parse(RESOURCE.read_bytes()))
    modules["runner"] = ast.unparse(ast.parse(RUNNER.read_bytes()))
    docs = {}
    before_modules = dict(modules)
    for name, source in list(modules.items()):
        modules[name], docs[name] = doc.transform(source)
    w = json.loads(HISTORICAL_W.read_bytes())
    metrics = {
        key: measure(compose(source_tree, modules, witness))
        for key, witness in [("template", None), ("historical_W", w)]
    }
    for row in metrics.values():
        assert row["fits_strict_lt32000"]
    save("DOCUMENTATION-PROOF.json", docs)
    save(
        "STATIC-BUILD.json",
        {
            "status": "SAFE_LOCAL_STATIC_ONLY_NO_TARGET_AUTHORITY",
            "candidate": str(candidate),
            "candidate_sha256": sha(candidate.read_bytes()),
            "input_pins": {str(p): v for p, v in pins.items()},
            "historical_W_path": str(HISTORICAL_W),
            "historical_W_sha256": sha(HISTORICAL_W.read_bytes()),
            "metrics": metrics,
            "whole_host_inverse_exact_after_only_new_context_resource_runner_bindings": True,
            "runner_delta_inverse_proof": str(NEW / "RUNNER-PROGRESS-INVERSE.json"),
            "all15_original_birth_records_unchanged": True,
            "actual_partial_state": "13ABSENT and onlyPUBLIC+NESTED PRESENT; no inferred prefix count",
            "new_expected_only_from7505": True,
            "data_before_original_legacy4_unchanged": True,
            "six_prior_helpers_only_runner3progress_delta": {
                name: sha(source.encode())
                for name, source in old_sources.items()
                if name != "resources"
            },
            "before_documentation_modules": {
                name: sha(source.encode()) for name, source in before_modules.items()
            },
            "after_documentation_modules": {
                name: sha(source.encode()) for name, source in modules.items()
            },
            "SOURCE": "C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P6-CORE-PORTAL-02C0-TEST-20261126",
            "Tool": "53273bd3d0af12ccabe84f97cc61ba5d7d422948",
            "original_codec_and_strict_32000_guard_unchanged": True,
            "fresh_actual_W_bound_required_later": True,
            "old_host_imported_or_executed": False,
            "bound_tool_called": False,
            "generated_program_executed": False,
            "target_or_resource_effects": False,
            "all_new_writes": str(NEW),
        },
    )
    print(
        json.dumps(
            {
                "candidate": str(candidate),
                "candidate_sha256": sha(candidate.read_bytes()),
                "metrics": metrics,
                "source": RESOURCE_SHA,
                "facts": FACTS_SHA,
                "runner": RUNNER_SHA,
            }
        )
    )


if __name__ == "__main__":
    main()
