from pathlib import Path
import subprocess,json,hashlib,zipfile
canon=Path('C:/Users/NSDAA/CRYPTO')
repo=canon/'.claude/worktrees/p6-closure-01a20b61'
area=canon/'.cache/integration/p6-journal-read-01a20b61'
head='ab10e9b20e18c95ef0544f9dfc33eb60fcac7001'
base='a8b22822cfa3630d2125beb10d41a0a3cc366dfb'
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args): return subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('rev-parse','HEAD')!=head or git('status','--porcelain') or git('diff','c4e88a3f0a3bd029b1b2725388613bdc55d39c7c','HEAD','--','src','tests'): raise RuntimeError('Preserve unexpected source or carrier changes')
results={leg:read(canon/'.cache/integration/qualifications'/f'P6-JOURNAL-AB10-{leg}'/'result.json') for leg in ['A','B']}
for leg,result in results.items():
 if result['head']!=head or result['base']!=base or result['identity']!='PROVEN_CLEAN_AND_UNCHANGED' or result['exit']!=0 or result['worktree_removed'] is not True or Path(result['frozen']).exists() or result['status']!=('GREEN' if leg=='B' else 'NOT_REQUIRED'): raise RuntimeError('Exact terminal qualifying result not proved')
 if sha(Path(result['archive']))!=result['archive_sha256']: raise RuntimeError('Archive SHA mismatch')
 with zipfile.ZipFile(result['archive']) as z:
  if z.testzip() is not None: raise RuntimeError('Archive CRC mismatch')
  if leg=='B':
   matches=[n for n in z.namelist() if n.startswith('linux-gate/') and n.endswith('/summary.json')]
   if len(matches)!=1: raise RuntimeError('Exact one Linux summary required')
   summary=json.loads(z.read(matches[0]))
receipt=read(canon/'.cache/integration/receipts/P6-JOURNAL-AB10-B.json')
if receipt['state']!='TERMINAL' or receipt['identity']!='PROVEN_CLEAN_AND_UNCHANGED' or receipt['exit']!=0 or summary['head']!=head or summary['verdict']!='GREEN': raise RuntimeError('Official terminal Linux B receipt required')
report=summary['steps']['pytest-B']['report']
if set(report['outcomes'])!={'passed'} or report.get('failures'): raise RuntimeError('Inspect any actual nonpassing outcome before docs')
passed=report['outcomes']['passed']
seconds=summary['steps']['pytest-B']['seconds']
a_sha=results['A']['archive_sha256']; b_sha=results['B']['archive_sha256']
mutation=read(canon/'.cache/integration/diagnostics/MUT-P6-JOURNAL-DEADLINE-B/mutation-proof.json')
mut_archive=read(canon/'.cache/integration/diagnostics/MUT-P6-JOURNAL-DEADLINE-B/archive-proof.json')
review=area/'independent-review.json'
if sha(review)!='3f085b33d3a3a31574366d78e5eb57486f6571214fb3237a5508b069a25aaf84' or read(review)['status']!='SOURCE_CLOSED_0': raise RuntimeError('Preserve unexpected source review')
p=repo/'docs/HANDOFF.md'; s=p.read_text(encoding='utf-8')
line=f'- **P6-SOURCE7-BOUNDARY-CLOSED-20261124:** exactab10e9b20e18c95ef0544f9dfc33eb60fcac7001 / reviewed prod15021 source unchanged: official full pre-gate strictMypy8/fence0/shim0 GREEN, tool-selected23-path affected B GREEN{passed} (pytest-B step{seconds}s), archive{b_sha}; official I/O-A NOT_REQUIRED empty scope, archive{a_sha}; both PROVEN_CLEAN_AND_UNCHANGED, terminal and owned freezes removed. Genuine deadline mutant25a62765 RED2 at retained one-row bound1343 (13 instead of1, original exception identities preserved), byte-verified eight-file archivee72bf9e34702fac12484c587b8b4a10c841523ec4601c5f241c2cd61db924722; remote never-merge retained, owned mutant/freeze removed. Same independent Source7 CLOSED0 provenance3f085b33; profile/native numbers remain fixture observations only. No genuine test retired, no production edit in this finishing task; docs/seven-source custody returns to Root, Docker0/native0. Whole-phase/default/native acceptance, final train and release/deploy remain Root obligations.\n\n'
s=s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1)
p.write_text(s,encoding='utf-8')
p=repo/'docs/evidence/phase-6/report.md'; s=p.read_text(encoding='utf-8')
s=s.replace('Integrated source review is CLOSED0 as recorded by Root.','Integrated source review is CLOSED0; exact byte provenance is `.cache/integration/p6-journal-read-01a20b61/independent-review.json`, SHA256 `3f085b33d3a3a31574366d78e5eb57486f6571214fb3237a5508b069a25aaf84`. This is the same reviewer/review, recorded at its actual creation UTC; the historical original review timestamp is unrecovered, with no invented earlier timestamp.',1)
s=s.replace('The genuine per-row-abort mutant and exact changed-source full pre-gate/B/I/O-A remain open; these measurements give no whole-phase/default/native acceptance.','The genuine per-row-abort mutant and changed-source affected qualification are recorded below; these measurements give no whole-phase/default/native acceptance.',1)
s+=f'''\n\n## Source7 exact changed-source qualification and deadline mutant\n\nOfficial qualifier source `ab10e9b20e18c95ef0544f9dfc33eb60fcac7001` is a docs-only successor of corrected-test c4, with the same reviewed production15021 source. Against pinned base `{base}`, full pre-gate is GREEN (strict Mypy8, fence net_new0/shim0). Its complete tool-selected23-path affected B, including architecture, brain consumers, integration loopback and all unit/service importers, is GREEN{passed}; the official pytest-B step took{seconds}s. Receipt state is TERMINAL/PROVEN_CLEAN_AND_UNCHANGED; byte-verified archive SHA256 `{b_sha}`. The official A run on that same exact source returns NOT_REQUIRED with an empty reachable added-file-I/O scope, archive SHA256 `{a_sha}`. No manually guessed A selector was substituted; baseline qualifying A3428 above remains its original-source evidence. Both exact clean detached frozen worktrees were removed by the official workflow.\n\nSemantic mutant `{mutation['head']}` removes only both actual `accounts._aborting_rows` per-row abort calls. Unchanged c4 `test_abortable_book_propagates_same_error_at_verified_row_frontier[ValueError]` and `[RuntimeRefusedError]` both fail at `tests/unit/brain/test_admin_accounts.py:1343`: the original exception object assertion passes first, then the observed scan has13 rows instead of the required first row. This is a genuine deadline frontier failure, not Code/DATA authentication or an infrastructure failure; the runner's zero-pass finding is supplemental to those two actual assertions. Linux x86 DIAG label `MUT-P6-JOURNAL-DEADLINE-B` is non-qualifying RED2. Original raw stdout SHA256 `{mutation['raw_stdout_sha256']}`; exact product patch SHA256 `{mutation['patch_sha256']}`.\n\nThe mutant remains remote-verified on `codex/mut-p6-journal-abort-01a20b61-never-merge`. Official finishing archived all8 diagnostic/Linux/proof/patch files with byte/census/CRC checks, SHA256 `{mut_archive['archive_sha256']}`; the exact terminal clean detached head, owned lock, no active receipt markers and no nested work were verified before ordinary owned freeze and mutant-worktree removal. Canonical proof is `.cache/integration/diagnostics/MUT-P6-JOURNAL-DEADLINE-B/mutation-proof.json`. No genuine test was retired and no product source changed in this finishing task. This closes the bounded Source7 affected x86/read-profile/deadline-proof boundary; whole-phase E2E/default/native acceptance, remaining dependencies, final train, release and deployment remain open.\n'''
p.write_text(s,encoding='utf-8')
p=repo/'docs/spec/mistakes-ledger.md'; s=p.read_text(encoding='utf-8')
s=s.replace('Changed-source full behavioral qualification remains pending.',f'Changed-source exactab10 official full pre-gate GREEN and tool-selected23-path B GREEN{passed}, archive{b_sha}; official A NOT_REQUIRED empty scope, archive{a_sha}. Both clean unchanged terminal freezes were removed; original baseline A3428 stays baseline evidence. No phase/native/default closure is inferred.',1)
s=s.replace('Keep the one-row deadline semantic mutation and full changed-source qualification explicit until their own terminal proof.',f'One real semantic mutant25a62765 removes both per-row abort calls and is killed by these same2 cases at the retained one-row assertion1343 (13 observed instead of1), after same-exception identity passes. Official full eight-file byte/CRC archivee72bf9e34702fac12484c587b8b4a10c841523ec4601c5f241c2cd61db924722 and patcha150d385 preserve raw proof; never-merge ref remains, verified owned temporary work removed. Exactab10 affected B GREEN{passed} closes changed-source qualification; A is officially NOT_REQUIRED, not an invented pass. Actual durable/abort controls remain; no genuine tests retired.',1)
p.write_text(s,encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','docs(p6): close verified journal affected qualification evidence','--push','HEAD:claude/p6-canary','docs/HANDOFF.md','docs/evidence/phase-6/report.md','docs/spec/mistakes-ledger.md'],check=True,encoding='utf-8')
final_head=git('rev-parse','HEAD')
delivery={'component':'Phase6 Source7 verified-journal consumers','carrier_head':final_head,'qualified_head':head,'base':base,'reviewed_source':'15021c0db7fd05561770e19679078a1fb6eb31d5','review_sha256':sha(review),'production_source_changed_by_finishing_task':False,'genuine_tests_retired':[],'profile_reconciliation_sha256':sha(area/'journal-metrics-reconciliation.json'),'qualification':results,'B_outcomes':report['outcomes'],'mutant':mutation,'mutant_archive':mut_archive,'phase_acceptance':False,'native_acceptance':False,'default_acceptance':False,'docker_slots_occupied':0,'native_jobs':0,'custody_returned_to':'/root'}
(area/'SOURCE7-DELIVERY.json').write_text(json.dumps(delivery,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'carrier_head':final_head,'delivery_sha256':sha(area/'SOURCE7-DELIVERY.json'),'B_passed':passed,'B_step_seconds':seconds,'B_archive':b_sha,'A_status':'NOT_REQUIRED','A_archive':a_sha}),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','scripts/sync_state.py','sync'],cwd=repo,check=True,encoding='utf-8')
