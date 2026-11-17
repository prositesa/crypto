from pathlib import Path
import ast,base64,difflib,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';OLD=B/'safe-public-bootstrap-template-v1/pg3-prep';E=B/'pregate-next206-fast-fence-v1';O=Path(__file__).parent
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(p):return {'path':str(p),'sha256':sha(p.read_bytes())}
original=(OLD/'DISPATCHER.py').read_bytes();assert sha(original)=='b0ebe46766ba408f66aa48a5ad5b3aa4a61294bfecd061f783253d3f90eb9856'
assert sha((E/'FINAL_CHECKPOINT.json').read_bytes())=='1b27d9852ff61128283f6cd8c82758b54dec7edcafc75c58863b54c41528eb45'
assert sha((E/'independent-source-review-v1/RESULT.json').read_bytes())=='0888a30ca87e02de54fe111d0be677e4bacd600ccb449517597e500a9400d6a3'
files=['src/pregate.py','src/fast_source_fence.py','src/historical_blob_fact.py','src/self_oracle_guard.py','SOURCE_POLICY.json',*(str(p.relative_to(E)).replace('\\','/') for p in sorted((E/'data').iterdir()) if p.is_file())]
assert len(files)==10
tool={'root':str(E),'files':{n:sha((E/n).read_bytes()) for n in files},'tool_checkpoint_sha256':sha((E/'FINAL_CHECKPOINT.json').read_bytes()),'independent_review_sha256':sha((E/'independent-source-review-v1/RESULT.json').read_bytes())}
q=O/'TOOL_PINS.json';q.write_text(json.dumps(tool,indent=2)+'\n',encoding='utf-8');toolsha=sha(q.read_bytes())
text=original.decode('utf-8');replacements=[
 ('Root default private PG203 preparation; execute only after Root release.','Root additional current203 fast-tool qualification OPTION; never execute without Root-P5 disposition.'),
 ('pregate-private-history-fact-source-v1/repair-v2','pregate-next206-fast-fence-v1'),
 ('95175c71a0ef4304fdf9ee8f4c843c335b4ae171a15ad9d9adea559b9e3aa7c6',tool['files']['src/pregate.py']),
 ('safe-public-bootstrap-template-v1/pg3-prep','safe-public-bootstrap-template-v1/pg4-fast-prep'),
 ('p6-bootstrap203-private-pg-v2','p6-bootstrap203-fast-pg-v1'),
 ('f2a2e3f04fd0f48fd8ff2b9dc03bc2e4b1271e37278928a4d7200d3b5e7f29f7',toolsha),
]
for a,b in replacements:
 assert a in text,a;text=text.replace(a,b)
new=text.encode('utf-8');compile(ast.parse(text),str(O/'DISPATCHER.py'),'exec',dont_inherit=True)
(O/'DISPATCHER.py').write_bytes(new)
inverse=text
for a,b in reversed(replacements):inverse=inverse.replace(b,a)
assert inverse.encode('utf-8')==original
def normalized(body):
 for a,b in replacements:body=body.replace(b,a)
 return ast.dump(ast.parse(body),include_attributes=False)
assert normalized(text)==ast.dump(ast.parse(original.decode()),include_attributes=False)
proof={'original_driver':pin(OLD/'DISPATCHER.py'),'derivative':pin(O/'DISPATCHER.py'),'exact_replacements':replacements,'wholebyte_inverse_exact':True,'wholeAST_inverse_exact':True,'original_capture_parser_metadata_defaultscope_and_loop_held':True,'no_execution':True}
(O/'INVERSE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');(O/'DISPATCHER.patch').write_text(''.join(difflib.unified_diff(original.decode().splitlines(True),text.splitlines(True),fromfile='originalb0ebe/driver.py',tofile='fastOPTION/driver.py')),encoding='utf-8')
argv=['C:/Python314/python.exe','-I','-B','-X','utf8',str(O/'DISPATCHER.py'),'0a063a6629feb3bd5148e29b2c4b449602d4a766','51962f2ecfcac8c1abade3054b4c804fa81cff5d','2487','.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safe-public-bootstrap-template-v1/pg4-fast-prep/actual-pg','p6-bootstrap203-fast-pg-v1']
out={'status':'ROOT_REVIEW_PENDING','role':'CURRENT203_NEW_TOOL_QUALIFICATION_OPTION_NOT_YET_RELEASED','source_head':argv[6],'source_tree':argv[7],'source_count':2487,'driver':pin(O/'DISPATCHER.py'),'tool_pins':pin(q),'tool_source_policy':pin(E/'SOURCE_POLICY.json'),'tool_IR':pin(E/'independent-source-review-v1/RESULT.json'),'tool_CP':pin(E/'FINAL_CHECKPOINT.json'),'inverse':pin(O/'INVERSE_PROOF.json'),'argv':argv,'runtime':'NO_EXECUTION_NO_CLONE_NO_PG_STARTED','defaultscope':'Actual origin/main and actualmergebase resolvedatfuturelaunch; no--base/--affected-only/--no-mypy/convenientcount','preserved':'Originalb0ebe metadata7/name/Win32 beforeclone, fullRAW/index/HEAD/toolbeforeafter, capture/parser/defaultloop exact afterpath/pin inverse. Live951/current203F untouched.','decision':'Root-P5 maydenyextension. Thispreparedoption adds no actualGREEN/perf/phasecredit.','limitations':'No newguard addedtodriveroriginal; semanticreview stillrequired beforeexecution.'}
(O/'RESULT.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');cp={'status':'PREPARED_OPTION_NOT_RELEASED','result':pin(O/'RESULT.json'),'driver':pin(O/'DISPATCHER.py'),'tool_pins':pin(q),'proof':pin(O/'INVERSE_PROOF.json'),'source_policy_sha256':tool['files']['SOURCE_POLICY.json'],'no_execution':True};(O/'CHECKPOINT.json').write_text(json.dumps(cp,indent=2)+'\n',encoding='utf-8');print(json.dumps({'checkpoint':pin(O/'CHECKPOINT.json'),'result':pin(O/'RESULT.json'),'driver':pin(O/'DISPATCHER.py'),'toolpins':pin(q),'policy':tool['files']['SOURCE_POLICY.json']},indent=2))
