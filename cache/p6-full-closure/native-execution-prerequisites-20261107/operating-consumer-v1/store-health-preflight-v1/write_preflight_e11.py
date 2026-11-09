"""Bounded source-only Store health proposal. No product/test import or execution."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-read-data'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
Q.mkdir(parents=True, exist_ok=True)
HEAD = 'dcd95bd02c5a6f28d24c1ebb14600cd1f959b889'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == HEAD
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
names = (
    'src/trader/store/writer_thread.py', 'src/trader/store/connection.py',
    'src/trader/store/audit_db.py', 'src/trader/store/runtime.py',
    'src/trader/store/repos/risk.py', 'src/trader/sys/service/operating_reader.py',
    'src/trader/sys/service/execution_bootstrap.py', 'src/trader/sys/service/app.py',
    'src/trader/risk/inputs.py', 'src/trader/risk/engine.py',
    'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_evaluate.py',
)
source = {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in names}
facts = []
for name in names:
    tree = ast.parse((W / name).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) is str and 'quick_check' in node.value.casefold():
            facts.append({'file': name, 'line': node.lineno, 'literal': node.value})
assert not facts, 'No known actual query literal is expected in these product nodes'
report = {
    'grade': 'READ_ONLY_PROPOSAL_NO_SOURCE_LEASE_OR_IMPLEMENTATION_YET',
    'owner': 'Root requested E11 P5 preflight; Root owns subsequent source lease/review/native',
    'source_head': HEAD,
    'source_sha256': source,
    'plans': {name: hashlib.sha256((R / name).read_bytes()).hexdigest() for name in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')},
    'effective_clauses': {
        'P5_S1': 'PLAN.md:894 original process/bootstrap/single Writer/PRAGMA quick_check/migrations; failure HALTED emergency configuration + exchange listing only. This is P5 E13, not Phase9 AAL.',
        'P5_operating': 'PLAN.md:940-943 operating db_ok/audit_ok; actual risk_evaluate.py:1305-1306 tests each is True, unknown refuses.',
        'later': 'HO9-05:1841 owns AI available Phase9; no global malformed cycle fact owner invented. Keep both None.',
    },
    'actual_source_causes': [
        {'node': 'WriterThread._open:97-110', 'trace': 'Original Store.open_writer -> migrate -> resolve_database_file -> NativeAuditPrefix. No logical quick_check execution. NativeAuditPrefix ctor verifies audit hash chain, not SQLite whole database integrity.'},
        {'node': 'ExecutionStoreRuntime.open_writer:307 / open_paper:337', 'trace': 'Both create original WriterThread and then commit real SQLITE_STARTUP_GRADE through AuditLog.append. That existing physical write is a usable initial audit success observation; no new fabricated health-row success is needed at startup.'},
        {'node': 'AuditLog.append_pending:118-207 / append:209-213', 'trace': 'Original fixed audit INSERT completes before caller transaction COMMIT. NativeAuditPrefix.authored receives candidate before commit; publish validates rolled-back candidate separately. append_pending return or prefix availability alone cannot claim committed audit writability.'},
        {'node': 'WriterConnection.transaction:515+', 'trace': 'Original BEGIN IMMEDIATE/yield/COMMIT/ROLLBACK owns actual physical completion. It is the required committed outcome seam, including COMMIT failure after successful audit INSERT. Observing only AuditLog.append or RiskAuditSink misses repository callers using pending appends and outer transactions.'},
        {'node': 'WriterThread._work:112-122', 'trace': 'All original owned callbacks run here. require_full validates original pragma/file/lock custody; NativeAuditPrefix.publish in finally is an optimization which intentionally suppresses its own observation failures. It is not an audit_ok producer.'},
        {'node': 'NativeOperatingReader.operating:35-37', 'trace': 'Returns None. Real production caller is ProductionExecutionBootstrap._restore_inputs:446-468, composed from actual Store/DurableRiskPublication/Hub/Clock. RiskCollector consumes it through exact OperatingReader ABI; fallback fills unknown facts.'},
        {'node': 'RiskEngine.audit_failures:864-869 / _unwritten:1120 / _journaled:1126', 'trace': 'Cumulative verdict bookkeeping, with no successful recovery decrement/latch and no general Store audit outcomes. Not a health producer.'},
    ],
    'smallest_coherent_source_contract': {
        'S1': 'On the original Writer thread, immediately after Store.open_writer and BEFORE migrate, execute exactly writer.query("PRAGMA quick_check") and require exact [("ok",)]. Any non-ok/malformed/native SQLite error refuses open through original StoreError startup boundary and closes the real handle. No authorizer change is needed: original writer already permits the read PRAGMA. Do not run on Core loop or replace native file/volume/lock checks.',
        'health_owner': 'Keep bounded tri-state DATA on the actual original WriterConnection/WriterThread lifetime, not a global registry/readiness flag. Start integrity and audit state UNKNOWN. Only actual successful S1 result initializes known integrity. Only actual audit INSERT plus successful physical COMMIT initializes audit writability; no transaction-pending result is healthy.',
        'actual_failures': 'Observe original SQLite failures at query/execute/executemany/transaction error boundaries before an inner caller can consume them. Classify native sqlite_errorcode (primary/extended) instead of string matching: genuine CORRUPT/NOTADB or non-ok quick_check is known integrity failure; AUTH/constraint/model/ownership refusal is not evidence of physical corruption. Ambiguous IO/read/timeout results remain unknown or known unavailable, never positive. Track audit-specific INSERT and COMMIT failures through original pending-audit marker, including rollback and caller cancellation; do not mark every arbitrary callback error as database corruption.',
        'audit_commit_boundary': 'AuditLog.append_pending may stage only the actual fixed INSERT on its own handle, without accepting a caller healthy bool. WriterConnection.transaction finalizes that staged outcome only after original COMMIT returns and in_transaction is false. Preserve autocommit fixed INSERT semantics when append_pending is used outside an explicit transaction. Rollback never publishes a new success or clears prior failure. Generic successful SELECT/unrelated transaction/prefix availability cannot recover audit_ok.',
        'recovery': 'The smallest trustworthy clear is an actual later original committed audit write for write-unavailability, and a fresh original quick_check plus audit.verify and real committed audit write for a known integrity/chain failure. A genuine close/reopen executes S1 and existing startup grade append, so restart recovery already has a real caller and new lifetime. Never clear known integrity corruption from an ordinary later append. If automatic in-process integrity recovery is required in the same batch, lease ONE fixed coalesced recovery operation on the existing Writer executor: BEGIN IMMEDIATE -> quick_check exact-ok -> original AuditLog.verify -> original append_pending(STORE_HEALTH_RECOVERY, fixed SYSTEM context) -> original COMMIT; observer cancellation cannot cancel the started work. Do not silently add periodic probe/writer work to synchronous operating().',
        'snapshot': 'Add metadata-only Runtime snapshot of actual captured Core/Paper Writer health under SHORT _lifetime. No core_writer getter (it waits on Writer), no _lock held over I/O, no query/call/run or future.result in synchronous reader. Closed/replaced/foreign owner/Clock or unconfirmed pending physical recovery yields None/false, not an optimistic old True. Snapshot is current known latch DATA, not proof a future write cannot fail; any live freshness/ongoing probe contract must remain explicit.',
        'consumer': 'Bootstrap passes its SAME ExecutionStoreRuntime to NativeOperatingReader construction. Sys validates concrete original Store, Clock and the repository original owner (Durable publication -> SAME Core writer; future native PAPER -> SAME captured paper owner and original Store-origin witness). Store returns original owner records, never accepts a supplied repository/healthy DTO. operating() projects only known db_ok/audit_ok into OperatingFacts on original RepositoryClock; ai_available and malformed_ai_response stay None. Exact reader MRO/class/instance guard field census must include newly retained original Store/health owners before lookup.',
    },
    'minimum_exact_lease_proposal': {
        'src/trader/store/writer_thread.py': ['_open fixed quick_check BEFORE migrate', '__init__ narrow original-health lifetime fields', '_work only required physical outcome publication / fixed metadata health snapshot', 'close/_close withdrawal only if needed; no owner algorithm move'],
        'src/trader/store/connection.py': ['__init__ tri-state/pending-audit metadata', 'query/execute/executemany native error-only observation (original SQL/results/guards untouched)', 'transaction exact original COMMIT/rollback outcome observation', 'narrow no-caller-positive snapshot/staging helper if needed'],
        'src/trader/store/audit_db.py': ['AuditLog.append_pending fixed INSERT attempt/success/failure observation only; no change to canonical bytes/hash/chain/schema/math', 'verify failure/valid-original recovery observation only if required for known chain fault'],
        'src/trader/store/runtime.py': ['NEW short-lifetime metadata health owner snapshot only, no existing getter waits or Store->Risk import'],
        'src/trader/sys/service/operating_reader.py': ['__init__ actual Store/owner binding', 'operating partial truthful facts', 'existing defining-original field census updated additively'],
        'src/trader/sys/service/execution_bootstrap.py': ['_restore_inputs ONE actual store= constructor keyword'],
        'src/trader/sys/service/runtime_inputs.py': ['ONLY concrete retained operating-owner field census/join if exact existing guard requires new fields'],
        'src/trader/risk/inputs.py': ['ONLY Root-owned current closed Operating guard metadata extension if new native reader fields require it; Root coordinate, no blanket lease'],
        'new_tests': ['tests/unit/store/test_native_store_health.py', 'tests/unit/service/test_native_store_operating.py'],
        'coordination': 'No claim to edit these paths now. UID JOURNAL owns separate Store/Runtime nodes on another task branch; Root Operating current7bb/7f8 remains frozen for native. Negotiate exact nodes/ordinary union before any source.',
    },
    'meaningful_native_control_recipe': [
        'Actual Linux original Store/new and existing SQLite files: valid quick_check exact-ok permits original migration; real malformed/corrupt SQLite image refuses and closes/releases original Writer. Source-level absence is already measured; do not invent a prior native RED.',
        'Original actual AuditLog append_pending in held real transaction: observation remains unknown/prior state until COMMIT; actual rollback leaves no new positive. Successful original FULL audited transaction -> actual health true.',
        'Actual failing audit INSERT via real SQLite trigger or real full/readonly condition and actual deferred COMMIT failure: negative latch, original exception/rollback/accounting preserved; original unrelated successful query cannot clear. Real same-owner committed recovery must qualify explicit contract.',
        'Actual chain tamper / integrity failure stays false across later ordinary append; real original reopen/recheck+verify+startup commit required. No resetting a counter, prefix.available or model DTO grants recovery.',
        'Held original Writer with real SystemClock: operating() performs metadata only and remains responsive, no Core SQL/Writer wait; pending worker/observer cancellation does not produce a healthy acknowledgement.',
        'Real Bootstrap/Store/restored Hub/RepositoryClock composition fixture from test_native_operating_composition._actual_case, with unified functional journal wait for new write tests; constructor/current Store-owner/Clock/closed/stale/forged-source negatives keep getter/donor zero. Existing synthetic external DATA is not native health authority.',
        'PAPER requires actual paper owner in addition to required Core health; an unopened/replaced Paper owner stays unknown. Current Core bootstrap caller should be proven first, not labelled complete PAPER default composition.',
    ],
    'reuse_and_remaining': {
        'reuse': 'Existing SQLite/native lock/pragma tests, original audit hash/rollback tests, accepted Operating29/current19 plus remaining21 scope and READ44 evidence remain bounded. Do not replay unchanged old controls unless actual new health hooks affect them.',
        'checks_needed_after_source': 'Exact whole old AST/SQL/hash/math inverse except named hooks, dependency/defining-census qualification, new source statics/current default PG, ONE integrated review, actual native startup/transaction/error/recovery/held-Writer/consumer scope then affected architecture/H1-H5/full train.',
        'not_closed': ['No implemented health producer yet', 'No native quick_check control yet', 'In-process integrity recovery requires explicit fixed operation lease if selected', 'AAL Phase9/malformed-response producer/approved ENTRY/default/full5/6 remain OPEN'],
    },
    'preparation_note': 'A few initial guessed reader/core/test file paths were absent; corrected using rg --files. No project/source capability absence was inferred from those path errors, no source was edited, and no inventory was called empty.',
}
path = Q / 'STORE_HEALTH_SOURCE_LEASE_PROPOSAL_E11.json'
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'source': HEAD, 'tracked_edits': 0}))
