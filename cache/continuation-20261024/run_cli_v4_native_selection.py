from pathlib import Path
import hashlib,json,subprocess,sys
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
archive=base/'linux-archives/L6-CLI-V4-SOURCE'
plan=base/'windows-runtime-audit/linux-vault-recovery/cli-integration-candidate/native-selection-proposed.json'
data=json.loads(plan.read_text())
selectors=list(data['selectors'])
assert len(selectors)==39 and len(set(selectors))==39
selectors += ['tests/unit/vault/test_authenticated_payload.py::test_opaque_payload_roundtrips_without_json_or_entry_claim','tests/unit/vault/test_file_vault_io.py::test_missing_fetch_preserves_the_named_refusal_without_retaining_owner_secrets','tests/unit/vault/test_file_vault_io.py::test_store_of_a_wiped_secret_preserves_its_class_without_entropy_or_mutation']
selection={'source':'8fc3149effe42de5c9f9fd573dcfb03bdf0ba605','CLI39_plan_sha256':hashlib.sha256(plan.read_bytes()).hexdigest(),'selectors':selectors,'new_or_affected':'CLI v2 new63/module cases plus original affected route/console/security controls; repaired4opaque and2newowner errors. Actual collection count pending; no1190replay.'}
p=archive/'cli-selection.json'
assert not p.exists()
p.write_text(json.dumps(selection,indent=2),encoding='utf-8',newline='\n')
raise SystemExit(subprocess.run([sys.executable,'-I',str(base/'run_pinned_linux.py'),str(archive),'L6-CLI-V4-NATIVE',*selectors],cwd=root).returncode)