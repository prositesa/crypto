"""Preserve the existing project handoff/memory at the user's requested pause."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path(__file__).resolve().parents[3]
latest = '''LATEST 2026-10-19 (USER-REQUESTED PAUSE during R10): same original win-naji/main,
Codex session 01a152f4-fc87-7002-8889-bb65035d810f, same chunk-B claim/shared memory.
User is returning home and will reconnect. All helpers stopped, no long jobs running.
R8/R9 COMPLETE, accepted receipts reused: R8 Docker21172/leg; R9 source0e51dc8c,
Docker21636/leg and Linux142=130 genuine kills+12 proved equivalents/no kill credit.
Prior RED/INFRA/native selector-gap receipts retained. Whole project incomplete.
R10 DRAFT ONLY: raw evaluator gates, independent verifier, GateReport, canonical
keyed input rows/consumption, GuardOrigin/activation/mapping facts, atomic virtual
paper_guard_snapshot -> (GuardFacts,GuardOrigin), canonical full PaperAccount hash.
Root just upgraded entry_case/family_case with explicit test GatePolicy/mappings/
atomic origin; final fixture edits NOT tested. New gate/property/family/verifier tests
are preserved. Static component checks passed except known unsorted ceiling imports;
verifier last fixture edit had format only. FIRST verifier pytest58FAILED/1PASSED:
_case attempts APPROVED with a CLOSED gate report; no R10 GREEN or acceptance.
NEXT after resume: inspect actual evaluate_gates codes, finish real positive fixtures
(including management/LIVE/additional mappings), run one baseline then focused tests.
Verifier still needs global P5 withdrawal-True closure and continuous TradFi open
horizon past preclose cutoff. retimed_entry_case NOT implemented, replay integration
NOT created. Rebuild all raw metadata and own virtual guard/origin at replay UTC;
keep original quality judgment times. Then contract/hash/determinism/mutation/gate.
No valid current-generation withdrawal exception producer exists: ON fails closed;
do not infer validity from latest read time. R11/SI1/MV2/Kraken debts remain explicit.
Read latest docs/HANDOFF.md Now and .cache/p4-impl/R10/pause-checkpoint.json before
resuming. Source/docs main; evidence/THIS existing memory sync-state. No new lane,
checkout or provider memory. Router auto_deploy=false until explicit home/connected
notice and normal deploy checks. No router payload/deploy or real-money activation.

'''

if '--memory' in sys.argv:
    memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
    path = memory / 'MEMORY.md'
    current = path.read_text(encoding='utf-8')
    start = current.index('LATEST 2026-10-19 (')
    end = current.index('Shared by Claude, Codex and Gemini', start)
    path.write_text(current[:start] + latest + current[end:], encoding='utf-8', newline='\n')
    path = memory / 'project_ai-trader-desktop.md'
    current = path.read_text(encoding='utf-8')
    marker = '## Current R9 verification checkpoint (2026-10-19, Codex win-naji)\n'
    start = current.index(marker)
    end = current.index('\n## ', start + len(marker))
    replacement = '## Current R10 paused checkpoint (2026-10-19, Codex win-naji)\n' + latest
    path.write_text(current[:start] + replacement + current[end:], encoding='utf-8', newline='\n')
    print('Updated the SAME two existing Claude project memory files in place.')
else:
    paths = [
        'docs/HANDOFF.md', 'docs/spec/readme-answers.md',
        'src/trader_domain/risk_ceilings.py', 'src/trader_domain/risk_evaluate.py',
        'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_verdict.py',
        'src/trader_domain/risk_verify.py', 'tests/unit/risk/engine_support.py',
        'tests/unit/risk/family_support.py', 'tests/unit/risk/gate_support.py',
        'tests/unit/risk/test_engine_family_gates.py',
        'tests/unit/risk/test_engine_gate_properties.py',
        'tests/unit/risk/test_engine_gates.py', 'tests/unit/risk/test_verify_gates.py',
        'tests/unit/risk/test_verify_independence.py',
    ]
    receipt = {
        'status': 'PAUSED_BY_USER', 'task': 'P4-R10', 'accepted': False,
        'machine': 'win-naji', 'session': '01a152f4-fc87-7002-8889-bb65035d810f',
        'checkout': str(root), 'branch': 'main', 'running_jobs': [],
        'prior_head': subprocess.check_output(['git','rev-parse','HEAD'], cwd=root, text=True).strip(),
        'source_files_sha256': {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in paths},
        'verification': {
            'r8': 'ACCEPTED; reuse Docker run-0003',
            'r9': 'ACCEPTED at0e51dc8c; reuse Docker run-0002 and Linux142 reviewed run-0002',
            'r10_first_verifier': {'junit': 'verifier-first.xml', 'failed': 58, 'passed': 1,
                'cause': 'Positive _case receives closed raw GateReport then constructs APPROVED; diagnose real codes',
                'covers_latest_root_fixture_edits': False},
            'r10_full_gate': 'NOT_RUN', 'r10_mutations': 'NOT_RUN', 'r10_replay': 'NOT_IMPLEMENTED',
            'root_latest_fixture_upgrade': 'NOT_TESTED',
            'static': 'Component passes described in HANDOFF; ceiling unsorted imports known, latest verifier fixture not lint/type rerun',
        },
        'next_step': 'Read HANDOFF Now, finish positive fixtures/source contracts, inspect actual raw gate codes; one baseline then focused R10 tests. Do not weaken gates or fabricate good facts.',
        'remaining': ['verifier global P5 withdrawal True', 'verifier continuous TradFi open horizon',
            'retimed_entry_case with real rebuilt virtual origin', 'replay integration',
            'normalization/hash/determinism contracts', 'remaining held-quality/metadata/source controls',
            'R10 mutation catalogue and Docker gate', 'R11/SI1/MV2/Kraken integration debt'],
        'router': {'auto_deploy': False, 'deployed': False, 'resume_condition': 'User explicitly confirms home/connected; normal deploy checks'},
        'memory': 'Existing Claude MEMORY.md and project_ai-trader-desktop.md IN PLACE, same sync-state:claude-memory mapping',
    }
    path = root / '.cache/p4-impl/R10/pause-checkpoint.json'
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Saved R10 incomplete pause receipt and15 source/doc hash pins.')
