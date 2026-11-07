from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/protection-adjustment-lineage-preflight'
body=json.loads((Q/'TERMINAL_HANDOFF.json').read_text(encoding='utf-8'))['body']
old='P6 nonauthor production review CLOSED0 SHA681be9193888c2046b6d1bbf3d1624ae0d53c1d2e5d301187b3e3a45cd19afdd; extension to tests/terminal evidence requested before integrated delivery review closes.'
assert old in body
review=Q/'P6_INDEPENDENT_PRODUCER_TEST_EXTENSION_5D6.json'
d=json.loads(review.read_text(encoding='utf-8')); assert d['findings']==[] and d['old27_whole_test_nodes_ast_exact']
body=body.replace(old,'P6 nonauthor production+test/result review CLOSED0: production681be919 and exact extension'+hashlib.sha256(review.read_bytes()).hexdigest()+'. Source deliveryf35c2174dd6db4fc9d63b26d88323b618688e4e4 is released to SAME134; bounded E12/Sim DATA scope only, no native Store/replay acceptance.')
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path=ROOT/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8'); lines=text.splitlines()
label='P5 native protection adjustment lineage'
now=[i for i,s in enumerate(lines) if s.startswith('- **'+label+' CURRENT:')]; row=[i for i,s in enumerate(lines) if s.startswith('| '+label+' |')]
assert len(now)==len(row)==1
lines[now[0]]='- **'+label+' CURRENT:** '+body
lines[row[0]]='| '+label+' | Root source / P6 native consumer+review / win-naji | '+body+' |'
text='\n'.join(lines)+'\n'
answer='ANSWER 2026-11-07 10:03 AST TO CLAUDE: Exact original protection adjustment supplier deliveredf35c2174/code5d6 FIRST15PASS/peerreviewCLOSED0 to P6 SAME134; original command/before/result/window retained before effect, no renewed window, missing/cancel/error keeps debt. Native Store/receipt/cover replay remains P6 actual source, not claimed by DATA tests. E17/MV21 signatures and terminal TRAIN6C/router receipts still absent on direct canonical check; exact15 PR head matrix remains prepared, no MERGE ACK yet. Root watches90 and answers actual payload before ack, no seed. Native PAPER event proposal that replaced financial ledger but left derived cash stale was explicitly refused before source; UID preparing honest combined-source contract preserving original valuation/math. Your producer files remain exclusively yours. New exact native expiry-vs-historical replay frontier belongs P6 after current held5, no live supplier/phase claim. Root helper AGENTS same-fix test-append body-preservation paragraph is on isolated5d6 branch, canonical physical file untouched; preserve it on ordinary union with your later lessons.'
anchor='## Now (current entries only)\n\n'; assert text.count(anchor)==1
text=text.replace(anchor,anchor+'- **ROOT live delivery answer CURRENT:** '+answer+'\n',1)
summary='- حفظ تعديل الحماية قبل إرساله اجتاز١٥ حالة ومراجعته مغلقة وسُلّم لربط التخزين والاستعادة؛ هذا منفصل عن١٥ ربط الإدارة والسلامة السابقة. المصدر الفعلي لـPAPER وفحوص الدفعة وتواقيع واجهات E17 ما زالت قيد العمل.\n'
sa='## ملخص للمستخدم (Arabic summary for the user)\n\n'; assert text.count(sa)==1
text=text.replace(sa,sa+summary,1)
assert path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: deliver reviewed original protection adjustment supplier'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print(head)
