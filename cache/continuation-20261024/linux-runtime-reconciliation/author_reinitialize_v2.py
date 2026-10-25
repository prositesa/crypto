from pathlib import Path
import ast, hashlib, json, subprocess
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
B=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate-v2'
for d in ('preimages/src/trader/admin/vault','preimages/tests/unit/vault','source/src/trader/admin/vault','source/tests/unit/vault','proof'): (B/d).mkdir(parents=True,exist_ok=True)
paths=['src/trader/admin/vault/filevault.py','tests/unit/vault/test_file_vault_io.py']
expected=['5dca85765082a90c72b200535499d9c433a7eaf9a107ecec8f7a981e8c121c4e','63d2cbb34c2c4923f122241c1048bfce449da9068a693e21d27ecfc6d3dce4ee']
rows=[]
for p,h in zip(paths,expected,strict=True):
 old=(WT/p).read_bytes(); assert hashlib.sha256(old).hexdigest()==h,p
 (B/'preimages'/p).write_bytes(old)
 s=old.decode()
 if p.startswith('src/'):
  needle='    with os.scandir(ctx.backup) as entries:\n        names = []\n'
  assert s.count(needle)==1
  s=s.replace(needle,'    with os.scandir(ctx.backup) as entries:\n        names: list[str] = []\n')
 else:
  s=s.replace('from trader.admin.vault.fileformat import (\n','from trader.admin.vault.fileformat import (\n    MAX_FILE_BYTES,\n',1)
  s=s.replace('    make_index,\n    seal_index_file,\n','    make_index,\n    open_index_file,\n    seal_index_file,\n',1)
  anchor='def test_reinitialize_archives_all_ten_generations_and_prev_without_old_key_reads(\n'
  assert s.count(anchor)==1
  s=s.replace(anchor,'def _same_native_binding(consumer: object, native: object) -> bool:\n    return consumer is native\n\n\n'+anchor)
  s=s.replace('    original = owner.open_index_file\n','    original = open_index_file\n    assert _same_native_binding(vars(owner)["open_index_file"], original)\n',1)
  s=s.replace('owner.MAX_FILE_BYTES + 1','MAX_FILE_BYTES + 1',1)
  s=s.replace('    sealer = owner.seal_index_file\n','    sealer = seal_index_file\n    assert _same_native_binding(vars(owner)["seal_index_file"], sealer)\n',1)
  needle='def test_reinitialize_refuses_unknown_or_unsafe_archive_namespace(world: World, fault: str) -> None:\n    backup = world.directory / "backup"\n'
  assert s.count(needle)==1
  s=s.replace(needle,needle+'    sentinel = world.directory / "lost" / ("reinit." + "c" * 16) / "retained"\n',1)
  assert s.count('            sentinel = batch / "retained"\n')==1
  s=s.replace('            sentinel = batch / "retained"\n','',1)
 ast.parse(s)
 ruff=ROOT/'.venv/Scripts/ruff.exe'
 fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=s.encode(),capture_output=True,cwd=ROOT)
 assert fmt.returncode==0,fmt.stderr
 assert ast.dump(ast.parse(s))==ast.dump(ast.parse(fmt.stdout))
 (B/'source'/p).write_bytes(fmt.stdout)
 check=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=ROOT)
 (B/'proof'/('ruff-'+Path(p).name+'.log')).write_bytes(check.stdout+check.stderr)
 rows.append({'path':p,'before_sha256':h,'after_sha256':hashlib.sha256(fmt.stdout).hexdigest(),'ruff_exit':check.returncode,'format_exit':fmt.returncode,'log':(check.stdout+check.stderr).decode()})
 assert check.returncode==0,rows[-1]
(B/'proof/static.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))
