"""Read-only execution design, not a runnable H4 mutation harness."""

import ast
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).resolve().parent / "native-linux-execution-proposal.json"


def reference(path, names=()):
    source = ROOT / path
    raw = source.read_bytes()
    text = raw.decode("utf-8")
    tree = ast.parse(text)
    result = {"path": str(source), "sha256": hashlib.sha256(raw).hexdigest(), "functions": {}}
    for name in names:
        found = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name]
        assert len(found) == 1, (path, name)
        node = found[0]
        result["functions"][name] = {"line": node.lineno, "end_line": node.end_lineno, "source_sha256": hashlib.sha256(ast.get_source_segment(text, node).encode()).hexdigest()}
    return result


assert not OUT.exists(), f"Refusing to overwrite {OUT}"
refs = {
    "gate": reference("scripts/linux_gate.py", ("ContainerSpec", "source_mount", "leg_command", "child_environment", "snapshot", "_InnerRun", "inner_main", "acquire_slot", "run_container", "_dispatch_single")),
    "R9_host": reference(".cache/p4-impl/R9/run_linux_mutations.py"),
    "R9_inner": reference(".cache/p4-impl/R9/linux_mutations_inner.py"),
    "R9_classifier": reference(".cache/p4-impl/R9/run_mutations.py", ("parse_junit", "classify")),
    "R10_host": reference(".cache/p4-impl/R10/resume-20261019/run_r10_mutations.py"),
    "R10_inner": reference(".cache/p4-impl/R10/resume-20261019/r10_mutations_inner.py"),
    "R10_child": reference(".cache/p4-impl/R10/resume-20261019/r10_mutation_pytest.py"),
    "conftest": reference("tests/conftest.py"),
}
payload = {
    "status": "READ_ONLY_COMPATIBLE_BATCH_DESIGN_NO_HARNESS_OR_MUTANTS_EXECUTED",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "answer": "Yes. One pinned-image offline container per disjoint ID/task pack can snapshot/install once and run a fresh native pytest process per mutation, restoring exact bytes and auditing the complete private inventory each time. Existing accepted R9/R10 adapters already implement this shape. No product linux_gate.py changes are needed.",
    "read_only_references": refs,
    "actual_existing_capabilities": [
        "linux_gate.py's public pytest CLI accepts many named nodes in ONE pytest process; it does not expose a mutation-aware batch loop or fresh-process-per-row CLI flag. Passing800nodes to one invocation alone does not meet mutation isolation.",
        "inner mode run calls an arbitrary command after a single normal snapshot/install, but public host run sets network=True. Do not use public run as the offline H4 route.",
        "ContainerSpec accepts a custom pinned command/network=False/read-only source+harness/evidence+private mounts; run_container uses the unchanged6-slot semaphore and existing memory/user/resource policy. No Docker exec/restart or manual extra-slot bypass is necessary.",
        "R9 run_linux_mutations.py165-206 creates ONE offline gate-image container for all142. linux_mutations_inner.py116/133-154 snapshots/installs once;207-211 builds each fresh child from gate.leg_command and actual recorder/JUnit flags.",
        "R10 r10_mutations_inner.py61-88 copies the pinned fullsource once;190-208 installs/checks locks once;213-224 runs one baseline per selector group;226-259 mutates/restores one target per fresh process and checks the complete source/test/fixture inventory. Its child records actual private module origins, settings and collection. This is stronger reuse material than the old generic driver.",
    ],
    "recommended_layout": {
        "immutable_inputs": "Final reviewed assembled H3+R14 source Git archive plus full path/byte manifest and explicit finalHEAD; frozen reviewed catalogue+H4>=20new entries+runnerhashes+exact imageID/locks. Old histories stay at original paths.",
        "mounts": {"/src": "Final source archive directory, read-only", "/harness": "Frozen cache-only H4 driver/catalogue/launcher/classifier, read-only", "/evidence": "New unique output directory, writable", "/work": "One private writable snapshot per pack", "/scratch": "Ordinary gate scratch outside source; per-run reports/basetemp; no evidence files under product source"},
        "pack_partition": "Disjoint namespaced mutation IDs, grouped by task/target and shared exact selector sets to amortize baselines; coupled semantic rows remain one row/one process. Different containers never share a writable source tree. Root chooses available slots within existing6, never above6. Do not put concurrent mutant workers inside one /work.",
        "copy_install_cost": "Pprivate full copies/offline editable installs for Ppacks, rather than Ncopies/container starts/installs for Nmutants. Every mutation still gets a new OS Python process; no pytest.main reuse in the long-lived driver.",
        "outer_bounds": "Partition by estimated retained row timings so each pack fits existing gate.PYTEST_TIMEOUT_S=7200, with room for setup/baselines. Do not raise gate/slot/resource/product timeouts. Existing reviewed per-selector mutation bound300s can remain explicit where applicable; retain any selector-specific approved bounds. A timeout/unfinished row is INFRA/unattempted0credit, never killed.",
        "launcher_shape_not_execution": "Custom cache-only host adapter calls pinned gate.ContainerSpec(...network=False...) then gate.run_container(...existing timeout...). The inner cache-only driver calls pinned gate.snapshot and INSTALL_COMMAND once, then launches /opt/venv/bin/python /harness/fresh_pytest.py with the pytest argv produced by pinned gate.leg_command(report,[--junitxml=...,named selectors]). The launcher sets private /work/src,/work first, imports only expected actually-used modules, and calls pytest once in THAT new child with runtime-proof hooks.",
    },
    "compatibility_with_plan339_347": {
        "named_leg_B": "Every trial is the same frozen gate.leg_command named-selector path with unchanged gate recorder, assert verbosity and scratch behavior. R9's already accepted native adapter demonstrates batching below the host CLI without dropping leg-B semantics. Record this mapping rather than pretending800separate host CLI containers were used.",
        "environment": "Keep pinned LEG_ENVIRONMENTS[B]:PYTHONUTF8=1/LANG=C.UTF-8/TZ=UTC, plus established LC_ALL=C/PYTHONHASHSEED=1/PYTHONDONTWRITEBYTECODE=1 and HYPOTHESIS_PROFILE=gate. Preserve complete actual environment in each proof. No -I for fresh pytest children because it suppresses requested hash-seed/environment; isolated host/driver may use-I. Explicitly bind imports to private source and reject foreign project origins.",
        "profiles": "Actual current conftest gate500/derandomizeTrue/databaseNone/deadlineNone, with all frozen per-function settings/decorators retained. Baseline and mutant profile fingerprints must match. Do not lower max_examples, suppress new errors, change seeds to seek a kill, edit deadlines, or alter ledger/budget.",
        "backup": "Before each write, assert complete baseline private inventory and exact original target bytes. Persist row/source/preimage hashes and a recovery journal outside /work; bytes are backed up before mutation. Validate intended scoped exact-anchor count1 and compile only as a sanity check.",
        "restore": "finally restore exact original target bytes; verify full private source/test/helper/fixture/config inventory, not merely one file. Stop on any unexpected difference. Verify source mount manifest before/after pack, package/image locks and harness identity. On interruption, resume only after recovery+full hash proof in a fresh uniquely identified run; do not mix overlapping writers or rewrite old rows.",
    },
    "required_trial_protocol": [
        "Pin actualLinuxPython3.14.8/imageID/installed locked packages/host immutableHEAD+archive+complete source inventory. Confirm no network,uid1000,4g and unchanged6slot policy. Keep own generated runner/evidence outside scanned source.",
        "Before ANY mutant, run each distinct selected node set once on original bytes in a fresh Python child; require real PASS,nonzero collectedcases,expectedzeroerrors/skips/deselect,actualimports,profile and full-source equality. Reuse only identical selector-set baseline within the same immutable pack, not old-source task acceptance.",
        "One row: assertbaseinventory; apply exact semantic mutation; launch freshPython/pytest child. Runtime hooks record module__file__+current source hashes before/after, actual collected node IDs and profiles. Actual AST/metadata-as-data targets (e.g.pyproject architecture checks) need explicit source-read/hash proof and imported scanner/test-helper origins rather than a fabricated target-module import.",
        "Collect raw stdout, gate JSON, JUnit, effective selectors/settings/import proofs with child exit; restore bytes in finally; complete inventory must matchbaseline. Use unique evidence paths: no overwrite and no merged stdout as acceptance.",
        "KILLcandidate only exit1+atleastone named actual call-phase ASSERTION failure from the intended defect,zero compile/import/collect/setup/teardown errors,unchanged collection/skip inventory and exact mutant import/source proof. Assertion wrapping a failed child/import is still INFRA0. Primary-oracle review confirms cause; unrelated downstream assertion is not automatic credit.",
        "Exit0withfullsameinventory=SURVIVED; survivor gets causal regression and repair. Timeouts,missingmodule/report,targetnotcollected,syntax/import/runtime exceptions,foreignorigins,changed inventory and setup failures=INFRA0. Reviewed equivalent/superseded-by-amendment entries remain separate0credit. Do not weaken list/selectors/assertions to manufacture kills.",
        "Emit one durable qualified result per namespacedmutation, plus source/harness/profile restoration proof and complete final table. FreshH4>=20ownsemanticdistinct controls remain an independent count. A successful batch infrastructure exit is not the authoritative P4-H4 gate or Phase4 completion.",
    ],
    "remaining_before_implementation": [
        "Root freshclaim/sync and final source assembly/review must precede any harness/source edits or execution. This proposal creates no execution claim.",
        "Reconcile catalogue semantic duplicates/applicability/stale anchors against finalH3source, including old41R11exclusions/equivalences. New adaptor must not copy old hardcoded142/58 IDs or phase-specific source assumptions blindly.",
        "Independent review of the new cache-only adapter/causal classifier/source inventory and a bounded harness validation with known valid-kill/known survivor/import-error controls, all classified honestly. No actual validation run happened here.",
        "Root coordinates native pack slots/timebounds and records each pack PID/container label/source pin. Keep existing180wholegate separate until its exact terminal/ledger result; do not cancel/restart it from this proposal.",
        "After native fullkilltable and repair closure, authoritative unmodified linux_gate.py gate --label P4-H4 remains required. V still needs its separate same-tree twicegate/ARM/thorough/scope checks and user phase-close action.",
    ],
    "existing_H3_update_separate_from_H4": {"receipt": str(ROOT / ".cache/continuation-20261024/h3-recovery/final-verification.json"), "sha256": hashlib.sha256((ROOT / ".cache/continuation-20261024/h3-recovery/final-verification.json").read_bytes()).hexdigest(), "owner_report": "7actualreverseassertionkills; fresh4PASSbaseline/restored4PASS;177Windowsunion; originalfirstsurvivorretained; nativeH3reviewpending at report time. ZeroH4own/reapplicationcredit."},
    "new_container_or_test_or_mutant_runs": 0,
    "new_executable_H4_harness_created": False,
    "product_or_gate_or_ledger_edits": 0,
    "h4_acceptance_claimed": False,
}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"proposal": str(OUT), "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(), "native_runs": 0, "recommended": "oneofflinecontainer/privatecopy/install perpack; freshpytestprocess perbaseline/mutant; pinnedlegBargv+strictcausalproof; unchangedslot/time/ledgerlimits"}))
