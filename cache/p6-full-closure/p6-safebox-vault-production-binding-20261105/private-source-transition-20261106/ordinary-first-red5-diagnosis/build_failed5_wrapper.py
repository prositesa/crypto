from pathlib import Path
import json,hashlib,ast
BASE=Path(__file__).resolve().parent.parent
D=BASE/'ordinary-first-red5-diagnosis'
F=D/'frozen'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
r=json.loads((F/'SOURCE_READY.json').read_text(encoding='utf-8'))
s=(BASE/'run_first_new50_old10.py').read_text(encoding='utf-8')
s=s.replace("FROZEN=BASE/'source-remedy-v2/frozen'", "FROZEN=BASE/'ordinary-first-red5-diagnosis/frozen'").replace("OUT=BASE/'first-new50-old10-4fed'", "OUT=BASE/'failed5-da998'")
s=s.replace("HEAD='4fed850bab88ee512f2ea013b32821a5801f3cfb'", "HEAD="+repr(r['head']))
s=s.replace("READY='bee805dd2c6c0c93a6c6e85ca76e147584ec80e166bfc8246daca9e5f5d19f9c'", "READY="+repr(sha(F/'SOURCE_READY.json')))
s=s.replace("FREEZE='65b047c939b2fde368ec1af497c708b62fdcea7a66cec42826db57b9e00cc2b5'", "FREEZE="+repr(sha(F/'FREEZE.json')))
s=s.replace("ZIP='5fe281f4bfee17d5dac4783f6d3ff1b0745af6078e41b23e450f5c5b9ed8a61c'", "ZIP="+repr(sha(F/'source.zip')))
s=s.replace("LABEL='P6-PRIVATE-SOURCE-NEW50-OLD10-4FED-X86'", "LABEL='P6-PRIVATE-SOURCE-FAILED5-DA998-X86'")
s=s.replace("for filename in ['NEW50_SELECTORS.txt','AFFECTED_OLD10_SELECTORS.txt']:selectors.extend((BASE/'source-remedy-v2'/filename).read_text(encoding='utf-8').splitlines())", "assert sha(BASE/'ordinary-first-red5-diagnosis/FAILED5_SELECTORS.txt')=="+repr(sha(D/'FAILED5_SELECTORS.txt'))+"\nselectors=(BASE/'ordinary-first-red5-diagnosis/FAILED5_SELECTORS.txt').read_text(encoding='utf-8').splitlines()")
s=s.replace('assert count==60,count','assert count==5,count').replace("'literal_cases':60,'new':50,'affected_old':10", "'literal_cases':5,'previous_failed':5,'retained_not_replayed':55").replace('passed==60','passed==5')
ast.parse(s)
(D/'run_failed5.py').write_bytes(s.encode('utf-8'))
print(sha(D/'run_failed5.py'))
