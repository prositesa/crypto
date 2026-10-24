from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
base=root/'.cache/continuation-20261024/phase6-grok-continuation'
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
root_pins=json.loads((base/'spec-config/source-ready.json').read_text(encoding='utf-8'))['files']
pins={**root_pins,
 'src/trader_domain/brain_cli.py':'2626f97851e0169b3ad507df2c17070014c992ff82a1b19829fe6aedc50f6ec5',
 'tests/unit/brain/test_cli_parsers_grok.py':'8a3aaef6ebc7c244e363334bc27601565e0549eaa8bf6986d13568d0032267c3',
 'tests/unit/brain/test_cli_parsers.py':'147ecc33270b6035e1252bddbdbc593865d735d38c7da5c388d0eac0e7c008e9',
 'src/trader_harness/providers/grok/__init__.py':'d3bb3b7c82247ba62cc2b5bd5023ac00635bb0be01f4d689dc41df97f5d37284',
 'src/trader_harness/providers/grok/prep.py':'938dafff9912f9594166b04cf466fd43b800f44e3b483ddd1ef448d958229160',
 'tests/unit/brain/test_prep_grok.py':'b97044493180740c0286228a54dbfbb7995b00f3b2dacac03631f17904cb9c3d',
 'tests/architecture/rules/scope_brain.py':'5c2cec8d1f241dd05e47866da3a97382d4e16d53eaa609aab443501c0f53bfb7'}
assert len(pins)==13
assert git(tree,'branch','--show-current')=='kimi/p6-chatgpt-provider'
assert git(tree,'rev-parse','HEAD')=='a862bd55a893a8fe341d1f75624a3fb2a931aac7'
assert not git(tree,'diff','--cached','--name-only')
for name,sha in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha,name
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: Grok programming checkpoint on SAME PR13.
  Preserved Kimi draft continued: 13 exact source/test paths sealed (parser3/prep4/spec-config6).
  Real fixes: contradictory status refuses UNKNOWN, ambiguous multi-model attribution refuses;
  lstat-only private Grok home/auth identity checks + explicit GROK_MEMORY=0; no credential reads.
  Corrected old config controls for Grok HUMAN enable, default FALSE/other pending holds intact;
  corrected tuple-as-dict test bug and labeled argv as DERIVED recommendation, not capturedverbatim.
  Ruff/format/strictmypy are scoped PASS; native focused new/affected cases PENDING pinnedarchive.
  Existing2327Codex native evidence retained, never relabeled Grok or replayed as new credit.
  Corpus remains separately uncommitted owned mv14c_review; S09 is a real B6 dependency, NOT
  a missing enum to fabricate: no actual runner exists; AMEND6 moves decision execution to attestd.
  No captured Grok tool visibility or quota; no synthetic success, service call/account change.
  Future PC2-14 whole rendered argv prompt guard (<126976 UTF8bytes including system) remains
  required in real attestd, distinct from old MAX_ARG_BYTES physical-string spec ceiling131071.
  No Phase6/B13 acceptance or runtime readiness claimed. Phase5 fullE0 source work continues.
  Latest user quicklist audit sixitems ALREADY DONE boundedly: H4 original47 dispositions,
  R9 equality3, residual234, H3177, R14 actual3x10000, KR6foundation117. No replay/newkillcredit.
  H4 full1031 =1015causal+14equiv+2supersessions,1005distinct; sourcebinding7a64518b99 retained.
  P4 immutable97e sequentialpair75901 and properties94629 still running; final gates/merge OPEN.
'''
def update_board(text):
 for prefix,row in [
  ('| Phase 6 ChatGPT (codex_cli) provider,', '| Phase 6 B13 provider programming (Codex retained, Grok continuation) | win-naji; Codex01a16a93 ROOT / mv14c_review / handoff_audit; SAME PR13 | Grok13paths checkpoint staticPASS; new/affected native pending. Codex2327 retained; corpus/S09/B6/attestd and full Phase6 acceptance OPEN; accounts deferred by user. |'),
  ('| P4 H4 final mutation campaign |','| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT; PR9 | Original1031 dispositions CLOSED source-bound7a64518b99;1015causal+14equiv+2supersessions/1005distinct; no proof replay. Final97e pair75901/property94629 and phase acceptance OPEN. |')]:
  old=next((line for line in text.splitlines() if line.startswith(prefix)),None)
  if old:text=text.replace(old,row,1)
 return text
def change_handoff(place,extra=''):
 p=place/'docs/HANDOFF.md'
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 before=p.read_text(encoding='utf-8')
 assert 'Grok programming checkpoint on SAME PR13.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=update_board(before.replace(marker,marker+block+extra,1))
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
change_handoff(tree)
paths=[*pins,'docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=tree,check=True)
assert set(git(tree,'diff','--cached','--name-only').splitlines())==set(paths)
for name,sha in pins.items():assert hashlib.sha256(subprocess.check_output(['git','show',':'+name],cwd=tree)).hexdigest()==sha,name
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','feat(brain): continue pinned Grok parser, prep and human configuration'],cwd=tree,check=True)
head=git(tree,'rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','kimi/p6-chatgpt-provider'],cwd=tree,check=True)
assert not git(root,'diff','--cached','--name-only')
change_handoff(root,'  Published PR13 programming source checkpoint '+head+'; corpus draft is preserved separately.\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
assert git(root,'diff','--cached','--name-only')=='docs/HANDOFF.md'
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record Grok source checkpoint and completed quicklist evidence'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
receipt={'head':head,'canonical_head':git(root,'rev-parse','HEAD'),'files':pins,'native':'PENDING_PINNED_ARCHIVE','phase_acceptance':False,'corpus':'SEPARATELY_OWNED_UNCOMMITTED_NOT_INCLUDED','review_debts':['actual B6/attestd runtime','S09 tool visibility','PC2-14 whole-rendered-prompt guard']}
with (base/'programming-checkpoint.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
print(json.dumps(receipt),flush=True)
