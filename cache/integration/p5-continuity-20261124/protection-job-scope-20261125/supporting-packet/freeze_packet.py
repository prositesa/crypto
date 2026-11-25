"""Compact four-callback source, caller, operation-order and byte inverse proof."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("CACHE cwd mismatch")
HERE = Path(__file__).resolve().parent
PIN = "a3b670eee484d97024a89e825953a0ad656b950a"
TARGETS = ("_read_native_protection_checkpoint", "_read_native_protection_delivery", "_read_native_protection_delivery_receipt", "_publish_native_protection_checkpoint")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(name: str, value: object) -> None:
    (HERE / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def apply_exact(data: bytes, patch: bytes) -> bytes:
    for chunk in re.split(br"(?m)^@@ [^\n]+\n", patch)[1:]:
        lines = chunk.splitlines(keepends=True)
        before = b"".join(line[1:] for line in lines if line.startswith((b" ", b"-")))
        after = b"".join(line[1:] for line in lines if line.startswith((b" ", b"+")))
        assert data.count(before) == 1
        data = data.replace(before, after, 1)
    return data


base = (HERE / "paper.original.py").read_bytes()
candidate = (HERE / "paper.candidate.py").read_bytes()
assert apply_exact(base, (HERE / "scope.patch").read_bytes()) == candidate
assert apply_exact(candidate, (HERE / "scope.inverse.patch").read_bytes()) == base
old, new = ast.parse(base), ast.parse(candidate)
old_class = next(node for node in old.body if isinstance(node, ast.ClassDef) and node.name == "PaperRepository")
new_class = next(node for node in new.body if isinstance(node, ast.ClassDef) and node.name == "PaperRepository")
for name in TARGETS:
    original = next(node for node in old_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
    current = next(node for node in new_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
    if name == "_publish_native_protection_checkpoint":
        assert isinstance(current.body[0], ast.With)
        current.body = current.body[0].body
    else:
        budget = next(node for node in current.body if isinstance(node, ast.With))
        assert "read_budget" in ast.unparse(budget.items[0].context_expr)
        assert ast.unparse(budget.items[-1].context_expr) == "financial_job_scope()"
        budget.items = budget.items[:-1]
    assert ast.dump(original, include_attributes=False) == ast.dump(current, include_attributes=False)
new.body = [node for node in new.body if not (isinstance(node, ast.ImportFrom) and node.module == "trader_domain.financial_job_scope")]
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
directory = HERE / "contracts"
directory.mkdir(exist_ok=False)
contracts = {}
for path in ("src/trader/store/repos/paper.py", "src/trader/store/repos/paper_protection.py", "src/trader/store/writer_thread.py", "src/trader/sys/service/paper_protection_source.py", "src/trader/sys/service/paper_financial_source.py", "src/trader/risk/replay_scope.py", "src/trader_domain/financial_job_scope.py"):
    data = subprocess.check_output(["git", "show", f"{PIN}:{path}"], cwd=ROOT)
    target = directory / path.replace("/", "__")
    target.write_bytes(data)
    contracts[path] = {"snapshot": str(target), "sha256": sha(target)}
dump("source-contracts.json", {"pin": PIN, "files": contracts})
dump("caller-repeat-proof.json", {
    "pin": PIN,
    "changed_four_only": list(TARGETS),
    "caller_jobs": {"checkpoint_read": "paper_protection_source.begin_stage797, checkpoint_protection839, finish_market_stage1067: each await paper.owner.run(lambda writer: read(...)); no _in_job_scope on those lambdas", "checkpoint_publish": "paper_protection_source.checkpoint_protection859 and finish_market_stage1092: each own separate await paper.owner.run(lambda writer: method(...)); actual failing initial native job uses859", "delivery_read": "paper_protection_source._market_origin942: admission then owner.run plain lambda; Source task/current/parent checks remain outside cached data", "delivery_receipt": "paper_protection_source.delivery_receipt975: admission then owner.run plain lambda; current Root/machine rejoin still after return"},
    "actual_writer_ownership": "WriterThread.run submits actual original operation to its own executor; _admitted_work→_work obtains the owned WriterConnection, forwards once, retires admission in finally before waking caller. New frame is entered in actual repository callback on that Writer, not in async caller/retained worker. No added await/Task/thread/I/O.",
    "duplicate_reached": "Successful x86 initial checkpoint precedes accepted PROTECT_STOP. publish_checkpoint first check_checkpoint→_protection_origin_at; its initial observation-event decode is repeated by its complete default-head risk-row loop without break. The same publish job then FULL/post-sync consumes its new checkpoint via consume_checkpoint→check_checkpoint again. All real event queries remain; existing exact-byte PaperRiskEvent detached memo can now reuse identical parsed bodies, and protection_journal_data can reuse exact text. Native also reaches this callback but aborts on real physical budget, so no completed-native duplicate count or savings asserted.",
    "least_scope": "Bare existing financial_job_scope only. It activates current pure codec/encoding/decode entries, not replay_scope._JOB receipt/decision replay memo. _sync/_consume do not create a new financial/publish frame (effect-index context is separate). No cache or reentrant scope helper changed.",
    "reader_budget_order": "All 3 reader read_budget context managers enter FIRST, as before, followed by pure frame. Original owner/current checks before those budgets unchanged. All original body statements/queries/errors/returns and budget exits preserve order after deleting just new context item. Publisher retains its own original nested pre/FULL/post read_budget blocks unchanged inside the callback frame.",
    "census_recheck_unchanged": "Only src callers: paper._read_native_operating_recovery→_read_native_protection_census939; Source._read_startup_mode5199 and _read_operating_recovery5483 already run whole reader in _in_job_scope(read). paper._check_native_operating_recovery→_recheck_native_protection_census991 is called from Source.operating_state_unit5619 inside existing paper._publish_native_decision.publish_job2501/_publish_job_replay_scope (including pre-FULL boundary). Thus both already have real outer financial frames; no redundant nested frame/reset added.",
    "primary_budget_controls": "These are actual protection stage/delivery callbacks. Source read/lease/receiver/parent/admission checks and restrictive min deadlines unchanged; no primary query budget is replaced or enlarged. Census recovery/STATE FULL controls keep existing outer job scopes unchanged. Existing observation/origin scope untouched.",
    "lifetime_and_authority": "Each actual callback creates fresh financial frame; existing finally clears/deactivates/resets before returning to owner.run. Never share between previous-checkpoint read and later checkpoint FULL, jobs/threads/awaits. Pure parsed DATA is reused only by exact bytes/text under existing helpers. Every real current, Root, parent, Writer, foreign-write, rollback, FULL/replay, financial, deadline, resource and OS check executes unchanged. No DB/authority result cache or new grants/fences/profiler/tests.",
    "import_architecture": "Store already depends on trader_domain; financial_job_scope imports only stdlib. No service backedge, new layer or replay authority import.",
    "measurement": "Current a3b x86 consume_checkpoint/origin and native initial publish_checkpoint/origin hit physical deadline. This identifies actual unscoped job; no exclusive event-query cost/savings/5s solution or phase acceptance claimed. All current diagnostics preserved; Root owns actual changed source checks/runs.",
})
dump("candidate-proof.json", {"pin": PIN, "forward_inverse_exact": True, "exact_four_original_body_AST_and_original_operation_order_held": True, "whole_other_module_AST_exact": True, "reader_budget_first": True, "census_recheck_origin_unchanged": True, "new_replay_scope_or_cache_implementation": False, "static": "static-cache-01 AST/Ruff/stdin-format/strict current-risk-API shadow1 GREEN; fresh cache removed", "authoritative_full_frozen_static": "Root-owned next; author ran no full pre-gate/runtime", "worker_status": subprocess.check_output(["git", "status", "--porcelain=v1"], cwd=ROOT).decode()})
dump("lesson-packet.json", {"measured_lesson": "A pure per-job codec cache cannot help an actual plain owner.run checkpoint callback until that physical Writer callback opens its own data frame. Inspect real outer callers: thin census/recheck helpers already inside recovery/STATE publish scopes must not get redundant nested frames. Use bare financial scope when only DATA reuse is justified; preserve actual read budgets and do not carry cache across separate read/FULL jobs.", "evidence": "Current a3b B/NB actual checkpoint physical-read deadline plus exact source/caller flow; savings unmeasured", "coordination": "CACHE only; Root adds same-commit HANDOFF/ledger decision on adoption"})
names = ("paper.original.py", "paper.candidate.py", "scope.patch", "scope.inverse.patch", "candidate-proof.json", "caller-repeat-proof.json", "source-contracts.json", "lesson-packet.json", "static-cache-01/results.json")
dump("final-delivery.json", {"kind": "IMMUTABLE_CACHE_ONLY_NO_SOURCE_WRITE_OR_RUNTIME", "pin": PIN, "source_path": "src/trader/store/repos/paper.py", "files": {name: {"path": str(HERE / name), "sha256": sha(HERE / name)} for name in names}, "all_source_gates_runtime_and_review": "Root-owned; no author source ACK/qualification", "savings_deadline_or_phase_pass": "NOT_CLAIMED"})
print(json.dumps({"manifest": str(HERE / "final-delivery.json"), "sha256": sha(HERE / "final-delivery.json"), "candidate_sha256": sha(HERE / "paper.candidate.py"), "patch_sha256": sha(HERE / "scope.patch"), "inverse_sha256": sha(HERE / "scope.inverse.patch"), "proof_sha256": sha(HERE / "candidate-proof.json")}))
