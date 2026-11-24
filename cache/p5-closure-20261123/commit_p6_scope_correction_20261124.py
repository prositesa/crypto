"""Commit the measured partial-lease repair with its automated pre-apply guard lesson."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124/p6-prerequisite-19'
repair = area / 'public-scope-correction'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('c', canon / '_wf/codex-01a20b61/checked_commit.py')
before = '30b9211b9bba0162f1fcb179df5a1dbf6ede08f6'
assert guard.git(root, 'rev-parse', 'HEAD') == before
server = 'src/trader/sys/service/server.py'
assert guard.git(root, 'diff', '--name-only').splitlines() == [server]
assert all(row['exit'] == 0 for row in json.loads((repair / 'static.json').read_text(encoding='utf-8')))
assert hashlib.sha256((root / server).read_bytes()).hexdigest() == 'f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a'

path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
note = ('- **P5-P6-PUBLIC-PARTIAL-LEASE-CORRECTION-20261124:** Actual30b fullPG RED95errors/9files, no Linux leg; clean unchanged archivecb854e276b0bb0150a6146e5e89be0223fd633f038be1b50a09169de132a9e5a, '
        'owned freeze removed. Originalcomplete95-line Mypy report bytecopied under PG-P5-P6-19-30b921/complete-mypy-report; console was truncated. '
        'Same integrated review30b RED F3/F4 report0ed681fd; prior1b6 C0a713 archived unchanged. Root made a scope error: exact19 path/blob pins were accepted without reapplying earlier public-only Brain suffix boundary. '
        'Whole e920 server brought unreleased CurrentStatusOwner/privateSTATUS and missing brain_current_status import. Correction reuses EXACT already-approved publicR3 f50194f2/reviewe2652be9, '
        'with entire Brain suffix byte-identical to original950/base8281cd99; remaining18 prerequisite files unchanged. AST/Ruff/format2 GREEN, no new runtime. '
        'Automated public_scope_guard now refuses actual30b UNRELEASED_BRAIN_SUFFIX and accepts exactR3; adopt_p6_bounded_19 checks it BEFORE any apply. '
        'F4 remains real: public trade_display/trade_page_budget/health_wire request-detail ABI, actual MarketHub public API and HubParts.display_rest are absent. '
        'No Any/cast/fake default, private dependency workaround or protocol weakening. P6 owner requested exact existing ready public dependency closure/fixture3; no new mapping lane. '
        'Source assembly remains WIP/unqualified, all18 OPEN. Independent Core da9 source/scripts equal1b6, new original-clock budget observer only; Root DIAG-P5-TX2-BUDGET-da9cb6-B is active separately on frozen da9, no native.\n\n')
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
lines = text.splitlines(keepends=True)
idx, = [i for i, line in enumerate(lines) if line.startswith('| P5-BOUNDED-P6-PREREQUISITES-19-20261124 |')]
lines[idx] = ('| P5-BOUNDED-P6-PREREQUISITES-19-20261124 | Root Codex01a20925 / win-naji | Actual30b staticRED95/9 and reviewRED F3/F4. '
              'Corrected server to EXACT approved publicR3f501/Root950private suffix;18 others remain590 exact. Automated before-apply private-boundary guard actualbadRED/goodPASS. '
              'Public dependency closure/fixture3 requested from existingP6 readycohort; new source WIP/no Linux/native/phase acceptance. |\n')
idx, = [i for i, line in enumerate(lines) if line.startswith('| Phase5 full closure |')]
lines[idx] = ('| Phase5 full closure | Root Codex01a20925 / win-naji | Financial/protection1b6 C0a713 component held. New P6 prerequisite assembly '
              '30b failed static95/9/reviewF3F4; private-scope mistake corrected to approved publicR3, actualpublic dependency closure remainsOPEN. '
              'Separate da9 original-consumer retained-budget diagnostic active, product1b6 unchanged; no native. Normalcover/emergency/fullgates/currentcohort/all18/merge/release/deploy OPEN. |\n')
path.write_text(''.join(lines), encoding='utf-8', newline='\n')

ledger = root / 'docs/spec/mistakes-ledger.md'
entry = ("\n\n## 2026-11-24 — Root partial server lease was lost behind a whole-file manifest\n\n"
         "Root01a20925 adopted nineteen exact released P6 file blobs but failed to reuse the earlier public-only server boundary check. The server blob also included private Brain STATUS additions: CurrentStatusOwner/installation_retired/AccountStatusReportV2/notify_startup. Its missing brain_current_status module makes import fail; other public dependencies outside the nineteen paths were absent as well. Actual clean30b full pre-gate refused95 type errors in9 files before any Linux run; same integrated review preserved F3/F4 RED0ed681fd. No main source merge or product deployment occurred. Original source30b and complete diagnostics remain.\n\n"
         "The repair reuses the exact public R3 proposal f50194f2/reviewe2652be9 already authorized by Root, proving the entire private suffix equals original950/base8281cd99. Eighteen other prerequisite files remain unchanged. Workflow public_scope_guard rejects actual bad30b with UNRELEASED_BRAIN_SUFFIX and accepts the exact approved R3; the adoption builder calls this automated guard BEFORE any apply. File-level provenance does not grant a wider hunk lease. Always enforce the recorded partial boundary and close actual import/API dependencies before a coherent-source claim. Public trade_display/trade_page_budget/health_wire, real HubParts/MarketHub APIs and fixture closure remain pending their existing owner delivery; no invented module, Any/cast, fake data or weaker protocol is a repair. The separate original-source protection budget measurement continues; no deadline or money guard is removed.\n")
ledger.write_text(ledger.read_text(encoding='utf-8').rstrip() + entry, encoding='utf-8', newline='\n')

rp = root / 'docs/evidence/phase-5/report.md'
report = rp.read_text(encoding='utf-8')
parts = report.split('\n\n')
idx, = [i for i, paragraph in enumerate(parts) if paragraph.startswith('Current checkpoint (2026-11-24):')]
parts[idx] = ('Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. Root Codex01a20925 owns closure. '
              'Financial/protection1b6 source reviewC0a713 and actual prior149PASS/13FAIL then13PASS/1FAIL diagnostics remain component/source-specific. '
              'The new nineteen-path P6 assembly30b failed full static pre-gate95errors/9files and same reviewF3/F4; no Linux or deployment was attempted. '
              'A whole server blob exceeded the public-only lease. Root restored exact authorized publicR3f50194f2 with original950 Brain suffix held and added a before-apply scope guard that rejects actual30b. '
              'Eighteen other released blobs remain exact590. Actual missing public wire/display/HubParts/MarketHub dependencies still prevent coherent-source acceptance; existing owner delivery is requested. '
              'Normal cover still has a separate real TX2 retained FULL timeout on1b6; a bounded no-new-clock observer runs independently on exact da9 with unchanged product source. '
              'Normal accepted protection/genuine emergency/current prerequisite cohort/full x86+router+container/hardening/mutations/integrated review/verified merges/release/deploy/delegated approval remain OPEN. '
              'Evidence .cache/integration/p5-continuity-20261124/p6-prerequisite-19 and .cache/integration/p5-closure-20261123/fill-protection-20261124. Historical sections do not replace the current18 exits.')
report = '\n\n'.join(parts)
report = report.replace('Current owner: Codex session01a1d35d-362d / win-naji, successor to',
                        'Current owner: Root Codex01a20925 / win-naji, successor to', 1)
rp.write_text(report, encoding='utf-8', newline='\n')
owned = [server, 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/evidence/phase-5/report.md']
assert set(guard.git(root, 'diff', '--name-only').splitlines()) == set(owned)
commit.pipeline(root, 'Fix P5 public integration scope and enforce the released Brain boundary',
                owned, 'HEAD:claude/p5-path-merge', guard.runner, expected_head=before)
head = guard.git(root, 'rev-parse', 'HEAD')
assert not guard.git(root, 'status', '--porcelain')
proof_path = area / 'adopted-source-proof.json'
old_proof = proof_path.read_bytes()
(area / 'adopted-source-proof.original-30b.json').write_bytes(old_proof)
proof = json.loads(old_proof)
proof.update(status='18_EXACT_590_PLUS_APPROVED_PUBLIC_R3_PRIVATE_950_HELD', head=head,
             scope_correction='public-scope-correction/scope-correction-proof.json',
             full_static='30b_RED95_9_PRESERVED; new public dependencies unresolved', combined_review='30b_REDF3F4_0ed681', runtime='UNRUN')
proof['paths'][server] = {'sha256': hashlib.sha256((root / server).read_bytes()).hexdigest(), 'component_review': 'e2652be9', 'private_suffix': 'EXACT950'}
proof_path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
state_path = canon / '.cache/integration/p5-continuity-20261124/current-v7.json'
state = json.loads(state_path.read_text(encoding='utf-8'))
state.update(p5_root_head=head,
             p5_bounded_prerequisites='30b staticRED95/9/reviewF3F4; now18exact590+approvedr3f501/private950held+preapplyboundaryguard. Public dependency closure stillOPEN; no coherent source/runtime credit.',
             p5_financial_review='Current30b RED0ed681F3/F4, inherited1b6 C0a713 immutable. F3 source scope corrected; F4 public cohort pending.',
             root_active_diagnostic={'session':86516,'label':'DIAG-P5-TX2-BUDGET-da9cb6-B','head':'da9cb693d0715d1a100e3a1745f3f4de4bdccb10','scope':'DIAGNOSTIC_NOT_QUALIFYING','source':'original1b6 product unchanged','terminal':False},
             next='Finish/archive original-source TX2 budget diagnostic; consume exact ready public dependency/fixture cohort fromP6, preserve private boundary, then currentintegrated gates. All18OPEN.',
             updated_utc=datetime.now(timezone.utc).isoformat())
state_path.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
for name in ('public_scope_guard.py', 'adopt_p6_bounded_19_20261124.py', 'correct_p6_public_scope_20261124.py',
             'commit_p6_scope_correction_20261124.py', 'workflow_tx2_budget_diagnostic.py'):
    (canon / '.cache/p5-closure-20261123' / name).write_bytes((root / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'head':head,'status':'SCOPE_CORRECTED_PUBLIC_DEPENDENCIES_STILL_OPEN','phase_acceptance':False}))
