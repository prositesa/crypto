"""Fixed remaining-namespace disposition; default HOLD, never repeat prefix/DATA work."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE driver of original transport/archive APIs.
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
INCIDENT_SOURCE = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
SOURCE = INCIDENT_SOURCE
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
TRANSPORT_LIMIT = 32000
LABEL = "DISPOSE-P6-REMAINING-NAMESPACE-E694-DEBT1-20261125"
NAMESPACE_SOURCE_SHA256: str | None = None
FACTS = A.parent / "v3-r2-worker/observation/public-facts.json"
FACTS_SHA = "90785e55c673de1520146af4398c3ea0b7147aac845100009506832c8397f035"
PROBE = A.parent / "v3-root-scope-read/native_readonly_probe.py"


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
    raw = FACTS.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FACTS_SHA:
        raise RuntimeError("Approved actual incident facts changed")
    expected_text = compact(json.loads(raw))
    require(json.loads(expected_text) == json.loads(raw), "Incident JSON compact roundtrip changed")
    primitive = (A.parent / "v3-r2-worker/original_namespace_source.txt").read_text(
        encoding="utf-8"
    )
    modules = {
        "probe": PROBE.read_text(encoding="utf-8"),
        "core": (A / "restored_data_metadata.py").read_text(encoding="utf-8"),
        "namespace": (A / "namespace_mechanics.py").read_text(encoding="utf-8"),
        "coordinator": (A / "native_read_guard.py").read_text(encoding="utf-8"),
    }
    modules["geometry"] = (A / "native_namespace_geometry.py").read_text(encoding="utf-8")
    modules["reader"] = (A / "native_resume_coordinator.py").read_text(encoding="utf-8")
    # Serialization only: keep each embedded module AST exact, omit comments/layout.
    for key, original_source in modules.items():
        original_ast = ast.parse(original_source)
        encoded_source = ast.unparse(original_ast)
        require(
            ast.dump(ast.parse(encoded_source), include_attributes=False)
            == ast.dump(original_ast, include_attributes=False),
            "Source serialization AST roundtrip changed",
        )
        modules[key] = encoded_source
    script = (
        "from __future__ import annotations\n"
        + primitive
        + "\nimport json,sys,types\nSOURCES="
        + repr(modules)
        + "\nmodules={}\n"
        + "for key,source in SOURCES.items():\n"
        + " module=types.ModuleType('fixed_p6_disposition_'+key)\n"
        + " sys.modules[module.__name__]=module\n"
        + " if key=='probe':module.__dict__['_native_namespace_view']=_native_namespace_view\n"
        + " exec(compile(source,'<fixed-p6-'+key+'>','exec'),module.__dict__)\n"
        + " modules[key]=module\n"
        + "expected=json.loads("
        + repr(expected_text)
        + ")\n"
        + "witness=json.loads("
        + repr(compact(witness))
        + ")\n"
        + "contract=json.loads("
        + repr(compact(contract))
        + ")\n"
        + "raise SystemExit(modules['reader'].run("
        + "modules,expected,witness,contract,"
        + repr(NAMESPACE_SOURCE_SHA256)
        + "))\n"
    )
    compile(script, "fixed-p6-disposition-assembled", "exec")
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
    """Actual reviewed tool identity stays separate from immutable incident664."""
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


def verify_retained_history() -> None:
    records = (
        (
            "DIAG-P6-CORE-PORTAL-6648-TEST-20261125.zip",
            "0a3339a384809073fb0701f05dcbf48d8f9bf5f4b29801d7de8bc7d12f36aca4",
        ),
        (
            "READ-P6-CORE-PORTAL-E694-20261125.zip",
            "fa2644921396b0e022dfbf8b6e38b103a8eb4b156443ad68ce47382d912d4266",
        ),
        (
            "READ-P6-ROOT-SCOPE-E694-20261125.zip",
            "c58c6d1b7718ad2e56db622b49b5b09c7e9cc6b664c354f811d3bad233c82bd2",
        ),
    )
    for name, pin in records:
        path = C / ".cache/integration/run-logs" / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != pin:
            raise RuntimeError("Original retained incident archive changed")
        with zipfile.ZipFile(path) as saved:
            if saved.testzip() is not None or len(saved.namelist()) != len(set(saved.namelist())):
                raise RuntimeError("Original retained incident archive CRC/member mismatch")

    latest = A.parent / "v3-root-scope-read/observation/public-facts.json"
    if (
        hashlib.sha256(latest.read_bytes()).hexdigest()
        != "62da7862b2469dfba5ac0c6cfeca6f03a3614d80346e0aec0f34c1f81507ee3e"
    ):
        raise RuntimeError("Retained actual Root-scope observation changed")


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One original-transport/evidence lifetime.
    require(NAMESPACE_SOURCE_SHA256 is not None, "NAMESPACE_UNBOUND_HOLD_BEFORE_IMPORT_OR_SSH")
    binding, tool, contract = bound_tool()
    q = load(C / "_wf/claude-85437152/qualify.py", "p6_disposition_original_qualify")
    before = q.receipt.ident(SOURCE)
    if before["head"] != HEAD or before["status_porcelain"]:
        raise RuntimeError("Exact original incident source required")
    tool_before = q.receipt.ident(tool)
    require(
        tool_before["head"] == binding["TOOL_HEAD"] and not tool_before["status_porcelain"],
        "Exact independent clean TOOL_SOURCE required",
    )
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    program = assemble(None, contract)
    template_sha = hashlib.sha256(program).hexdigest()
    if template_sha != manifest["native_template_sha256"]:
        raise RuntimeError("Reviewed disposition source inputs changed")
    for name, pin in manifest["files"].items():
        if hashlib.sha256((A / name).read_bytes()).hexdigest() != pin:
            raise RuntimeError("Actual reviewed local source changed")
    require(
        hashlib.sha256((A / "BINDINGS.json").read_bytes()).hexdigest()
        == manifest["bindings_sha256"],
        "Actual reviewed source binding changed",
    )
    verify_retained_history()
    retained = load(A / "reconstruct_public_records.py", "p6_retained_public_metadata")
    records = retained.reconstruct()
    if records["archive_sha256"] != manifest["public_records_archive_sha256"]:
        raise RuntimeError("Retained exact public metadata archive changed")
    output = A / "disposition"
    if output.exists() or (C / ".cache/integration/run-logs" / (LABEL + ".zip")).exists():
        raise RuntimeError("Fresh fixed disposition label required; no retry")
    gate = load(tool / "scripts/linux_gate.py", "p6_disposition_reviewed_tool_gate")
    link = gate.RouterLink.default("test")
    if link.target.name != "test" or link.target.host != "root@172.31.0.3":
        raise RuntimeError("Fixed P6 test target required")
    clock = gate.source_clock(SOURCE)
    output.mkdir(exist_ok=False)
    q.receipt.write_json(output / "source-before.json", before)
    q.receipt.write_json(output / "tool-source-before.json", tool_before)
    q.receipt.write_json(
        output / "intent.json",
        {
            "purpose": "EXPLICIT_MANUAL_ROOT_REMAINING_NAMESPACE_REPAIR",
            "source_head": HEAD,
            "target": "test",
            "label": LABEL,
            "native_template_sha256": template_sha,
            "tool_source_head": binding["TOOL_HEAD"],
            "actual_target_check": "check_target(link, output, process_witness=True) ONCE",
            "retained_public_archive": records["archive_sha256"],
            "not_original_case_GREEN": True,
        },
    )
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    code = 3
    started = ended = None
    held = None
    tool_held = None
    witness_sha = None
    assembled_payload_sha = None
    codec = None
    command = None
    native_invocation = "NOT_STARTED"
    try:
        started = clock.now_utc().isoformat()
        witness = gate.check_target(link, output, process_witness=True)
        require(type(witness) is dict, "Actual reviewed tool did not return its witness")
        q.receipt.write_json(output / "same-call-target-witness.json", witness)
        witness_sha = hashlib.sha256(
            (output / "same-call-target-witness.json").read_bytes()
        ).hexdigest()
        program = assemble(witness, contract)
        assembled_payload_sha = hashlib.sha256(program).hexdigest()
        command, codec = transport(program, gate.ROUTER_PYTHON)
        (output / "native-program.py.txt").write_bytes(program)
        q.receipt.write_json(
            output / "command.json",
            {
                "incident_head": HEAD,
                "tool_head": binding["TOOL_HEAD"],
                "target": "test",
                "program_sha256": hashlib.sha256(program).hexdigest(),
                "witness_sha256": witness_sha,
                "command": command,
                "transport_codec": codec,
            },
        )
        native_invocation = "REQUESTED_UNCONFIRMED"
        code, raw = link.remote(
            command,
            cwd=output,
            timeout_s=gate.QUICK_TIMEOUT_S,
            log=output / "native-disposition.log",
        )
        native_invocation = "RETURNED"
        (output / "native-disposition.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        if code == 0:
            rows = [json.loads(line) for line in raw.splitlines() if line.startswith("{")]
            complete = [row for row in rows if row.get("phase") == "DISPOSITION_COMPLETE"]
            if (
                len(complete) != 1
                or complete[0]["result"]["namespace_removed"] is not True
                or complete[0]["result"]["namespace_progress"][
                    "all_required_directory_syncs_confirmed"
                ]
                is not True
                or complete[0]["result"]["namespace_progress"]["pending_durability"] is not False
            ):
                raise RuntimeError("Disposition completion unproven; retain records")  # noqa: TRY301 -- Archive actual incomplete reply.
    except BaseException as error:  # noqa: BLE001 -- Preserve first error and independently retain every evidence debt.
        primary = error
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:  # noqa: BLE001 -- Preserve first error and independently retain every evidence debt.
            secondary.append(error)
        try:
            after = q.receipt.ident(SOURCE)
            held = q.receipt.unchanged(before, after)
            q.receipt.write_json(output / "source-after.json", after)
        except BaseException as error:  # noqa: BLE001 -- Preserve first error and independently retain every evidence debt.
            secondary.append(error)
        try:
            tool_after = q.receipt.ident(tool)
            tool_held = (
                q.receipt.unchanged(tool_before, tool_after) and not tool_after["status_porcelain"]
            )
            q.receipt.write_json(output / "tool-source-after.json", tool_after)
        except BaseException as error:  # noqa: BLE001 -- Preserve independent tool source custody.
            secondary.append(error)
        try:
            q.receipt.write_json(
                output / "operation-record.json",
                {
                    "purpose": "MANUAL_ROOT_NAMESPACE_REPAIR_NOT_NATIVE_CASE_ACCEPTANCE",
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
        except BaseException as error:  # noqa: BLE001 -- Preserve first error and independently retain every evidence debt.
            secondary.append(error)
        try:
            archive, digest = q.archive_logs(output, SOURCE, LABEL)
            q.receipt.write_json(A / "ARCHIVE.json", {"archive": str(archive), "sha256": digest})
        except BaseException as error:  # noqa: BLE001 -- Preserve first error and independently retain every evidence debt.
            secondary.append(error)
        if held is not True:
            secondary.append(RuntimeError("Source custody unproven; preserve all records"))
        if tool_held is not True:
            secondary.append(RuntimeError("Tool source custody unproven; preserve all records"))
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "disposition evidence", ([prior] if prior else []) + secondary
            )
        raise primary
    if secondary:
        raise BaseExceptionGroup("disposition evidence", secondary)
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(
            json.dumps(
                {"state": "HOLD_PREPARATION_ONLY", "target": "test", "effect_executed": False}
            )
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
