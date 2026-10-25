from pathlib import Path
import ast,subprocess,sys
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024');old=(b/'freeze_claimed_sf1_source.py').read_text(encoding='utf-8');anchor="out=base/'linux-archives'/label;out.mkdir(exist_ok=False)";assert old.count(anchor)==1
check='''extension_path=base/'pr10-merged-e0-18-and-sf1-write-claim/claim.json'
extension_release=json.loads((extension_path.parent/'source-release.json').read_text(encoding='utf-8'))
assert sha(extension_path)==extension_release['claim_sha256']=='08a9ed2813de120a365005fdef8843a18bcc3a611910204c7283c172e8ab863a'
adoption_path=base/'p6-sf1-coherent-source-adoption/receipt.json'
adoption=json.loads(adoption_path.read_text(encoding='utf-8'))
assert expected==adoption['source_head']=='c9a6bace3a24b5243291c603a1d7c334580398a4'
assert sha(tree/'src/trader_safebox/data/MANIFEST.toml')==adoption['manifest_sha256']=='915822732fd9b237544a156dc530eb356e940fe6443d36c19a3d386dda0423ea'
assert all(sha(tree/name)==digest for name,digest in adoption['owned_new2'].items())
''';new=old.replace(anchor,check+anchor,1);needle="record={'head':expected,";assert new.count(needle)==1;new=new.replace(needle,"record={'scope_extension_sha256':sha(extension_path),'coherent_adoption_sha256':sha(adoption_path),'source_ready_sha256':adoption['ready_sha256'],'head':expected,",1);ast.parse(new);p=b/'freeze_claimed_sf1_complete_source_v2.py';assert not p.exists();p.write_text(new,encoding='utf-8');subprocess.run([sys.executable,'-I','-X','utf8',str(p),'C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO','c9a6bace3a24b5243291c603a1d7c334580398a4','P6-SF1-READ-WRITE-SOURCE'],check=True)
cmd=[sys.executable,'-I','-X','utf8',str(b/'run_pinned_focused_leg_v3_claimed_sf1.py'),str(b/'linux-archives/P6-SF1-READ-WRITE-SOURCE'),'P6-SF1-READ-WRITE-FIRST','B','C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO','tests/safebox/frozen/test_fsio.py','tests/safebox/frozen/test_boundary.py','tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src','tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8','tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src'];raise SystemExit(subprocess.run(cmd,cwd=b.parent.parent).returncode)