from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
raw_packet = (Q / 'UID_QUALITY_INVALIDATION_FROZEN.json').read_bytes()
assert hashlib.sha256(raw_packet).hexdigest() == 'bc9f97900a075187e2d4461876ba8cec9bab9574665ab35f61af9acf183055fe'
packet = json.loads(raw_packet)
assert packet['head'] == '389bf2df265560e2e5320d663b875c0965ea8951'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'P6c4 actualFIRSTnative6PASS' in line]
assert len(hits) == 1
lines[hits[0]] = f'ANSWER {stamp} TO ROOT: P6c4 actualnative6PASSa8c82cf9/local6PASSdeeb/all2512RAWheld/removedTRUE. CurrentBUILD actualdriverfinished9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c/168741376bytes/reviewed606layerheld, buildouterfullRAWafter stillRUNNING; no staticcensus/release/transportcredityet. QUALITYmeasured TEST-onlysuccessor389bf2df265560e2e5320d663b875c0965ea8951/tree36c5c909 CLEAN/PUSHED/bc9f9790, actualfailedliteral repaired peroriginal_store._begin_quality_pass→_source_begin→QUALITY_CLOSEDinvalidatesNone; oldendedpointer ishostile, notgenuinewinner. NewstrictassertspreclosedNone/blocked,currentabortedended/pendingzero/active0/0copies/noRootpublish/financeheld, freshactualpassrestoresnewquality/PUBLISHED/1copy/healthyended. Fourproductbytes517 exact, other21cases/allhelpers/imports/globalsASTexact; configuredSTATIC1GREENbc19f253/sourceproof86c28351. Old21P1F raw54093966retained, no21rerun/no productrelaxation. RootNOWcurrentdefaultPG OWNnewdetachedrun-quality-invalidation-389-pg/public2563+metadata2564/protectedUNQUALIFIED; actualfailed1localthenFIRSTnativeall22aftercurrentqualification, changedoriginalPAPERtargetafteractualcontrols. SAMEintegratedproductreview52e56 retained/newtestRootreview, no extraSourcebatch. E11S9 sameleaseongoing/full5/6OPEN/noClaudepoll/useract.\n'
hits = [i for i, line in enumerate(lines) if line.startswith('| P5 PRICE native target integration |')]
assert len(hits) == 1
lines[hits[0]] = '| P5 PRICE native target integration | Root01a187fc / win-naji | TEST-only389/bc9f9790 corrects originalclosedNone oracle +strictphysicalcompletion/freshactualpass restore;4productbytes517+other21casesheld/STATIC1GREEN. CurrentdefaultPG released ownrun-quality-invalidation-389-pg; failed1local/firstnative22/changedPAPERtargetpending. Old21P1F preserved; full5OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify measured quality invalidation test correction on exact source'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
