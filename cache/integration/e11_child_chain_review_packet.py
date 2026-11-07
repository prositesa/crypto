"""Independent immutable source review only; no import/execution of product or tests."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1"
HEAD = "01634547d15b6be1d7cfd17d9415ac8fa70a0fab"
BASE = "e1f2d6294299c6f07dcd190f69c14b34ab659463"
proposal_path = Q.parent / "CHILD_CHAIN_DELTA_PROPOSAL.json"
author_path = Q / "CHILD_CHAIN_SOURCE_PROOF.json"
proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
author = json.loads(author_path.read_text(encoding="utf-8"))
proposal_sha = hashlib.sha256(proposal_path.read_bytes()).hexdigest()
assert proposal_sha == "32e6fdaf2ba80bb2628c33260167d382fa6ebdb66a4ee15f1323cefe7195130a"


def raw(ref, path):
    return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=ROOT)


def functions(data):
    result = {}
    def visit(body, prefix=""):
        for n in body:
            if isinstance(n, ast.ClassDef):
                visit(n.body, prefix + n.name + ".")
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[prefix + n.name] = n
    visit(ast.parse(data.decode("utf-8")).body)
    return result


files = {}
for path, expected in author["files"].items():
    current = raw(HEAD, path)
    previous = raw(BASE, path)
    digest = hashlib.sha256(current).hexdigest()
    assert digest == expected["sha256"], path
    assert hashlib.sha256(previous).hexdigest() == expected["old_sha256"], path
    before, after = functions(previous), functions(current)
    assert before.keys() <= after.keys(), path
    files[path] = {
        "sha256": digest,
        "old_sha256": hashlib.sha256(previous).hexdigest(),
        "original_functions": len(before),
        "unchanged_old_functions": sum(ast.dump(n, include_attributes=False) == ast.dump(after[k], include_attributes=False) for k, n in before.items()),
        "changed_old_functions": [k for k, n in before.items() if ast.dump(n, include_attributes=False) != ast.dump(after[k], include_attributes=False)],
        "added_functions": sorted(after.keys() - before.keys()),
    }

unchanged = {}
for path, names in author["original_single_group_full5_custody_nodes_exact"].items():
    before, after = functions(raw(BASE, path)), functions(raw(HEAD, path))
    for name in names:
        a, b = ast.dump(before[name], include_attributes=False), ast.dump(after[name], include_attributes=False)
        assert a == b, (path, name)
        unchanged[path + "::" + name] = hashlib.sha256(b.encode("utf-8")).hexdigest()

domain = {}
for path in (
    "src/trader_domain/recon_model.py",
    "src/trader_domain/exec_machine.py",
    "src/trader_domain/exec_publication.py",
):
    a, b = raw(BASE, path), raw(HEAD, path)
    assert a == b
    digest = hashlib.sha256(b).hexdigest()
    assert digest == proposal["frozen_originals"][path]["sha256"]
    domain[path] = digest

test_path = "tests/unit/service/test_native_recon_algo_receiver.py"
new_tests = functions(raw(HEAD, test_path))
selectors = []
for selected in author["selectors"]:
    name = selected["selector"].split("::", 1)[1]
    node = new_tests[name]
    count = 1
    parameters = []
    for d in node.decorator_list:
        if not isinstance(d, ast.Call) or not isinstance(d.func, ast.Attribute) or d.func.attr != "parametrize":
            continue
        name_data = ast.literal_eval(d.args[0])
        names = [n.strip() for n in name_data.split(",")] if isinstance(name_data, str) else list(name_data)
        assert "request" not in names
        values = ast.literal_eval(d.args[1])
        count *= len(values)
        parameters.append({"names": names, "cases": len(values)})
    assert count == selected["cases"], (name, count, selected["cases"])
    selectors.append({"selector": selected["selector"], "cases": count, "parameters": parameters, "native": "UNRUN"})
assert sum(row["cases"] for row in selectors) == 86

store_path = "src/trader/store/repos/recon_runtime.py"
store = functions(raw(HEAD, store_path))
source = functions(raw(HEAD, "src/trader/sys/service/recon_runtime.py"))
desk = functions(raw(HEAD, "src/trader/execution/protection.py"))
anchors = {}
for path, nodes in (
    (store_path, store),
    ("src/trader/sys/service/recon_runtime.py", source),
    ("src/trader/execution/protection.py", desk),
):
    for name in (
        "NativeReconRepository._algo_chain_checkpoint_pending",
        "NativeReconRepository._algo_pending_owned",
        "NativeReconRepository._publication_marker_pending",
        "_native_algo_chain_source_binding",
        "_native_algo_source_marker",
        "NativeLocalStateSource._capture_native_algo_children",
        "NativeLocalStateSource._validate_native_algo_children",
        "NativeLocalStateSource._publish_full_owned",
        "NativeLocalStateSource._complete_native_algo_publication",
        "ProtectionDesk._prepare_native_recon_algo_chain",
        "ProtectionDesk._install_native_recon_algo_chain",
        "ProtectionDesk._retire_native_recon_algo_chain",
    ):
        if name in nodes:
            node = nodes[name]
            anchors[path + "::" + name] = {
                "line": node.lineno,
                "end_line": node.end_lineno,
                "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode("utf-8")).hexdigest(),
            }

finding = {
    "id": "NQ-CHILD-SAMEFULL-INTERVAL-01",
    "severity": "HIGH / source acceptance blocker",
    "grade": "OPEN_SOURCE_PREDICATE_FINDING / ORIGINAL_NATIVE_CAUSAL_UNRUN",
    "title": "Child replay does not require the source-read and chain to share the same FULL marker interval",
    "source_observation": [
        "_native_algo_source_marker finds FIRST subsequent reconciliation.native.full_pass after source sequence; verifies closed five fields/context/hash/financial roots but returns no sequence.",
        "_algo_pending_owned later independently finds FIRST subsequent full marker after chain sequence and checks the SAME payload values; it never joins that marker sequence to the source-read's first marker.",
        "_algo_chain_source_binding checks original source audit context, closed read/boot/exact unique packet row and hash/financial roots, but no intervening FULL marker or physical interval.",
        "_algo_chain_checkpoint_pending can reference any earlier valid source row; replay only requires source_read_sequence<cover_sequence.",
        "Original unchanged _publication_marker_pending permits another marker with the same pass hash and unchanged financial roots; source_passes deduplicates source rows only, not marker intervals.",
    ],
    "counterexample_source_trace_not_executed": [
        "FULL1: actual source_read S, actual original five-field marker M1(hash H, before F, after F); EXIT actual transaction.",
        "FULL2: actual chain checkpoint referring to earlier S, adjacent cover C/chain P/outbox, actual original marker M2(hash H,before F,after F); EXIT actual transaction.",
        "S<M1<C<P<M2; each independent first-marker check has equal payload values, source row is unique, cover predecessor/association/outbox/ReadSet/opaque child and finance can all remain valid.",
        "No current predicate requires M1==M2, so source inspection predicts replay can return NativeAlgoPending(marker_sequence=M2) using the earlier physical source interval.",
    ],
    "impact_limit": "This is the new SAME-FULL read-cause/replay contract gap, not proof of native acceptance, SourceReady, financial adoption, Root permission or deployed exploit. Original production Source writer itself writes its legitimate read+chain in one FULL; the missing invariant concerns producer/replay rejection and restore data qualification.",
    "existing_controls": "Four new source negatives cover duplicate row/reception/missing source/financial root. Missing/wrong marker controls do not exercise two equal-payload but distinct marker intervals.",
    "required_next": "Original actual native two-FULL causal control before any product remedy. Keep source016 frozen; Source author now has Root test-only release. No guessed product fix.",
}

causal = {
    "proposed_selector": test_path + "::test_actual_native_child_replay_refuses_a_source_read_from_an_earlier_full_interval",
    "source_product": HEAD,
    "lease": "Root released Source author ONLY test preparation; no product remedy before original actual native cause",
    "existing_real_fixture": "Reuse test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion exact native Store/Writer/association/cover/finance/Source collector with ONLY added fault=chain-cross-full,slot=chain; sameFULLpositive remains exact",
    "steps": [
        "After original real fixture has its actual cover/association/finance, FIRST separate actual owner.call with original Writer transaction appends source via _algo_source_read_pending and original _publication_marker_pending -> actual S/M1; leave FULL before second callback.",
        "Each actual Writer call uses FUNCTIONAL_JOURNAL_WAIT_MS, no budget/assertion/root/Clock change. Record genuine IDs and unchanged finance.",
        "SECOND actual controlled FULL/Source collector reuses original data with source_read_sequence=S, skips new source append, calls original chain pending and original marker -> M2 with same H/F. Preserve collector's actual physical completion and cleanup.",
        "Exclude this fault from generic chain-* immediate-refusal/no-key branches, so original pre-remedy second FULL really can commit and reach replay.",
        "Safe oracle accepts original RepositoryConflictError at second write OR original replay; for second-write refusal require original rollback/no cover/outbox/financial delta. Do not guess a new error string.",
        "If second FULL commits, assert actual S<M1<C<P<M2 and M1!=M2; original _algo_pending_owned MUST refuse. If it returns this chain, pytest.fail includes actual S/M1/M2/pass/roots and returned marker refs, making causal RED concrete.",
        "Keep sameFULL chain/none positive, original single/group methods/old cases and effect/no-Root/native permission claims exact. No nested transaction wrapping both FULLs, fake event/receipt, manual timestamp renewal or inferred SourceReady.",
    ],
    "native": "UNRUN; Root dispatch only after clean current pregate/printed affected scope/source identity/release",
}

out = {
    "status": "INDEPENDENT_INTEGRATED_CHILD_DELTA_SOURCE_REVIEW_OPEN1",
    "reviewer": "/root/e11_takeover / Root01a187fc / win-naji",
    "head": HEAD,
    "base": BASE,
    "prior_review_reused": "INDEPENDENT_GROUPED_RESTORE_REVIEW_E11.json SHA50635c9a8f37d9c03d329652921c6ea36fd4e04a30810e26f71420878b967631; census e1f/e543 Root source/cause review reused, no replay",
    "approved_proposal_sha256": proposal_sha,
    "author_proof_sha256": hashlib.sha256(author_path.read_bytes()).hexdigest(),
    "files_independently_qualified": files,
    "original_single_group_full5_nodes_AST_exact": unchanged,
    "original_domain_reducer_comparator_and_prepared_codec_bytes_exact": domain,
    "source_anchors": anchors,
    "qualified_delta": [
        "Original parent tuple references/order remain captured; original child reducer alias called exactly once in genuine Source pass task after selecting unique complete trustworthy same-scope opaque child from original ReadSet orders/all_orders. ReadSet __post_init__ preserves scope/type/window and copies closed packets; issued source keeps actual final read packet/row refs while evidence VenueResult equality accounts for original native copies.",
        "Private eq=False weak child issuance binds exact Source/task/read/packet/row/parent/evidence. Validation retains all children, original parent set/per-Cover order and boot/scope/outcome/native-code/reception. Absent/ambiguous child remains parent-only, no GET/newest/CID fallback or late clock sampling.",
        "One actual Cover lock/preimage per distinct original target set; child.before must be exact predecessor.after. Unique original slots remain distinct from sequential same-slot steps; one staged complete current+all-retired final image, unchanged old single/group serializers.",
        "Original prepared _recon_bytes stored once and hash-equal to actual prepared pass, distinct source-read/chain v1 metadata, same actual Source Writer FULL path and closed five-field final marker. New codec checks original target uniqueness, exact parent checkpoint/reducer-input data, immutable child fields, complete final image and retained ordered parent+child effects without replaying reducer.",
        "Actual native Store ownership/FULL/predecessor/trade association/adjacent cover+chain/outbox/closed context/row/read/boot binding retained. SAME marker interval missing join is finding OPEN1; equal payloads alone do not close it.",
        "Physical completion task retains original locks/native worker/actual commit receipt independently of observer lifetime. Every stage and actual receipt is checked before any no-await install; each own stage rechecks before assigning only final algo/retired refs. Final complete images verified, then actual original task retires locks; failures retain honest checkpoint debt, not asserted cross-RAM atomicity.",
        "Parent FOLLOW_CHILD and all child/terminal effects remain in effect_steps for live and replay debt; projection refuses nonempty debt. No fabricated SYSTEM/STREAM/source-ready/settled action/default/PAPER/LIVE authority.",
    ],
    "meaningful_control_qualification": {
        "selectors": selectors,
        "total_cases": 86,
        "native": "ALL_UNRUN",
        "scope": "Whole new test delta and changed actual native SQL helper read; old21 test/helper functions independently exact except expanded original SQL function. Sim creates genuine opaque child via actual stop; DATA-only SQL source fixture declares no Source pass/Root authority; actual Store/Writer collector and original Desk locks/negative immutable controls used.",
        "remaining": "No new full-positive actual NativeLocalStateSource.capture_pass -> original prepared bytes -> chain FULL -> commit install -> restore control yet. Already explicit whole Source/default/native acceptance debt, not concealed by 86 unrun controls.",
    },
    "findings": [finding],
    "next_original_causal_proposal": causal,
    "limits": [
        "Source-only review; no import/run/write of product or tests, no Docker/native/router/phase claim",
        "Same-FULL acceptance remains prediction until exact original native causal run; author acknowledges contract and preserves016",
        "Existing QUERY first reception/class replacement/absence and STREAM boot/SYSTEM/default/PAPER/fullRuntime/phase5+6 debts remain OPEN; not new findings",
        "Root owns canonical HANDOFF publication and native coordination; author receives this sealed packet before test edits",
    ],
}
target = Q / "INDEPENDENT_CHILD_CHAIN_REVIEW_E11_OPEN1.json"
assert not target.exists()
target.write_bytes((json.dumps(out, indent=2) + "\n").encode("utf-8"))
causal_path = Q / "CHILD_TWO_FULL_CAUSAL_PROPOSAL_E11.json"
assert not causal_path.exists()
causal_path.write_bytes((json.dumps(causal, indent=2) + "\n").encode("utf-8"))
print("SOURCE REVIEW OPEN1", hashlib.sha256(target.read_bytes()).hexdigest())
print("CAUSAL PROPOSAL", hashlib.sha256(causal_path.read_bytes()).hexdigest())
print("exact old nodes", len(unchanged), "selectors", len(selectors), "cases", sum(row["cases"] for row in selectors))
