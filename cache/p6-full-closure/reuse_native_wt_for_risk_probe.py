import json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8');ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO');E=ROOT/'.cache/p6-full-closure/arm-cold-risk-diagnostic-20261101'
def git(*a):return subprocess.check_output(['git',*a],cwd=WT).decode().strip()
assert not git('status','--porcelain') and git('rev-parse','HEAD')=='7a9935d99788310ea1625830bb2f75936e093813'
subprocess.run(['git','merge-base','--is-ancestor','HEAD','origin/claude/p6-attestd-runkinds'],cwd=WT,check=True)
name='refs/heads/codex/p6-native-validation-retained';exists=subprocess.run(['git','show-ref','--verify','--quiet',name],cwd=WT).returncode
assert exists in (0,1)
if exists==1:subprocess.run(['git','branch','codex/p6-native-validation-retained','HEAD'],cwd=WT,check=True)
assert git('rev-parse',name)=='7a9935d99788310ea1625830bb2f75936e093813'
subprocess.run(['git','switch','-c','codex/p5-arm-risk-diagnostic','origin/main'],cwd=WT,check=True)
(E/'managed-worktree-reuse.json').write_text(json.dumps({'worktree':str(WT),'old_detached_head':'7a9935d99788310ea1625830bb2f75936e093813','old_head_already_ancestor_of_remote_current_PR48':True,'retained_anchor':'codex/p6-native-validation-retained','new_branch':'codex/p5-arm-risk-diagnostic','new_base':git('rev-parse','HEAD'),'ignored_files_not_deleted':True,'new_memory_or_project':False},indent=2)+'\n',encoding='utf-8');print(json.dumps({'branch':git('branch','--show-current'),'base':git('rev-parse','HEAD'),'old_saved':True}))
