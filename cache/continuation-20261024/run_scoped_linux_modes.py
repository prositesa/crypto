from pathlib import Path
import hashlib,json,subprocess,sys
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
archive=Path(sys.argv[1]).resolve()
mode=sys.argv[2]
assert archive.is_relative_to(base/'linux-archives')
manifest=json.loads((archive/'manifest.json').read_text())
source=archive/'source'
pins=manifest['files']
def intact(): return all(hashlib.sha256((source/n).read_bytes()).hexdigest()==d for n,d in pins.items())
assert intact()
leg='A' if mode in {'collectA','commandA'} else 'B'
if mode=='cli13':
    plan=base/'windows-runtime-audit/linux-vault-recovery/cli-integration-candidate/v4/native-selection-proposed.json'
    assert hashlib.sha256(plan.read_bytes()).hexdigest()=='51f0cf56f6999dad9f4025d708f854ea99bf114a3b9baaf01ea4648946cd2830'
    selected=json.loads(plan.read_text())['selectors']
    assert len(selected)==13
elif mode=='integration':
    selected=['tests/unit/vault/test_static_rules.py','tests/unit/ctl/test_real_wiring.py::test_every_locked_native_file_state_refuses_keys_and_real_wiring_before_any_loopback_request','tests/unit/vault/test_keypairs_rsa.py::test_rsa_pair_uses_native_encrypted_file_storage_without_the_windows_overflow','tests/unit/vault/test_no_secret_leak.py::test_native_file_flow_masks_delivered_master_and_private_material_on_success_and_error','tests/unit/vault/test_private_half.py::test_native_file_private_operations_decrypt_exactly_once_as_a_positive_control','tests/unit/vault/test_private_half.py::test_native_file_public_paths_never_decrypt_the_private_entry']
elif mode=='contract':
    selected=['tests/unit/vault/test_vault_contract.py','-k','linux_file']
elif mode in {'collectA','collectB'}:
    selected=['--collect-only','tests/unit/ctl/test_entry.py','tests/unit/ctl/test_key_model_wiring.py','tests/unit/ctl/test_market_entry.py']
elif mode=='commandA':
    selected=['tests/unit/vault/test_commands.py::test_main_runs_a_command_with_the_pieces_it_composes','tests/unit/vault/test_commands.py::test_main_without_a_terminal_stores_nothing','tests/unit/vault/test_commands.py::test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing','tests/unit/vault/test_commands.py::test_python_dash_m_without_arguments_prints_usage_and_exits_2']
else: raise AssertionError('unknown bounded mode')
for n in selected:
    if n in {'--collect-only','-k','linux_file'}: continue
    assert (source/n.split('::')[0]).is_file(),n
label={'cli13':'L6-CLI13-REPAIRED','integration':'L6-INTEGRATION-NEW','contract':'L6-FILE-CONTRACT','collectA':'L6-COLLECT-A','collectB':'L6-COLLECT-B','commandA':'L6-COMMAND-A'}[mode]
out=archive/label
assert not out.exists()
out.mkdir()
command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest','--leg',leg,'--label',label,'--',*selected]
record={'head':manifest['head'],'leg':leg,'mode':mode,'command':command,'collection_only':mode.startswith('collect'),'unchanged_official_gate':True}
(out/'selection.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print('Pinned',manifest['head'],len(pins),'files; mode',mode,flush=True)
with (out/'run.log').open('w',encoding='utf-8') as f: done=subprocess.run(command,cwd=source,stdout=f,stderr=subprocess.STDOUT)
result={'head':manifest['head'],'mode':mode,'leg':leg,'exit':done.returncode,'source_unchanged':intact(),'log_sha256':hashlib.sha256((out/'run.log').read_bytes()).hexdigest(),'collection_only':mode.startswith('collect')}
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
print((out/'run.log').read_text()[-7500:],flush=True)
raise SystemExit(done.returncode)