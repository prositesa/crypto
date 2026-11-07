from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'
Q=ROOT/'.cache/p6-full-closure/p5-paper-model-keys-20261107'
claim=json.loads((Q/'CLAIM.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()==claim['base']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK)
(Q/'PRE_SOURCE_COORDINATION_PREFLIGHT.json').write_text(json.dumps({'initial_result':'STOPPED_BEFORE_BRANCH_DOCUMENT_WRITE_OR_SOURCE','cause':'Inherited source uses top Now and Task/Owner/Current status, not canonical main exact heading. No product code changed.','original_helper':'claim_paper_keys_and_admin_factory.py','fix':'Fresh bounded heading/table inspection, adapt exact existing top Now/table and English summary; preserve every other source byte.'},indent=2)+'\n',encoding='utf-8')
path=WORK/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
body=('Root exclusively owns the seven exact paths in p5-paper-model-keys-20261107/CLAIM.json, original E15 five model settings only; '
      'plan a370c679 and actual PaperSettings v1 consumed types/constraints qualified. '
      'Branch codex/p5-paper-model-keys starts edbad2cc14; no product changes yet. '
      'H/NEVER, original defaults and unsupported-v1 refusal remain; no guessed financial/authority/issuer input. '
      'Next: sync, source/default/export/evidence, whole affected checks, independent review, SAME PR134 integration.')
anchor='## Now\n\n';table='| Task | Owner | Current status |\n| --- | --- | --- |\n'
assert text.count(anchor)==1 and text.count(table)==1
text=text.replace(anchor,anchor+'- **P5 E15 PAPER model key producer CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| P5 E15 PAPER model key producer | Root01a187fc / win-naji | '+body+' |\n',1)
summary='## Summary for the user\n\n';assert text.count(summary)==1
text=text.replace(summary,summary+'- ROOT استلم تسجيل إعدادات PAPER الخمسة الأصلية فقط؛ لم يُعدل المنتج بعد، ولا قبول للمراحل.\n',1)
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','docs: claim exact five E15 PAPER model settings before source'],cwd=WORK,check=True)
subprocess.run(['git','push','-u','origin',claim['branch']],cwd=WORK,check=True)
print('Exact inherited-format branch claim committed and pushed; source untouched.',flush=True)
