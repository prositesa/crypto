from pathlib import Path
import ast,hashlib,json,zipfile
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-financial-wait-integration-20261104/diagnostic-v3-load-cost';assert not out.exists();out.mkdir()
base=root/'.cache/p5-financial-read-v3-first1';manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'));pins={}
with zipfile.ZipFile(base/'frozen.zip')as z:
    for name in ['src/trader/execution/oms.py','src/trader/store/repos/risk_publication.py','src/trader/risk/durable_state.py','src/trader/store/writer_thread.py','tests/unit/service/test_financial_read_wait.py']:
        raw=z.read(name);digest=hashlib.sha256(raw).hexdigest();assert digest==manifest['files'][name];p=out/'originals'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);pins[name]=digest
(out/'PREFLIGHT.json').write_bytes((json.dumps({'scope':'ROOT diagnostic-only authorization after EntryAdmission3e1b freeze; no optimizer or acceptance claim','source':'Frozen actual failed V3 source02c4056685dff978ccca55de607f9675b873c48f; 11PASS1FAIL on BOTH native legs; original500ms/all12cases/assertions preserved','pins':pins,'logs':'Original .cache/p5-financial-read-v3-first1/P5-FINANCIAL-READ-V3-FIRST-{ARM-router,X86}.log unchanged; not copied whole cache','candidate_hypothesis':'load performs full canonical encode+decode under caller500ms, but no worker-stage timing yet; do not call hypothesis root cause','timing_status':'TEST-ONLY UNQUALIFIED instrumentation may alter native seals/scheduling. Every wrapper must delegate complete original operation; passing test or worker durations are never production gate evidence.'},indent=2)+'\n').encode('utf-8'))
print('Diagnostic inputs preserved exactly; no runtime source imported')
