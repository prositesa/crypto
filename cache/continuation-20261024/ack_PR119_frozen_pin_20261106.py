from pathlib import Path
import ast
import copy
import hashlib
import json
import runpy
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
head='f968fd785477fdcfc1260a911be2683541d055e8';branch='claude/p2-signer-context';name='src/trader/adapters/base/transport/signing.py'
assert api['checked'](R,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==head
old=(R/name).read_bytes();new=subprocess.check_output(['git','show',head+':'+name],cwd=R)
a,b=ast.parse(old.decode('utf-8')),ast.parse(new.decode('utf-8'))
finger=lambda t:hashlib.sha256(ast.dump(t,include_attributes=False).encode('utf-8')).hexdigest()
assert finger(a)=='4466a4c7e648a8a18913a4764379d3ea3547b6b7ef59205d6ce762c68b9f0f1f'
assert finger(b)=='1c09417e18247e5966a2c35cb8c4d2609581ed6c8c5918177709e3e26bbead84'
for t in (a,b):
    cls=next(x for x in t.body if isinstance(x,ast.ClassDef) and x.name=='RequestSigner')
    cls.body=[x for x in cls.body if not isinstance(x,ast.FunctionDef) or x.name!='_timestamp_ms']
assert ast.dump(a)==ast.dump(b),'AST outsideoneclockrefusalmethodchanged'
paths=['src/trader/adapters/base/transport/signing.py','tests/architecture/rules/exec_static.py','tests/architecture/test_exec_static.py','tests/unit/transport/test_signing.py']
assert set(api['checked'](R,'git','diff','--name-only','main...'+head).splitlines())==set(paths)
for n in paths[1:3]:
    before=(R/n).read_bytes();after=subprocess.check_output(['git','show',head+':'+n],cwd=R)
    assert after.replace(b'1c09417e18247e5966a2c35cb8c4d2609581ed6c8c5918177709e3e26bbead84',b'4466a4c7e648a8a18913a4764379d3ea3547b6b7ef59205d6ce762c68b9f0f1f')==before
testold=ast.parse((R/paths[3]).read_text(encoding='utf-8'));testnew=ast.parse(subprocess.check_output(['git','show',head+':'+paths[3]],cwd=R).decode('utf-8'))
oldfunctions={x.name:ast.dump(x) for x in testold.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))};newfunctions={x.name:ast.dump(x) for x in testnew.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}
assert all(newfunctions.get(k)==v for k,v in oldfunctions.items())
proof={'decision':'ACK_EXACT_FROZEN_PIN_REFRESH_ONLY','owner':'Root01a187fc SI9/migration','PR':119,'source':head,'old_ast':'4466a4c7e648a8a18913a4764379d3ea3547b6b7ef59205d6ce762c68b9f0f1f','new_ast':'1c09417e18247e5966a2c35cb8c4d2609581ed6c8c5918177709e3e26bbead84','all_other_production_AST_exact':True,'architecture_only_exacttwo_pins':True,'all_old_test_nodes_exact':True,'scope':'Move existingnormalizedclockrefusal outsideexcept to avoid retaining estimatorcontext; no signing capabilities/crypto/secretcustodymigration/network/permissions broadened. EXC-8 remains enforced on newexactAST. Existing1366A boundedauthor evidence not newwholegate. No requiredgates/review/Mainmerge/SI9/phaseacceptance waiver.'}
file=P/'PR119_EXACT_SIGNER_PIN_OWNER_ACK_20261106.json';file.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');digest=hashlib.sha256(file.read_bytes()).hexdigest()
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();repls=[]
for prefix in ['- **P5 H3 write-path containment adversary CURRENT','| P5 H3 write-path containment adversary (tests only) |']:
    line=next(x for x in lines if x.startswith(prefix))
    note=' ROOT_SI9_OWNER_ACK2026-11-06 PR119 EXACTf968fd785 ONLYLEGACY_SIGNING_AST4466a4c7→1c09417e +twoarchitecturepins; proof'+digest+'. AllproductionASToutside_timestamp_ms/oldtests exact; existingclockrefusalraisedoutsideexceptonly, no new signer/custody/network/grant. FreezeEXC8remainsnewexactAST. FrozenownerACKCLOSED; requiredcurrentintegrationgates/review/expectedhead/verifiedMAINmerge/SI9stillOPEN. Claude mayincludeexactPR119 inownintegrationtrainwithoutwaitingforanotherACK.'
    line=line[:-2]+note+' |' if line.endswith(' |') else line+note
    repls.append((prefix,line))
summary='- ROOT اعتمد بصفته مالكSI9 تحديث بصمةالتجميد المحدد لـPR119 بعد التحقق أن التغيير محصور في منع احتفاظ رفضالساعة باستثناءقديحملسرًا، وباقيالمصدر والاختبارات القديمة محفوظة. انتهى انتظارACK وحده؛ الفحوص والمراجعة والدمج ما زالت واجبة.'
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: acknowledge exact inherited signer refusal pin refresh',repls,summary,cleanup_root_summaries=True)
print(json.dumps({'main':main,'owner_ack':digest,'source':head}),flush=True)
