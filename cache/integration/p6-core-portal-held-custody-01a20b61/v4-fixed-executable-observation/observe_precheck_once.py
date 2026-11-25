"""Fixed readonly firstguard observation; default HOLD, no resource/effect entry point."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE driver of original transport/archive APIs.
import argparse
import base64
import hashlib
import importlib.util
import json
import shlex
import sys
import zipfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
TRANSPORT_LIMIT = 32000
LABEL = "READ-P6-PID5645-B32703047-EXE-E694-20261125"
FACTS = A.parent / "v3-r2-worker/observation/public-facts.json"
FACTS_SHA = "90785e55c673de1520146af4398c3ea0b7147aac845100009506832c8397f035"
PROBE = A / "native_readonly_probe.py"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def assemble() -> bytes:
    raw = FACTS.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FACTS_SHA:
        raise RuntimeError("Approved actual incident facts changed")
    primitive = (A.parent / "v3-r2-worker/original_namespace_source.txt").read_text(
        encoding="utf-8"
    )
    modules = {
        "probe": PROBE.read_text(encoding="utf-8"),
        "core": (A / "native_prefix_retirement.py").read_text(encoding="utf-8"),
        "namespace": (A / "namespace_mechanics.py").read_text(encoding="utf-8"),
        "coordinator": (A / "native_disposition.py").read_text(encoding="utf-8"),
    }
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
        + repr(raw.decode("utf-8"))
        + ")\n"
        + "raise SystemExit(modules['coordinator'].run_precheck("
        + "modules['probe'],modules['core'],modules['namespace'],expected))\n"
    )
    compile(script, "fixed-p6-disposition-assembled", "exec")
    return script.encode("utf-8")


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
        (
            "DISPOSE-P6-CORE-PORTAL-E694-20261125.zip",
            "b16adf7603a0d05f9ee2322a51d86ca6a9282faa53353208112fd4965ee29286",
        ),
        (
            "READ-P6-E694-PRECHECK-ROOT-20261125.zip",
            "e2fc5e36f7c6ffd02f03dc0362f5218d3a630cc4a57ac685fd6f3887be278837",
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


def observe() -> int:  # noqa: C901, PLR0912, PLR0915 -- One original-transport/evidence lifetime.
    q = load(C / "_wf/claude-85437152/qualify.py", "p6_disposition_original_qualify")
    before = q.receipt.ident(SOURCE)
    if before["head"] != HEAD or before["status_porcelain"]:
        raise RuntimeError("Exact original incident source required")
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    program = assemble()
    if hashlib.sha256(program).hexdigest() != manifest["native_program_sha256"]:
        raise RuntimeError("Reviewed disposition source inputs changed")
    for name, pin in manifest["files"].items():
        if hashlib.sha256((A / name).read_bytes()).hexdigest() != pin:
            raise RuntimeError("Actual reviewed local source changed")
    verify_retained_history()
    retained_public = A.parent / "v4-r3-disposition/public-records-before.zip"
    if (
        hashlib.sha256(retained_public.read_bytes()).hexdigest()
        != manifest["retained_public_archive_sha256"]
    ):
        raise RuntimeError("Retained exact public record archive changed")
    with zipfile.ZipFile(retained_public) as saved:
        if saved.testzip() is not None:
            raise RuntimeError("Retained exact public record archive CRC mismatch")
    output = A / "observation"
    if output.exists() or (C / ".cache/integration/run-logs" / (LABEL + ".zip")).exists():
        raise RuntimeError("Fresh fixed disposition label required; no retry")
    gate = load(SOURCE / "scripts/linux_gate.py", "p6_disposition_original_gate")
    link = gate.RouterLink.default("test")
    if link.target.name != "test" or link.target.host != "root@172.31.0.3":
        raise RuntimeError("Fixed P6 test target required")
    clock = gate.source_clock(SOURCE)
    encoded = base64.b64encode(zlib.compress(program, 9)).decode("ascii")
    wrapper = "import base64,zlib;exec(zlib.decompress(base64.b64decode(" + repr(encoded) + ")))"
    command = shlex.join(("exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c", wrapper))
    if len(command) >= TRANSPORT_LIMIT:
        raise RuntimeError("Original transport command length refused")
    output.mkdir(exist_ok=False)
    q.receipt.write_json(output / "source-before.json", before)
    q.receipt.write_json(
        output / "command.json",
        {
            "purpose": "READ_ONLY_ORIGINAL_FIRSTGUARD_NUMERIC_OBSERVATION_NO_EFFECT",
            "source_head": HEAD,
            "target": "test",
            "label": LABEL,
            "program_sha256": hashlib.sha256(program).hexdigest(),
            "command": command,
            "retained_public_archive": manifest["retained_public_archive_sha256"],
            "not_original_case_GREEN": True,
        },
    )
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    code = 3
    started = ended = None
    held = None
    try:
        started = clock.now_utc().isoformat()
        gate.check_target(link, output)
        code, raw = link.remote(
            command,
            cwd=output,
            timeout_s=gate.QUICK_TIMEOUT_S,
            log=output / "native-disposition.log",
        )
        (output / "native-disposition.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        if code == 0:
            rows = [json.loads(line) for line in raw.splitlines() if line.startswith("{")]
            complete = [row for row in rows if row.get("phase") == "PRECHECK_ONLY_GUARD_COMPLETE"]
            if (
                len(complete) != 1
                or complete[0].get("guard_complete") is not True
                or complete[0].get("effect_attempted") is not False
            ):
                raise RuntimeError("Readonly firstguard completion unproven; retain records")  # noqa: TRY301 -- Archive actual incomplete reply.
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
            q.receipt.write_json(
                output / "operation-record.json",
                {
                    "purpose": "PRECHECK_READ_ONLY_NOT_EFFECT_OR_NATIVE_CASE_ACCEPTANCE",
                    "started_utc": started,
                    "ended_utc": ended,
                    "exit": code,
                    "source_held": held,
                    "program_sha256": hashlib.sha256(program).hexdigest(),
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
                {
                    "state": "HOLD_READONLY_PRECHECK_PREPARATION_ONLY",
                    "target": "test",
                    "effect_executed": False,
                }
            )
        )
        return 0
    return observe()


if __name__ == "__main__":
    raise SystemExit(main())
