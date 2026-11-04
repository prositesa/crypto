from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-e11-config-controls-20261104';assert not out.exists();out.mkdir()
def sha(x):return hashlib.sha256(x).hexdigest()
dep=root/'.cache/p6-full-closure/p5-report-wait-key-20261104';ready=json.loads((dep/'SOURCE_READY.json').read_text(encoding='utf-8'))
originals={}
for name in ['src/trader/config/keys.py','src/trader/config/deferred.py','tests/unit/config/test_properties.py']:
    raw=(dep/'files'/name).read_bytes();assert sha(raw)==ready['files'][name]['sha256'];target=out/'originals'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);originals[name]=sha(raw)
repair=json.loads((dep/'evidence-row-repair/REPAIR-PROOF.json').read_text(encoding='utf-8'));raw=(dep/'evidence-row-repair/before-evidence.md').read_bytes();assert sha(raw)==repair['before_sha256'];before=raw.decode('utf-8');assert before.count(repair['removed_row'])==1;raw=before.replace(repair['removed_row'],'').encode('utf-8');assert sha(raw)==repair['after_sha256']
name='docs/evidence/step-1b/config-deferred-keys-and-bounds.md';target=out/'originals'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);originals[name]=sha(raw)
for name in ['src/trader/config/registry.py','src/trader/config/consistency.py','src/trader/config/settings.py','tests/unit/config/test_deferred_keys.py','docs/EXECUTION.md','docs/GLOSSARY.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md','.cache/p5-design/PLAN.md','pyproject.toml']:
    raw=(root/name).read_bytes();target=out/'readonly-inputs'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);originals[name]=sha(raw)
assert originals['.cache/p5-design/PLAN.md'].startswith('a370')
(out/'PREFLIGHT.json').write_bytes((json.dumps({'claim':'ROOT E11 config controls main e0dd41f05, win-naji, before source edits','effective_scope':'P5a370 E11/N3/N4/AM3/AM5; no dispatch, runtime wiring, authenticated deadlines, new key defaults outside documented E11','base':'Actual report promotion44ae keys/deferred/property plus exact eaf one-row evidence repair; native acceptance not implied','originals':originals,'entry_retry':'N3 no automatic entries; strictint ge=le0; default0 unchanged','bounds':'max_revisions>=0; retry.reduce_only_attempts>=0; other count/windows positive; existing MAX_SAFE_INT; positive strictint tuple backoff; no invented tuple length or fixed cap on configured reduce attempts','open_source_leases':'Requested exact registry human_rows_only row for manual.symbol_lock and exact consistency settle<=protect check; do not write those until ROOT claims','write_timeout':'Still deferred original10000; P5 E7/C-03 amended5000 belongs separate goal/dependency, not changed here'},ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'path':str(out),'base_files':{name:originals[name] for name in list(originals)[:4]}},indent=2))
