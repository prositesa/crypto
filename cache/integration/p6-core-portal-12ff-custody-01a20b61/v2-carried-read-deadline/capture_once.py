"""Fixed first public read for new CorePortal12ff; default HOLD, no cleanup grant."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE metadata/evidence driver.
import argparse
import ast
import base64
import hashlib
import importlib.util
import json
import shlex
import sys
import zipfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
INCIDENT_SOURCE = C / ".cache/integration/frozen/DIAG-P6-CORE-PORTAL-12FF-TEST-20261125"
SOURCE = INCIDENT_SOURCE
HEAD = "12ff07ffcd71791b1d4dc32b4490254f241fb7f4"
LABEL = "READ-P6-CORE-PORTAL-12FF-6D296-CARRIED2-TEST-20261125"
OUTPUT = A / "observation"
TRANSPORT_LIMIT = 32000


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def compact(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def assemble(witness: dict[str, Any] | None, contract: dict[str, str]) -> bytes:
    primitive = (A / "original_namespace_source.txt").read_text(encoding="utf-8")
    modules = {
        "probe": (A / "native_readonly_probe.py").read_text(encoding="utf-8"),
        "verifier": (A / "native_witness.py").read_text(encoding="utf-8"),
        "binding": (A / "native_binding.py").read_text(encoding="utf-8"),
    }
    for key, original_source in modules.items():
        original_ast = ast.parse(original_source)
        encoded_source = ast.unparse(original_ast)
        require(
            ast.dump(ast.parse(encoded_source), include_attributes=False)
            == ast.dump(original_ast, include_attributes=False),
            "Source serialization AST roundtrip changed",
        )
        modules[key] = encoded_source
    witness_text = compact(witness)
    require(json.loads(witness_text) == witness, "Witness JSON compact roundtrip changed")
    script = (
        "from __future__ import annotations\n"
        + primitive
        + "\nimport json,sys,types\nSOURCES="
        + repr(modules)
        + "\nmodules={}\n"
        + "for key,source in SOURCES.items():\n"
        + " module=types.ModuleType('fixed_p6_public_'+key)\n"
        + " sys.modules[module.__name__]=module\n"
        + " if key=='probe':module.__dict__['_native_namespace_view']=_native_namespace_view\n"
        + " exec(compile(source,'<fixed-p6-public-'+key+'>','exec'),module.__dict__)\n"
        + " modules[key]=module\n"
        + "witness=json.loads("
        + repr(witness_text)
        + ")\ncontract=json.loads("
        + repr(compact(contract))
        + ")\nfacts=modules['binding'].capture(modules['probe'],modules['verifier'],"
        + "_native_namespace_view,witness,contract)\n"
        + "print(modules['probe'].canonical(facts).decode('ascii'),flush=True)\n"
    )
    compile(script, "fixed-p6-public-assembled", "exec")
    return script.encode("utf-8")


def transport(program: bytes, router_python: str) -> tuple[str, str]:
    """Original Python/SSH path, same32000 bound; only standard payload encoding changes."""
    encoded = base64.b85encode(zlib.compress(program, 9)).decode("ascii")
    require(
        zlib.decompress(base64.b85decode(encoded)) == program, "Transport codec roundtrip changed"
    )
    wrapper = "import base64,zlib;exec(zlib.decompress(base64.b85decode(" + repr(encoded) + ")))"
    command = shlex.join(("exec", router_python, "-I", "-S", "-B", "-c", wrapper))
    require(len(command) < TRANSPORT_LIMIT, "Original transport command length refused")
    return command, "stdlib-zlib9-b85"


def bound_tool() -> tuple[dict[str, Any], Path, dict[str, str]]:
    """Actual reviewed tool identity stays separate from immutable incident12ff."""
    binding = json.loads((A / "BINDINGS.json").read_bytes())
    fields = (
        "TOOL_SOURCE",
        "TOOL_HEAD",
        "TOOL_GATE_SHA256",
        "TOOL_REVIEW_PATH",
        "TOOL_REVIEW_SHA256",
        "TOOL_REVIEW_STATUS",
        "WITNESS_FORMAT",
        "WITNESS_SUCCESS_STATE",
    )
    require(
        binding.get("producer_contract_final") is True
        and all(type(binding.get(name)) is str and binding[name] for name in fields),
        "TOOL_W_UNBOUND_HOLD_BEFORE_IMPORT_FREEZE_OR_SSH",
    )
    require(binding["INCIDENT_HEAD"] == HEAD, "Incident source cannot be rebound")
    review_raw = Path(binding["TOOL_REVIEW_PATH"]).read_bytes()
    require(
        hashlib.sha256(review_raw).hexdigest() == binding["TOOL_REVIEW_SHA256"],
        "Actual tool review bytes changed",
    )
    review = json.loads(review_raw)
    require(
        review["actual_head"] == binding["TOOL_HEAD"]
        and review["status"] == binding["TOOL_REVIEW_STATUS"]
        and review["findings"] == [],
        "Actual tool review does not bind exact source",
    )
    tool = Path(binding["TOOL_SOURCE"])
    require(
        hashlib.sha256((tool / "scripts/linux_gate.py").read_bytes()).hexdigest()
        == binding["TOOL_GATE_SHA256"],
        "Actual reviewed tool Gate changed",
    )
    contract = {"format": binding["WITNESS_FORMAT"], "state": binding["WITNESS_SUCCESS_STATE"]}
    return binding, tool, contract


def verify_incident(manifest: dict[str, Any]) -> None:
    """Read only this creation/source guard/summary/archive; no old inode case facts."""
    for path, pin in manifest["incident_evidence"].items():
        require(
            hashlib.sha256(Path(path).read_bytes()).hexdigest() == pin, "Incident input changed"
        )
    creation = json.loads(Path(manifest["creation_path"]).read_bytes())
    require(creation == manifest["creation"], "Actual new creation changed")
    with zipfile.ZipFile(manifest["incident_archive"]) as saved:
        require(
            saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())),
            "Actual new incident archive CRC/member mismatch",
        )


def execute() -> int:  # noqa: PLR0915 -- One bounded read/evidence lifetime.
    binding, tool, contract = bound_tool()
    q = load(C / "_wf/claude-85437152/qualify.py", "p6_public_original_qualify")
    before = q.receipt.ident(SOURCE)
    require(
        before["head"] == HEAD and not before["status_porcelain"],
        "Exact clean new incident required",
    )
    tool_before = q.receipt.ident(tool)
    require(
        tool_before["head"] == binding["TOOL_HEAD"] and not tool_before["status_porcelain"],
        "Exact independent clean TOOL_SOURCE required",
    )
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    for name, pin in manifest["files"].items():
        require(
            hashlib.sha256((A / name).read_bytes()).hexdigest() == pin, "Reviewed input changed"
        )
    program = assemble(None, contract)
    template_sha = hashlib.sha256(program).hexdigest()
    require(template_sha == manifest["native_template_sha256"], "Reviewed template changed")
    verify_incident(manifest)
    require(
        not OUTPUT.exists() and not (C / ".cache/integration/run-logs" / (LABEL + ".zip")).exists(),
        "Fresh fixed read label required; no retry",
    )
    gate = load(tool / "scripts/linux_gate.py", "p6_public_reviewed_tool_gate")
    link = gate.RouterLink.default("test")
    require(
        link.target.name == "test" and link.target.host == "root@172.31.0.3",
        "Fixed P6 target required",
    )
    clock = gate.source_clock(SOURCE)
    OUTPUT.mkdir(exist_ok=False)
    q.receipt.write_json(OUTPUT / "source-before.json", before)
    q.receipt.write_json(OUTPUT / "tool-source-before.json", tool_before)
    q.receipt.write_json(
        OUTPUT / "intent.json",
        {
            "purpose": "FIXED_FIRST_PUBLIC_READ_NOT_TEST_QUALIFICATION_OR_DISPOSITION",
            "incident_head": HEAD,
            "tool_head": binding["TOOL_HEAD"],
            "target": "test",
            "label": LABEL,
            "native_template_sha256": template_sha,
            "actual_target_check": "check_target(link, OUTPUT, process_witness=True) ONCE",
        },
    )
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    code = 3
    started = ended = None
    held = tool_held = None
    witness_sha = assembled_payload_sha = codec = command = None
    native_invocation = "NOT_STARTED"
    try:
        started = clock.now_utc().isoformat()
        witness = gate.check_target(link, OUTPUT, process_witness=True)
        require(type(witness) is dict, "Actual tool witness missing")
        q.receipt.write_json(OUTPUT / "same-call-target-witness.json", witness)
        witness_sha = hashlib.sha256(
            (OUTPUT / "same-call-target-witness.json").read_bytes()
        ).hexdigest()
        program = assemble(witness, contract)
        assembled_payload_sha = hashlib.sha256(program).hexdigest()
        command, codec = transport(program, gate.ROUTER_PYTHON)
        (OUTPUT / "native-program.py.txt").write_bytes(program)
        q.receipt.write_json(
            OUTPUT / "command.json",
            {
                "incident_head": HEAD,
                "tool_head": binding["TOOL_HEAD"],
                "target": "test",
                "program_sha256": assembled_payload_sha,
                "witness_sha256": witness_sha,
                "command": command,
                "transport_codec": codec,
                "observer_timeout_s": 15,
            },
        )
        native_invocation = "REQUESTED_UNCONFIRMED"
        code, raw = link.remote(command, cwd=OUTPUT, timeout_s=15, log=OUTPUT / "native-public.log")
        native_invocation = "RETURNED"
        (OUTPUT / "native-public.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        if code == 0:
            value = json.loads(raw)
            require(
                type(value) is dict
                and value.get("purpose") == "READ_ONLY_PUBLIC_CUSTODY_FACTS_NOT_DISPOSITION"
                and value.get("source_head") == HEAD
                and value.get("run") == manifest["creation"]["run"]
                and value.get("dev") == manifest["creation"]["dev"]
                and value.get("ino") == manifest["creation"]["ino"],
                "Actual public reply does not bind new incident",
            )
            q.receipt.write_json(OUTPUT / "public-facts.json", value)
    except BaseException as error:  # noqa: BLE001 -- Preserve first error plus independent evidence debt.
        primary = error
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:  # noqa: BLE001 -- Independent clock evidence.
            secondary.append(error)
        try:
            after = q.receipt.ident(SOURCE)
            held = q.receipt.unchanged(before, after)
            q.receipt.write_json(OUTPUT / "source-after.json", after)
        except BaseException as error:  # noqa: BLE001 -- Independent incident identity evidence.
            secondary.append(error)
        try:
            tool_after = q.receipt.ident(tool)
            tool_held = (
                q.receipt.unchanged(tool_before, tool_after) and not tool_after["status_porcelain"]
            )
            q.receipt.write_json(OUTPUT / "tool-source-after.json", tool_after)
        except BaseException as error:  # noqa: BLE001 -- Independent tool identity evidence.
            secondary.append(error)
        try:
            q.receipt.write_json(
                OUTPUT / "observation-record.json",
                {
                    "purpose": "PUBLIC_METADATA_READ_NOT_RUN_RECEIPTED_OR_DISPOSITION",
                    "started_utc": started,
                    "ended_utc": ended,
                    "exit": code,
                    "source_held": held,
                    "tool_source_held": tool_held,
                    "incident_head": HEAD,
                    "tool_head": binding["TOOL_HEAD"],
                    "witness_sha256": witness_sha,
                    "transport_codec": codec,
                    "transport_chars": len(command) if command is not None else None,
                    "native_invocation": native_invocation,
                    "native_template_sha256": template_sha,
                    "assembled_payload_sha256": assembled_payload_sha,
                    "native_case_or_phase_GREEN": False,
                    "error_type": type(primary).__name__ if primary is not None else None,
                },
            )
        except BaseException as error:  # noqa: BLE001 -- Independent lifecycle evidence.
            secondary.append(error)
        try:
            archive, digest = q.archive_logs(OUTPUT, SOURCE, LABEL)
            q.receipt.write_json(A / "ARCHIVE.json", {"archive": str(archive), "sha256": digest})
        except BaseException as error:  # noqa: BLE001 -- Independent archival evidence.
            secondary.append(error)
        if held is not True:
            secondary.append(RuntimeError("Incident source identity unproven; preserve records"))
        if tool_held is not True:
            secondary.append(RuntimeError("Tool source identity unproven; preserve records"))
    finish_error(primary, secondary)
    return code


def finish_error(primary: BaseException | None, secondary: list[BaseException]) -> None:
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            errors = ([prior] if prior is not None else []) + secondary
            raise primary from BaseExceptionGroup("readonly observation secondary evidence", errors)
        raise primary
    if secondary:
        raise BaseExceptionGroup("readonly observation evidence", secondary)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({"state": "HOLD_PLAN_ONLY", "target": "test", "read_executed": False}))
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
