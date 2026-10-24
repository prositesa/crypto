from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
base=root/'.cache/continuation-20261024/phase6-grok-continuation'
out=base/'successor-preimages'
pins={
 'src/trader/config/keys.py':'61eeeb6f0a9ac4aec1e5b9547f4f7fe73d5c951c5b1b20643fa493bfd156bbf4',
 'src/trader_domain/brain_cli.py':'86047e82472174ef632be48479741afb8d0dd1077006b3b47bd2bc31274e5f69',
 'src/trader_domain/brain_specs.py':'cd5c93d19fac1051c80cac67a9b416320a93f676a54fa0d35068c2415217aa73',
 'tests/unit/brain/test_specs.py':'5d857e47d133fd4f489a42374e95a75473b48b0359ee1dd1be663c36179315fa',
 'tests/unit/brain/test_cli_parsers_grok.py':'832b2fbd7bd6b8b24c93e335b80483dcc6543fd55f17896564c069bd0d404469',
 'tests/unit/brain/test_specs_grok.py':'0129b86c3093c30f44aa8f23ba25a1114e5e0fb81dd2dd81c9b5ae4345e82d69',
}
owners={
 'mv14c_review':['src/trader_domain/brain_cli.py','tests/unit/brain/test_cli_parsers_grok.py','tests/unit/brain/test_cli_parsers.py'],
 'ROOT':['src/trader_domain/brain_specs.py','src/trader/config/keys.py','tests/unit/brain/test_specs.py','tests/unit/brain/test_specs_grok.py','tests/unit/config/test_defaults.py','tests/unit/config/test_loader_fail_closed.py','tests/unit/brain/cli_fixtures.py','tests/unit/brain/test_fixture_conformance.py','tests/fixtures/brain/README.md','tests/fixtures/brain/grok/**'],
 'handoff_audit':['src/trader_harness/providers/grok/__init__.py','src/trader_harness/providers/grok/prep.py','tests/unit/brain/test_prep_grok.py','tests/architecture/rules/scope_brain.py'],
}
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'rev-parse','HEAD')=='9fb874d37baa4fa919ad2b073c0673163583eff5'
assert git(tree,'branch','--show-current')=='kimi/p6-chatgpt-provider'
assert git(root,'rev-parse','HEAD')=='5c69d81018e128871e731c6ab8c0cebbe922b7b0'
assert not git(tree,'diff','--cached','--name-only')
assert not out.exists()
for name,sha in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha,name
out.mkdir()
with zipfile.ZipFile(out/'original-six-draft-files.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
 for name in pins:z.writestr(name,(tree/name).read_bytes())
(out/'tracked-original.patch').write_bytes(subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--binary'],cwd=tree))
refs=git(root,'for-each-ref','--format=%(refname) %(objectname)').splitlines()
wip=[]
for row in refs:
 ref,sha=row.split()
 if '/sync-wip/' not in ref or 'p6-chatgpt' not in ref:continue
 try:
  same=all(hashlib.sha256(subprocess.check_output(['git','show',sha+':'+name],cwd=root,stderr=subprocess.DEVNULL)).hexdigest()==pin for name,pin in pins.items())
 except subprocess.CalledProcessError:same=False
 wip.append({'ref':ref,'head':sha,'all_six_blobs_exact':same})
assert any(item['all_six_blobs_exact'] for item in wip),'sync WIP six-file proof unavailable; preserved archive remains, resolve before takeover'
decision='''
### 2026-10-24: complete phases 4, 5 and 6; continue Kimi's existing work

The user explicitly asks Codex to continue Kimi's unfinished Phase 6 while Phase 4 gates run,
and to finish the programming and required verification of Phases 5 and 6 alongside closing
Phase 4. Resume the existing branch/worktree/PR and preserve its uncommitted draft; this is a
direct successor instruction, not a fresh provider-specific lane or permission to repeat work.

The user knows that ChatGPT and other providers currently use different/unsubscribed accounts;
he will subscribe the configured dedicated accounts near the end of the system. Current paid
account connectivity is deferred operational setup, not a prerequisite for independent coding
or a request to repair/sign in/switch/subscribe accounts now. Preserve honest missing-capture,
NOT_SIGNED_IN and unknown-quota behavior; never invent captures, successful calls or quota
causes. Default enable, capability, credentials, output and trading gates remain fail-closed.
Required source reviews, native gates and programming acceptance still apply; deferred account
activation is stated separately and does not grant LIVE trading or paid-service expenditure.
'''
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: SUCCESSOR to Kimi kimi-p6 by direct user request.
  User now explicitly wants Phase5 AND Phase6 programming/verification complete alongside
  Phase4 closure. Current provider subscriptions/account activation deferred until systemend;
  do independent code now, preserve failclosed/missingcapture truth; no sign-in/account changes,
  fabricatedrealquota/canary, paidspend or LIVE authority. Same canonical/sharedClaude memory.
  Continue SAME PR13 kimi/p6-chatgpt-provider /.claude/worktrees/kimi-p6-chatgpt HEAD9fb874d37.
  Preserve original SIX dirty Grok files before edit: successor-preimages ZIP+patch+pins, with
  existing sync-WIP six blobs exact. No new branch/worktree/memory. Kimi source mtimes15:19-15:23
  unchanged acrossreads; latest publicsession failed16:40, no projectworker found (GUI exists,
  not inferred editing). Previous2327LinuxPASS precedesGrokwip, retained forCodex notGrokcredit.
  CLAIM disjoint P6 paths: mv14c_review brain_cli.py/test_cli_parsers_grok.py/test_cli_parsers.py.
  ROOT brain_specs.py/keys.py/test_specs.py/test_specs_grok.py +config test_defaults.py/
  test_loader_fail_closed.py; exactGrokcase updates only, otherdisabledproviders remainheld.
  handoff_audit new trader_harness/providers/grok/__init__.py+prep.py, test_prep_grok.py,
  architecture/rules/scope_brain.py. ROOT corpus tests/fixtures/brain/grok/**+brainREADME,
  cli_fixtures.py/test_fixture_conformance.py. Complete prep/capturedrequiredfixtures before
  accepting Grok own-never_true removal. Label captured vsderivedARGV precisely; no newcall.
  No source edits untilclaimcommit+sync success. ExistingCodex bytes/tests preserved where
  untouched, no full2327rerun without changedconsumerreason. Focus new/affected only, then one
  coherent finalsourcegate; existing no-per-slice-review-waits policy remains, finalbatch required.
  kr4_review READONLY Phase5 existingplans/preservedE0draft audit now, successorclaim beforecode.
  Phase4 immutable97e sequentialpair75901 +actual37property94629 continue independently;
  PR9docs3bc1572ba/other1277entries exact97e. All three phases remain OPEN until actual acceptance.
'''
heads={}
for place,branch in [(tree,'kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 docs=['docs/HANDOFF.md','docs/spec/readme-answers.md']
 assert not set(docs)&set(git(place,'diff','--name-only').splitlines())
 p=place/docs[0]
 before=p.read_text(encoding='utf-8')
 assert 'SUCCESSOR to Kimi kimi-p6 by direct user request.' not in before
 marker=next(line for line in before.splitlines() if line.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 lines=after.splitlines()
 found=False
 for i,line in enumerate(lines):
  if line.startswith('| Phase 6 ChatGPT'):
   parts=line.split('|')
   parts[2]=' win-naji; Codex01a16a93 successor to Kimi kimi-p6; SAME branch/worktree PR13 '
   parts[3]=' SUCCESSOR CLAIMED: Codex2327 native retained; originalGrok six-file WIP preserved, exact disjoint paths in Now; pending Grok prep/corpus/affected controls and final gates. '+parts[3]
   lines[i]='|'.join(parts)
   found=True
  if line.startswith('| B13 Grok '):
   parts=line.split('|')
   parts[2]=' win-naji; Codex01a16a93 successor to Kimi kimi-p6; SAME PR13 '
   parts[3]=' SUCCESSOR CLAIMED; scopes/preservedWIP in latestNow. '+parts[3]
   lines[i]='|'.join(parts)
 assert found,'existing Phase6 board claim absent'
 after='\n'.join(lines)+'\n'
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 p=place/docs[1]
 before=p.read_text(encoding='utf-8')
 assert 'complete phases 4, 5 and 6; continue Kimi' not in before
 assert p.read_text(encoding='utf-8')==before
 p.write_text(before.rstrip()+'\n'+decision,encoding='utf-8',newline='\n')
 for name,sha in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha,name
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*docs],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(docs)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','--only',*docs,'-m','docs: continue preserved Kimi work and record phases4-6 coding scope'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_text(encoding='utf-8')
assert 'Direct successor: Phase5+6 while Phase4 gates (Codex01a16a93)' not in before
assert memory.read_text(encoding='utf-8')==before
memory.write_text(before.rstrip()+'\n\n## Direct successor: Phase5+6 while Phase4 gates (Codex01a16a93)\n'+block+'\n'+decision+'\nHeads '+json.dumps(heads)+'.\n',encoding='utf-8',newline='\n')
with (out/'receipt.json').open('x',encoding='utf-8') as f:
 json.dump({'source_head':'9fb874d37baa4fa919ad2b073c0673163583eff5','heads':heads,'preserved_draft_pins':pins,'wip_refs':wip,'owners':owners,'code_release':'WAIT_SUCCESSFUL_SYNC','user_scope':'PHASE4_CLOSURE_PLUS_PHASE5_AND_PHASE6_PROGRAMMING_COMPLETE','accounts':'OPERATIONAL_ACTIVATION_DEFERRED_NOT_A_CODING_BLOCKER'},f,indent=2)
print(json.dumps({'heads':heads,'six_draft_files':'PRESERVED_BYTE_EXACT_WITH_SYNC_WIP','code_release':'WAIT_SUCCESSFUL_SYNC'}),flush=True)
