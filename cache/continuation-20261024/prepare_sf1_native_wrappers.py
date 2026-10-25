from pathlib import Path
import ast,hashlib,json
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024');old=(b/'run_pinned_focused_leg_v2.py').read_text(encoding='utf-8');needle='tree==Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO").resolve()';assert old.count(needle)==1
new=old.replace(needle,needle+' or tree==Path("C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO").resolve()',1);anchor='m=json.loads((a/"manifest.json").read_text());source=a/"source";pins=m["files"]';assert new.count(anchor)==1
check='''if tree==Path("C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO").resolve():
 claimp=root/".cache/continuation-20261024/p6-sf1-read-source-claim/claim.json"
 release=json.loads((claimp.parent/"source-release.json").read_text(encoding="utf-8"))
 digest=hashlib.sha256(claimp.read_bytes()).hexdigest()
 assert digest==release["claim_sha256"]=="a96c8639d9f3d0f8ad5c306b656ec7461a6fa5bafd59917805f10b4d9fe55c65"
 assert m["source_claim_sha256"]==digest
 assert subprocess.check_output(["git","branch","--show-current"],cwd=tree,text=True).strip()=="codex/p6-sf1-read"
''';new=new.replace(anchor,anchor+'\n'+check,1);ast.parse(new);p=b/'run_pinned_focused_leg_v3_claimed_sf1.py';assert not p.exists();p.write_text(new,encoding='utf-8');ast.parse((b/'freeze_claimed_sf1_source.py').read_text(encoding='utf-8'));out=b/'p6-sf1-read-source-claim/native-wrapper-ready.json';out.write_text(json.dumps({'status':'STATIC_PREPARATION_ONLY_NO_SOURCE_FREEZE_OR_NATIVE','freeze_helper_sha256':hashlib.sha256((b/'freeze_claimed_sf1_source.py').read_bytes()).hexdigest(),'focused_helper_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'only_change_to_existing_focused_helper':'one explicit claimed registered tasktree plus actual published claim/source-manifest binding','authoritative_gate_code_changed':False,'native_executions':0},indent=2)+'\n',encoding='utf-8');print(out.read_text(encoding='utf-8'))