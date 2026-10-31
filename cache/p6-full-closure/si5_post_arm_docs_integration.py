import hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8');ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');E=ROOT/'.cache/p6-full-closure/si5-auth-echo-remedy-20261031'
def git(*a):return subprocess.check_output(['git',*a],cwd=WT)
def run(*a):subprocess.run(['git',*a],cwd=WT,check=True)
before=git('rev-parse','HEAD').decode().strip();assert before=='8bcd814134f4498a473cfe502438cbbb6d4bc5b3';main=git('rev-parse','origin/main').decode().strip()
assert main.startswith('59db678bd') and git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
assert git('diff','--name-only',before,'--').decode().splitlines()==['docs/HANDOFF.md']
oldhand=git('show',f'{before}:docs/HANDOFF.md').decode('utf-8');followup=next(x for x in oldhand.splitlines() if x.startswith('| P5 SI5 auth helper regression followup |'))
t=git('show',f'{main}:docs/HANDOFF.md').decode('utf-8');old=next(x for x in t.splitlines() if x.startswith('| P5 SI5 session authentication echo boundary |'));new=old.replace('Fullx86gate still RUNNING frozen8bcd.','Fullx86gate still RUNNING frozen8bcd; currentmain docs-only integration preserves all2023 other Gitblobs+modes.');t=t.replace(old,new)
assert '| P5 SI5 auth helper regression followup |' not in t
i=t.index('| P5 E17 orders read SIZE slice |');t=t[:i]+followup+'\n'+t[i:]
raw=(WT/'docs/HANDOFF.md').read_bytes();(WT/'docs/HANDOFF.md').write_bytes(t.encode('utf-8'))
run('add','docs/HANDOFF.md');run('diff','--cached','--check');run('commit','-m','merge(main): record native ARM failure and preserve SI5 follow-up scope');head=git('rev-parse','HEAD').decode().strip()
assert git('diff','--name-only',before,head).decode().splitlines()==['docs/HANDOFF.md']
assert git('ls-tree','-r',before).decode().replace(next(x for x in git('ls-tree','-r',before).decode().splitlines() if x.endswith('\tdocs/HANDOFF.md')),'')==git('ls-tree','-r',head).decode().replace(next(x for x in git('ls-tree','-r',head).decode().splitlines() if x.endswith('\tdocs/HANDOFF.md')),'')
run('push','origin','HEAD:codex/si5-session-secret-echo')
(E/'post-ARM-doc-only-integration.json').write_text(json.dumps({'native_and_full_gate_source':before,'main':main,'candidate_head':head,'all2023_non_HANDOFF_blobs_and_modes_exact':True,'source185lines_exact':True,'original434_PASS_1_FAIL_and_failed_retry_preserved':True,'merge_ready':False,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'non_HANDOFF_exact':2023,'merge_ready':False}))
