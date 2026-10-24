"""Pin current committed KR12 source and historical focused evidence without replay."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
OUT=Path(__file__).parent/'api-r3'
OUT.mkdir(exist_ok=False)
archive=ROOT/'.cache/continuation-20261024/linux-archives/KR12-REVIEW-68e37884d'
manifest=json.loads((archive/'manifest.json').read_text())
selection=['tests/unit/risk/test_kr12_aggregate.py','tests/unit/risk/test_kr12_composition.py','tests/unit/risk/test_risk_math_properties.py::test_kr12_components_and_residuals_follow_independent_fraction_bounds','tests/unit/risk/test_engine_gate_properties.py::test_kr12_usdt_only_collateral_keeps_other_venue_entry_independent_of_basis','tests/unit/risk/test_engine_limit_properties.py::test_kr12_stale_quote_total_stop_uses_last_price_and_fresh_account']
pins={}
for path in json.loads((Path(__file__).parent/'api-r2/receipt.json').read_text())['pins']:
    data=(WT/path).read_bytes()
    assert hashlib.sha256(data).hexdigest()==manifest['files'][path]
    pins[path]=hashlib.sha256(data).hexdigest()
proof={}
for path in [selector.split('::')[0] for selector in selection[2:]]:
    old=subprocess.check_output(['git','show','7c821ff47ff7e9677e1f2b505421b06f63bb7d3f:'+path],cwd=WT)
    before,after=ast.parse(old),ast.parse((WT/path).read_bytes())
    assert all(ast.dump(node)==ast.dump(after.body[index]) for index,node in enumerate(before.body))
    proof[path]={'old_top_level_AST_nodes_unchanged':len(before.body),'appended_nodes':len(after.body)-len(before.body)}
runs=[]
passed=set()
failed=[]
for file in sorted(Path(__file__).parent.glob('*/results.xml')):
    root=ET.parse(file).getroot()
    cases=root.findall('.//testcase')
    good=[]
    bad=[]
    for node in cases:
        identity=node.attrib['classname']+'::'+node.attrib['name']
        if any(child.tag in {'failure','error','skipped'} for child in node):
            bad.append(identity)
            failed.append({'run':file.parent.name,'identity':identity,'phase':'raw failure retained; never pass credit'})
        else:
            good.append(identity)
            passed.add(identity)
    runs.append({'path':str(file),'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'passed':len(good),'nonpass':len(bad)})
result={'status':'FROZEN_REVIEW_DRAFT_NATIVE_PENDING','source_head':manifest['head'],'source_archive':str(archive),'archive_sha256':manifest['archive_sha256'],'source_manifest_sha256':hashlib.sha256((archive/'manifest.json').read_bytes()).hexdigest(),'full_source_files':len(manifest['files']),'pins':pins,'native_selection':selection,'property_append_proof':proof,'windows_history':{'description':'historical focused runs on their printed source pins, not exact-r3 Linux or full-current execution claim','unique_passed_node_identities':len(passed),'nodes':sorted(passed),'runs':runs,'raw_nonpasses':failed},'closed_source_fixes':['APIr1 four findings','no-Kraken configured-port serialization AND dependency isolation','missing configured/stored account => estimated/unreconciled no proved total loss'],'open':['peer final delta review','native focused selection','14 original mutation proposals/dedup and exact causal qualification','full task/phase gate acceptance']}
(OUT/'receipt.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(OUT/'native-selection.json').write_text(json.dumps(selection,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(OUT/'receipt.json'),'sha256':hashlib.sha256((OUT/'receipt.json').read_bytes()).hexdigest(),'unique_historical_windows_passes':len(passed),'run_counts':[{k:r[k] for k in ('path','passed','nonpass')} for r in runs]}))
