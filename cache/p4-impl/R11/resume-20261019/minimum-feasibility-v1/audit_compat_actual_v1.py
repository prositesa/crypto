from pathlib import Path
import hashlib,json,subprocess
root=Path.cwd(); here=root/'.cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1'; run=root/'.cache/linux-gate/R11-MINIMUM-COMPAT/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
freeze=json.loads((here/'compat-before.json').read_text()); assert sha(here/'compat-before.json')=='47d2d63d7ec4fba917b9886ffd09c415e06bec543fb0a026086884f2f38189c8'
assert len(freeze['pins'])==967 and all(sha(root/p)==v for p,v in freeze['pins'].items())
assert all(sha(Path(p))==v for p,v in freeze['shared_memory_pins'].items())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
assert git('rev-parse','HEAD')==freeze['head'] and git('rev-parse','origin/main')==freeze['origin'] and git('status','--porcelain')==freeze['status']
assert set(filter(None,git('ls-files','-z').split('\0')))|{'tests/unit/risk/test_engine_feasibility.py'}==set(freeze['pins'])
raw=(run/'run.log').read_text(); lines=raw.splitlines()
markers=[json.loads(s.removeprefix('MINIMUM-COMPAT-RESULT ')) for s in lines if s.startswith('MINIMUM-COMPAT-RESULT ')]; assert len(markers)==1
entry=markers[0]; receipt=entry['receipt']; encoded=(json.dumps(receipt,indent=2)+'\n').encode('ascii'); assert hashlib.sha256(encoded).hexdigest()==entry['scratch_receipt_sha256']=='b8ee5b5e6f376d6f91219f4ba9492d40d4d7985239df7566f9b6deb09840cde3'
inners=[json.loads(s.removeprefix('LINUX-GATE-RESULT ')) for s in lines if s.startswith('LINUX-GATE-RESULT ')]; assert len(inners)==1
summary=json.loads((run/'summary.json').read_text()); assert summary['verdict']=='GREEN' and not summary['findings'] and summary['head']==freeze['head']
assert all(summary[k]==inners[0][k] for k in ('started_utc','machine','python','max_rss_kib','steps'))
assert summary['python']=='3.14.8' and summary['machine']=='x86_64' and set(summary['steps'])=={'snapshot','install','run'}
assert all(v['exit']==0 for v in summary['steps'].values()) and summary['steps']['snapshot']['files']==968 and summary['steps']['snapshot']['skipped']==0
assert receipt['host_head_from_pinned_freeze']==freeze['head'] and receipt['host_origin_from_pinned_freeze']==freeze['origin'] and receipt['host_status_from_pinned_freeze']==freeze['status']
assert receipt['all_actual_source_pin_bytes_before_after_exact']==freeze['pins'] and receipt['readonly_src_mount_all967_exact_before_after'] and receipt['source_pin_count']==967
assert receipt['original_contexts_count']==8 and receipt['compared_original_bytefiles_count']==68 and len(receipt['comparisons'])==68 and not receipt['mismatches'] and receipt['all_68_original_bytefiles_exact'] and receipt['original_baseline_unchanged']
manifest=root/'.cache/p4-impl/R11/resume-20261019/fee-model-v1/original-compat-b9cfb943/manifest.json'; assert sha(manifest)==receipt['original_baseline_manifest_sha256']=='43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a'
baseline=json.loads(manifest.read_text()); assert all(sha(manifest.parent/p)==v['sha256'] for p,v in baseline['files'].items())
assert all(v['byte_equal'] and v['expected_original_sha256']==v['observed_after_minimum_sha256'] and v['expected_original_bytes']==v['observed_after_minimum_bytes'] for v in receipt['comparisons'].values())
assert receipt['helper_sha256_before_after']==sha(here/'compare_original_compat_after_minimum_linux_01a15df5.py')=='2f0492afca9c6005c2dde0cdc524b0e76e3a7ee0cbec3fc7530dbc47baffdd60'
extracted=here/'original-compat-after-minimum-linux-run0001.json'; assert not extracted.exists(); extracted.write_bytes(encoded)
out=here/'compat-root-audit-run0001.json'; assert not out.exists(); out.write_text(json.dumps({'schema':'same-r11-minimum-compat-root-complete-raw-source-audit-v1','actual_host_head':freeze['head'],'source_freeze_sha256':sha(here/'compat-before.json'),'extracted_receipt':str(extracted),'extracted_receipt_sha256':sha(extracted),'raw_pins':{p.name:sha(p) for p in run.iterdir() if p.is_file()},'summary_verdict':summary['verdict'],'raw_summary_exact':True,'outer_return_observed':0,'source967_exact':True,'shared_memory2_exact':True,'baseline68_unchanged':True,'compared_contexts':8,'all68_byte_equal':True,'no_mismatches':True,'audit_preparation_history':'Initial stdin audit rejected unfiltered trailing empty git-ls-files record before receipt writes; fixed filter(None) only; no product/comparator rerun.','scope':'Legacy pure original byte compatibility only; focused/full minimum gates and complete R11 acceptance are separate.'},indent=2)+'\n')
print(json.dumps({'audit':str(out),'sha256':sha(out),'extracted_receipt_sha256':sha(extracted),'source967_exact':True,'shared_memory2_exact':True,'all68_byte_equal':True}))