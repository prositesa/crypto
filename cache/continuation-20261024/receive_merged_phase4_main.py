from pathlib import Path
import hashlib
import json
import subprocess
import io
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/continuation-20261024/phase4-acceptance-97e'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git('status','--porcelain=v1')
subprocess.run(['git','-c','core.fsmonitor=false','fetch','origin','main'],cwd=root,check=True)
main=git('rev-parse','origin/main')
assert main=='bcdf167c247d69bc2fe3efba9015a9eb42b021dc',main
manifest=json.loads((root/'.cache/continuation-20261024/linux-archives/P4-CLOSE-97E/manifest.json').read_text(encoding='utf-8'))
allowed={'docs/HANDOFF.md','docs/spec/readme-answers.md','docs/evidence/phase-4/report.md'}
diff=git('diff','--name-only','c7533427e7f18b4a7488917b43c71e6bc46a9613',main).splitlines()
assert not set(diff)-allowed,diff
before=git('rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','merge','-q','--ff-only','origin/main'],cwd=root,check=True)
assert git('rev-parse','HEAD')==main
assert set(git('ls-files').splitlines())==set(manifest['files'])
raw=subprocess.check_output(['git','-c','core.fsmonitor=false','archive','--format=zip',main],cwd=root)
normalizations=[]
with zipfile.ZipFile(io.BytesIO(raw)) as z:
 for name,digest in manifest['files'].items():
  blob=z.read(name)
  if name not in allowed:assert hashlib.sha256(blob).hexdigest()==digest,name
  live=(root/name).read_bytes()
  if live!=blob:
   assert live.replace(b'\r\n',b'\n')==blob,name
   normalizations.append(name)
 assert hashlib.sha256(z.read('docs/evidence/phase-4/report.md')).hexdigest()=='bfbf2b5c7530b6d2685fe1f3d3ff4f852ae7655ba9f0e78b28d56e38d7327eb1'
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
receipt={'PR':9,'merged':True,'main':main,'reviewed_head':'c7533427e7f18b4a7488917b43c71e6bc46a9613','canonical_before_this_verification':before,'canonical_received':main,'nondoc1276_Git_entries_exact97e':True,'working_tree_CRLF_only_normalizations':normalizations,'no_files_rewritten_for_normalization':True,'main_vs_reviewed_differences':diff,'phase_exit_sha256':'6e889b8635f2adac23dec26f5a34a1060eb1edeb74d8ea94a7db9ba4966cf1f6'}
with (out/'main-merge-verified.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
print(json.dumps({**receipt,'working_tree_CRLF_only_normalizations':len(normalizations)}),flush=True)
