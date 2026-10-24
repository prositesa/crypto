from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
base=root/'.cache/continuation-20261024/final-publication-docs-audit/current-97e-4bcd'
old='97e636807182ccfc19058232b848c98509e4faf6'
incoming='4bcd19ced51945ddae461eb38c4cd316b3a4ccdf'
docs=['docs/HANDOFF.md','docs/spec/readme-answers.md']
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'rev-parse','HEAD')==old
assert git(root,'rev-parse','HEAD')==incoming
assert not git(tree,'status','--porcelain=v1')
assert not git(root,'diff','--cached','--name-only')
assert 'docs/HANDOFF.md' not in git(root,'diff','--name-only').splitlines()
for name,sha in {
 'resolution-receipt.json':'ad03a279c36903a9dabe0cf95bfdc4fec33217516d5cd04d12c645796e3f902e',
 'proposed-HANDOFF.md':'474c328365fa4f66eef5d52bc413d671e52847fa9607f0a959bea9ee61fbdde1',
 'proposed-readme-answers.md':'16e9482816b20720373ef66fdd433eaaeb5be41232a0d0eabaf081eaa7d0557f',
 'verify_after_merge.py':'658ac84c68f3c5ef44a636a31e6d0011a437e676e171a76182833a601171f26d',
}.items():assert hashlib.sha256((base/name).read_bytes()).hexdigest()==sha,name
assert (base/'proposed-readme-answers.md').read_bytes()==(root/docs[1]).read_bytes()
expected=(base/'PR9-non-doc-tree.txt').read_bytes()
assert hashlib.sha256(expected).hexdigest()=='8d99ef0998f91fabb55a9b968e64a272e24217bb049d47bf3c4ea0d3224c3700'
archive=root/'.cache/continuation-20261024/linux-archives/P4-CLOSE-97E'
pair=json.loads((archive/'sequential-final-pair/state.json').read_text(encoding='utf-8'))
assert pair['head']==old
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: canonical decisions integrated into Phase4 PR9 docs only.
  Ordinary merge preserves both parents and ALL1277 other tracked mode/blob/path entries exact97e;
  current Kimi/Phase6 provider rows and four human decision blocks retained, natural-finish answer
  exact once. No code/test/config/source evidence changed; no routine checks repeated for docs.
  OldDDDpair BOTH FINISHED NATURALLY with no stop: V1logb6e8391f (A33439PASS/22FAIL;B-9/noreport),
  V2log80e6ccf9 (B33439PASS/22FAIL;A-9/noreport). Same17new original findings retained. Near4GiB
  RSS is measured, cause UNKNOWN; no falseOOMdiagnosis/green. A70thoroughwalltimeout remains0
  actualnumericcredit. Newcatalog direct/native/PAPERSIM7PASS log56920a4b; source1279unchanged.
  Source97e sequential authoritative pair launched session75901; first P4-CLOSE-V1, second
  P4-CLOSE-V2 launches ONLY iffirst actualGREEN. State linux-archives/P4-CLOSE-97E/sequential-final-pair/state.json.
  Actual37property single-worker orchestrator session94629; state linux-archives/P4-CLOSE-97E/
  P4-THOROUGH37/state.json; each official singleproperty preserves own raw/counts/sourcepins.
  P01 actual10000PASS/0FAIL/0INVALID native1PASS log2af94daa; not settings-only credit. Three
  originalR14 terminal10k proofs qualified f4d1a0d9 and excluded, notrerun. New jobs neverautoretry.
  Root accepted qualified1005/1031 source binding to97e receipt7a64518b;0newmutationexecutions/
  0newcredit. Impact8875e83b +97eaddendum7a5641ab, originalprimaryASTsexact. ARM1102/public56
  historical qualified proofs retained; oldsource labels unchanged. OPEN tracked report records
  actual public REJECTED1,147.2s,weight56/expectedbelow40miss, no LIVE/productionreadinessclaim.
  NEXT consume actual finalpair+37terminalstats, finalintegratedbatch/report/5booleanphaseAPI;
  verify expectedPRhead/sourcebindings then agentready/mergePR9, synccanonical/sharedmemory.
  ResolvePR10after9: ordinarymainmerge, preserve12uniqueownfiles/native117, HANDOFFresolution,
  finalsourcegate thenverifiedagentmerge. No fullKR6 scope creep. Preserve KimiPR13. Phase4OPEN.
'''
done=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',incoming],cwd=tree,text=True,capture_output=True,encoding='utf-8')
with (base/'actual-ordinary-merge.log').open('x',encoding='utf-8') as f:f.write(done.stdout+done.stderr)
assert done.returncode in (0,1),done.stdout+done.stderr
conflicts=set(git(tree,'diff','--name-only','--diff-filter=U').splitlines())
assert conflicts==set(docs),conflicts
p=tree/docs[0]
text=(base/'proposed-HANDOFF.md').read_text(encoding='utf-8')
marker=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
assert 'canonical decisions integrated into Phase4 PR9 docs only.' not in text
text=text.replace(marker,marker+block,1)
heading='## ملخص للمستخدم (Arabic summary for the user)'
summary_start=text.index(heading)+len(heading)
first=next(line for line in text[summary_start:].splitlines() if line.startswith('- '))
summary='- 2026-10-24: إصلاحات المرحلة4 نجحت في فحوص Linux المحددة؛ بوابتا الإغلاق بالتتابع وإحصاءات10000 للخصائص المتبقية جارية. الفحصان القديمان انتهيا حمراء طبيعيًا، وأدلة العمل السابق محفوظة. المرحلة مفتوحة حتى القبول والدمج.'
text=text[:summary_start]+text[summary_start:].replace(first,summary,1)
p.write_text(text,encoding='utf-8',newline='\n')
(tree/docs[1]).write_bytes((base/'proposed-readme-answers.md').read_bytes())
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*docs],cwd=tree,check=True)
assert not git(tree,'diff','--name-only','--diff-filter=U')
assert set(git(tree,'diff','--cached','--name-only').splitlines())==set(docs)
staged=git(tree,'write-tree')
rows=subprocess.check_output(['git','-c','core.fsmonitor=false','ls-tree','-r',staged],cwd=tree).splitlines()
non_docs=b'\n'.join(row for row in rows if row.split(b'\t',1)[1].decode() not in docs)+b'\n'
assert non_docs==expected
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: reconcile current user decisions and shared phase4 publication status'],cwd=tree,check=True)
head=git(tree,'rev-parse','HEAD')
assert git(tree,'rev-parse','HEAD^1')==old and git(tree,'rev-parse','HEAD^2')==incoming
verify=subprocess.check_output(['C:/Python314/python.exe','-I',str(base/'verify_after_merge.py'),head],cwd=root,text=True,encoding='utf-8')
with (base/'actual-post-merge-verification.json').open('x',encoding='utf-8') as f:f.write(verify)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
p=root/docs[0]
before=p.read_text(encoding='utf-8')
marker=next(line for line in before.splitlines() if line.startswith('## Now ('))+'\n'
assert p.read_text(encoding='utf-8')==before
p.write_text(before.replace(marker,marker+block+'  PR9 docs-only merge '+head+'; canonical keeps its source until verified main publication.\n',1),encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',docs[0]],cwd=root,check=True)
assert git(root,'diff','--cached','--name-only')==docs[0]
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: track final phase4 gate and per-property jobs after decision merge'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
canonical=git(root,'rev-parse','HEAD')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_text(encoding='utf-8')
assert 'Canonical decision merge on97e (Codex01a16a93)' not in before
assert memory.read_text(encoding='utf-8')==before
memory.write_text(before.rstrip()+'\n\n## Canonical decision merge on97e (Codex01a16a93)\n'+block+'\nPR9 '+head+'; canonical '+canonical+'.\n',encoding='utf-8',newline='\n')
with (base/'actual-merge-receipt.json').open('x',encoding='utf-8') as f:
 json.dump({'head':head,'canonical':canonical,'source_gate_head':old,'both_parents':[old,incoming],'unchanged_other_tracked_entries':1277,'non_docs_tree_sha256':hashlib.sha256(non_docs).hexdigest(),'repeated_source_checks':False,'phase4':'OPEN','jobs':{'sequential_pair':75901,'properties37':94629}},f,indent=2)
print(json.dumps({'head':head,'canonical':canonical,'other1277entries':'EXACT97e','phase4':'OPEN'}),flush=True)
