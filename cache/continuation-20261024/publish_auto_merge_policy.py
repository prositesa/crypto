from pathlib import Path
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/continuation-20261024'
out=cache/'pr-auto-merge-policy'
out.mkdir(exist_ok=True)
old='''- Pull requests (user, 2026-10-23): work under review goes to a branch and a GitHub PR into main;
  main does not get that work until the user merges the PR.'''
new='''- Pull requests (user, 2026-10-24, supersedes the 2026-10-23 user-only merge rule):
  work under review still goes to a branch and a GitHub PR into main. When the PR's actual
  scope is complete, independent review is closed and all required authoritative gates are
  GREEN on the source being merged, the responsible assistant merges it without another
  permission question. Resolve dependency order and conflicts first; never treat focused
  passes, mergeable=true or an empty CI list as whole-gate acceptance. Reuse valid evidence;
  do not repeat completed checks without a changed, failed or concretely unresolved scope.
  Preserve shared history with ordinary merge commits, verify the expected PR head at merge,
  and sync the merged result to the canonical checkout and existing shared memory. Close
  superseded PRs only after their complete changes are proven included and linked.
  The user explicitly also authorized the repository's persistent Allow auto-merge setting;
  enable GitHub auto-merge for a ready PR when supported. If the account cannot provide that
  feature, the assistant performs the same verified merge itself. Never queue unfinished
  work merely because GitHub has no required checks. This does not authorize router/LIVE.
  At session start run'''
decision='''
## 2026-10-24 — Automatically merge completed, verified pull requests

User: «عدلها على اساس اذا خلصو يندمجون هم». User separately approved the persistent
GitHub repository setting: «نعم، فعّل إعداد GitHub أيضًا».
This supersedes the previous user-only main-merge ownership rule. Assistants merge a PR
without another approval after its actual task scope, independent review and required
authoritative gates are complete and GREEN on the source being merged. Respect dependency
order, exact head identity, conflicts and preserved shared history. An empty CI list or
GitHub mergeability is not verification. Reuse valid completed checks. Enable GitHub's
Allow auto-merge when available; if unsupported, perform the verified merge directly.
Do not leave a completed PR waiting for manual user action. Prove full inclusion before
closing an obsolete/superseded PR. No gate waiver or router/LIVE deployment is authorized.
'''
now='''
- 2026-10-24, Codex01a16a93 / win-naji: USER AUTHORIZED VERIFIED AUTOMATIC MERGES.
  Latest readme-answers and AGENTS supersede old user-only main-merge instructions.
  ROOT owns this policy/update and PR closure coordination. Each completed/reviewed/GREEN
  task merges without another user question, in dependency order, preserving merge history
  and exact PR head. Empty CI and mergeable=true are not gates. Incomplete scopes remain
  explicit. Persistent Allow auto-merge also explicitly approved; actual platform result
  must be verified, never assume a successful API response changed the setting. If platform
  support is unavailable, responsible assistant performs the same verified merge directly.
  Current9open PRs:4ready-for-review only,5..12drafts; no full current-source gate accepted.
  PR5/6/7/8 exactheads are already ancestors of PR9; PR11/12 product parents included but
  their final HANDOFF commits need preserving. PR4-only tail is coordination/docs, PR10 has
  separate KR6 producer work. No source is discarded and no unverified merge was performed.
  NEXT finish claimed guard/KR12 work and required gates; merge proven ready work immediately.
'''
message=out/'policy-commit.txt'
message.write_text('docs: authorize automatic merge after complete review and required gates\n',encoding='utf-8')
records=[]
for tree,branch in [(root,'claude/project-status-remaining-dd262f'),(root/'.claude/worktrees/codex-phase4-integration','codex/phase4-integration')]:
    def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
    assert git('branch','--show-current')==branch
    assert not git('status','--porcelain=v1'), 'preserve unrelated edits before policy update'
    p=tree/'AGENTS.md'; text=p.read_text(encoding='utf-8')
    assert old in text and text.count(old)==1
    text=text.replace(old,new,1)
    # The old paragraph continues with the command after its former first sentence.
    text=text.replace('At session start run At session start run','At session start run')
    p.write_text(text,encoding='utf-8',newline='\n')
    p=tree/'docs/spec/readme-answers.md';text=p.read_text(encoding='utf-8')
    assert 'Automatically merge completed, verified pull requests' not in text
    p.write_text(text+decision,encoding='utf-8',newline='\n')
    p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
    assert 'USER AUTHORIZED VERIFIED AUTOMATIC MERGES' not in text
    p.write_text(text.replace(marker,marker+now,1),encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md'],cwd=tree,check=True)
    assert set(git('diff','--cached','--name-only').splitlines())=={'AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md'}
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    records.append({'branch':branch,'head':git('rev-parse','HEAD')})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text=memory.read_text(encoding='utf-8')
marker='2026-10-23: the user asked'
assert marker in text
memory_current='''2026-10-24 CURRENT MERGE POLICY (supersedes older historical user-only rows below):
The user explicitly requires completed PRs to merge automatically and approved the persistent
GitHub Allow auto-merge setting. The responsible assistant merges without another permission
question after scope, independent review and all required authoritative gates are GREEN on
the source being merged. Respect dependencies/conflicts, expected head and shared merge
history; empty CI or mergeable=true is not acceptance. If GitHub feature unsupported, the
assistant performs the verified merge directly. Prove full inclusion before superseded PR
closure, sync canonical checkout/cache/shared memory. No router/LIVE authorization implied.

'''
assert '2026-10-24 CURRENT MERGE POLICY' not in text
text=text.replace(marker,memory_current+marker,1)
memory.write_text(text,encoding='utf-8',newline='\n')
(out/'policy-publication.json').write_text(json.dumps({'status':'POLICY_PUBLISHED_NOT_GATE_WAIVER','commits':records,'memory_updated':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
