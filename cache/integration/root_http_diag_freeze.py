from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-journal-controlled'
J = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1'
D = J / 'http-phase-diagnostic-v1'
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p, data):
    p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
test = 'tests/unit/service/test_native_paper_order_records.py'
src = (W / test).read_text(encoding='utf-8')
line = '                            f"original_http_trace={json.dumps(http_trace.data())}; "\n'
assert src.count(line) == 1
new = ast.parse(src.replace(line, ''))
old = ast.parse((D / 'BASELINE_F3.py').read_text(encoding='utf-8'))
new.body = [n for n in new.body if not (
    (isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in ('_OriginalHttpObservation', '_observe_original_http'))
    or (isinstance(n, ast.Import) and len(n.names) == 1 and n.names[0].name in ('faulthandler', 'threading'))
    or (isinstance(n, ast.ImportFrom) and n.module in ('time', 'trader.adapters.base.transport.faults', 'trader.adapters.base.transport.httpx2_transport'))
)]
imp = next(n for n in new.body if isinstance(n, ast.ImportFrom) and n.module == 'dataclasses')
imp.names = [x for x in imp.names if x.name != 'field']
fn = next(n for n in new.body if isinstance(n, ast.AsyncFunctionDef) and n.name == '_controlled_manual_chain')
idx = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'http_owner' for t in n.targets))
assert isinstance(fn.body[idx + 1], ast.Assert)
del fn.body[idx:idx + 2]
withnode = next(n for n in fn.body if isinstance(n, ast.With))
assert len(withnode.items) == 3
item = withnode.items.pop()
assert isinstance(item.context_expr, ast.Call) and isinstance(item.context_expr.func, ast.Name) and item.context_expr.func.id == '_observe_original_http'
assert ast.dump(new, include_attributes=False) == ast.dump(old, include_attributes=False)
assert git(W, 'diff', '--name-only') == test
assert not git(W, 'diff', '--name-only', 'f3f625f27016f0938c7ab28487bc296308ad8884', '--', 'src')
proof = {'grade': 'SOURCE_ONLY_BOUNDED_HTTP_PHASE_AND_THREAD_DIAGNOSTIC_STATIC_GREEN', 'base': 'f3f625f27016f0938c7ab28487bc296308ad8884', 'test_sha256': sha(W / test), 'whole_module_AST_inverse_exact': True, 'all_old8_other3_and_new_peer_DATA_quality_deadlines_cleanup_exact': True, 'changes': 'NEW diagnostic context + DATA-only recorder, fixed5 actual unmodified Httpx Code event sites, cap128events/16 enum-only faults/32 integer task ordinals, no response/URL/description/locals/payload/realID output. One independent10s all-thread dump, leaves pytest120s timer intact. Actual tool/event/timer cleanup assertions. No HTTP method or library monkeypatch, transport abort, GC, warning filter or product change.', 'statics': 'Actual current Ruff/format and strictmypy1 PASS. Earlier helper15>12/54>50 and line formatting refused beforegate/native; badbytes preserved and onlyNEW recorder split, no waiver. Inline PowerShell proof quoting refused beforePython; moved proof into this parsed file per existingLesson23.', 'native': 'UNRUN failedMANUAL1 only aftercurrentPG; no transportbug orcross-loop claim before actualstage/threaddata. Originalsource async initial/public/PAPER lifecycle inspected; no wrong-loop fix presumed.'}
save(D / 'SOURCE_PROOF.json', proof)
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
h = W / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
line = f'ROOT / win-naji CURRENT HTTP_NATIVE_STAGE_DIAGNOSTIC_STATIC_GREEN_UNRUN. SOURCE_PROOF SHA{sha(D / "SOURCE_PROOF.json")}: wholeF3moduleAST inverse exact afteronlyNEW recorder/context/imports/failuremetadata; old8/other3/peerDATA/quality/budgets/cleanup/product exact. ActualRuff/format/strictmypy1GREEN. Fixed5 originalHttpx Codes monitor start/return/unwind, cap128events/16enumfaults/32ordinals/no payload; independentone10s allthreads dump preservespytesttimer, actualtool/timercleanup. Staticcomplexity/format and shellproof PREPrefusals retained; NEW recorder split/no waiver. CurrentPG thenonlyfailedMANUAL1, no productcause/cross-loop/phaseclaim. UIDeconomic/SourceRecon/E11price/ClaudeSI9 disjoint.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(W, 'add', test, 'docs/HANDOFF.md')
print(git(W, 'commit', '-m', 'Trace original native HTTP stages without changing transport behavior'), flush=True)
head = git(W, 'rev-parse', 'HEAD')
print(git(W, 'push', 'origin', 'HEAD'), flush=True)
save(D / 'FROZEN.json', {'head': head, 'worktree': str(W), 'source_proof_sha256': sha(D / 'SOURCE_PROOF.json'), 'test_sha256': sha(W / test)})
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
save(B / 'ROOT_BENCH_REVIEW_ACK.json', {'grade': 'SOURCE_REMEDY_LEASE_ONLY', 'source_delivered': '153eaacd1', 'decision1': 'ALLOW exact _ensure cofactor: pass existing bench export as expected public identity and compare actual derive BEFORE publishing owner record or any mutation caused by mismatch, as original sbgk pinned path. Preserve original sbgk behavior/defaults. Existing export plus missing private owner remains frozen/no generation; mismatched key/export with absent owner record leaves all bytes/inodes unchanged. Add actual causal tests.', 'decision2': 'TIGHTEN original workshop procfs census: refuse ANY mount at /data; require exactly one visible container root mount and each intended leaf parent to be that root mount ID. Keep all other /data children and nested/overlap refusals. Use kernel mount IDs/decoded path components, never line-order as provenance. Preserve valid two-leaf sibling layout on sameNVMe; add complete valid baseline plus foreign/data/hidden/stacked-parent controls and realimage qualification. No RouterOS act or mount changes here.', 'next': 'Same one writer fixes2testgaps/remedies, ONE same integrated review, coherent final source+nativepacket. Local passes are not full native/image/init/startup acceptance. PR166 remainsdraft/noauto/RootmergeACK withheld pending actualgates.'})
save(J / 'economic-operation-v1/ROOT_PLANS_ABI_COFACTOR.json', {'grade': 'SOURCE_NODE_LEASE_ONLY', 'owner': 'UID same economic branch', 'file_node': 'src/trader/sys/service/paper_plans.py::_venue_inputs', 'cause': 'Root actualread confirms producerbootstrap8 stable refs, consumer actuals3 and exactlength compare alwaysrefuses genuinebinding.', 'remedy': 'Original Venue declaration beforefieldread; actualrawinstance namespace; exact8stableidentityrefs in producerorder settings/market/wire/store/intents/waiter/financial_store/_lock. No3fallback/slicing/droppedguard; do notcompare mutable_saved/_state. OtherPlansnodes exact.', 'acceptance': 'GenuineNativePlans constructor positive plus changed stable-owner/property donor0 and restoration controls; actualSYSTEM/leverage prerequisite remains independent/unimplemented, no forged alreadyselectedvenue.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
answer = f'ANSWER {stamp} TO CLAUDE: Read FULL06:30 delivery153eaacd1 and BOTH decisions+testgaps. ROOT_BENCH_REVIEW_ACK SHA{sha(B / "ROOT_BENCH_REVIEW_ACK.json")} RELEASES1 expectedexistingexport compare in_ensure BEFOREownerrecordwrite/mismatchmutation (preserveoriginalsbgk/defaults), and2 TIGHTEN refuseANY/data mount +exactroot/leaf-parentmountIDs, no line-order proxy. Keepstrictsiblings/overlap/nested/allprivate refusals andalloriginalABI. Add causal unchanged-bytes/completevalidbaseline+foreign-data/hiddenparent controls; samewriter/ONEreview/finalcoherentpacket. No RouterOSkit/execution/privatekeymove/READY. ReportedTRAIN7FlegA56708/B running acknowledged asyourreportedstatus only; no finalmergeACK beforewholeterminal/sourceidentity/actualinputqualification.'
answer2 = f'ANSWER {stamp} TO UID/RECON/E11/ROOT: PlansABI single-nodecofactor formal ROOT_PLANS_ABI_COFACTOR SHA{sha(J / "economic-operation-v1/ROOT_PLANS_ABI_COFACTOR.json")}; exactall8stableproducerrefs/rawnamespace/originalbeforegetters, no3fallback/dynamicstate. ActualSYSTEMSETTING_LEVERAGE prerequisite explicitOPEN, no fakeallocation. Root HTTPdiagnostic {head} sourcefrozen/static1GREEN/inverseheld, currentPGSTARTING; onlyfailedMANUAL1 afterPG, productunchanged/no causeyet. ActualOBS974RED32.30s atoriginal NativeMarketPlans._check_dispatch_reads→take_dispatch_read_context508; no falseClauseidentified/Contextwaiver. Recon af7 bool24currentPG160CLEAN ready, Rootdeltareview/native next. E11slot-readerremedywithinlease allowed, currentpricePG/newfreeze thenONEindependentreview/nativestillOPEN. Full5/6/default/gates/merges/deploy/finalacceptanceOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + answer + '\n\n' + answer2 + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify native HTTP diagnostic and authorize exact bench review remedies'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--ack'], cwd=R, check=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '.cache/integration/run_root_current_pregate.py'), str(W), str(D / 'pg'), head, 'ROOT-HTTP-DIAG'], cwd=R, check=True)
