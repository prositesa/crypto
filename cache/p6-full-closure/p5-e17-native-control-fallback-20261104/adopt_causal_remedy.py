import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');O=pathlib.Path(__file__).parent
W2=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO')
W3=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
R=O/'failed-void-temp-repair';out=O/'remedy-adoption';out.mkdir(exist_ok=False)
baseline=json.loads((B/'.cache/p5-control-void-causal-baseline1/P5-CONTROL-VOID-CAUSAL-BASELINE-result.json').read_text(encoding='utf-8'))
assert baseline['exit']==1 and baseline['after']==[] and baseline['image_before']==baseline['image_after']
report=baseline['summary']['steps']['pytest-B']['report'];assert report['outcomes']=={'failed':1}
assert 'assert not True' in '\n'.join(report['failures'][0]['lines'])
assert hashlib.sha256((R/'READY.json').read_bytes()).hexdigest()=='051d1274e11214d055ad8ba10ab0f027e84d55bb3623f84271e992e52f1c7854'
ready=json.loads((R/'READY.json').read_text(encoding='utf-8'))
for p,d in ready['pins'].items():assert hashlib.sha256((R/p).read_bytes()).hexdigest()==d['sha256']
p='src/trader/sys/service/control_fallback_files.py';f=W2/p;s=f.read_text(encoding='utf-8');old=s
a='self._anchor_fd = self.directory.file(HEAD, os.O_RDONLY)';assert s.count(a)==1;s=s.replace(a,a.replace('os.O_RDONLY','os.O_RDWR'))
candidate=(R/'files'/p).read_text(encoding='utf-8');start=candidate.index('    def poison(');end=candidate.index('    def _anchor(',start)
method=candidate[start:end].replace('4096','_ANCHOR_MAX_BYTES')
assert s.count('    def _anchor(')==1;s=s.replace('    def _anchor(',method+'    def _anchor(')
f.write_bytes(s.encode('utf-8'))
paths3=['src/trader/sys/service/control_fallback.py','tests/unit/service/test_control_fallback.py']
for p in paths3:
    text=(R/'files'/p).read_text(encoding='utf-8')
    if p.startswith('src/'):
        text=text.replace('from collections.abc import Mapping\n','').replace('if TYPE_CHECKING:\n','if TYPE_CHECKING:\n    from collections.abc import Mapping\n\n')
        a='                self._files.read(self._head)\n                assert self._head is not None\n';assert text.count(a)==1
        text=text.replace(a,'                head, _rows = self._files.read(self._head)\n')
        start=text.index('    def note(');end=text.index('    def control_rows(',start)
        part=text[start:end].replace('canonical_bytes(self._head)','canonical_bytes(head)').replace('                    self._head, action','                    head, action').replace('self._head["end"]','head["end"]').replace('**self._head,','**head,')
        text=text[:start]+part+text[end:]
    else:
        text=text.replace('canonical_bytes, loads_strict','loads_strict').replace('    from pathlib import Path\n    from collections.abc import Iterator','    from collections.abc import Iterator\n    from pathlib import Path')
        text=text.replace('    assert receipt.outcome.fallback_noted and not receipt.outcome.audited','    assert receipt.outcome.fallback_noted\n    assert not receipt.outcome.audited').replace('    assert not state.live_authorized and state.lva is None','    assert not state.live_authorized\n    assert state.lva is None').replace('    "action,payload,actor",','    ("action", "payload", "actor"),').replace('match="core.db unreadable"',r'match=r"core\.db unreadable"').replace('    assert waited == pid and os.waitstatus_to_exitcode(status) == -int(signal.SIGKILL)','    assert waited == pid\n    assert os.waitstatus_to_exitcode(status) == -int(signal.SIGKILL)').replace('cast("dict[str, object]", rows[0][1])["reason"]','rows[0][1]["reason"]')
        text=text.replace('    assert not state.live_authorized and not receipt.outcome.fallback_noted','    assert not state.live_authorized\n    assert not receipt.outcome.fallback_noted')
    (W3/p).write_bytes(text.encode('utf-8'))
# Keep the first standalone causal test tracked until exact consolidation is independently qualified.
proof={'baseline_head':baseline['head'],'baseline_raw':baseline['log_sha256'],'baseline_outcome':report['outcomes'],'remedy_READY':hashlib.sha256((R/'READY.json').read_bytes()).hexdigest(),'goal2_before':hashlib.sha256(old.encode()).hexdigest(),'goal2_original_methods_held':True,'new_poison_method_only_plus_existing_fd_RDWR':True,'goal3_local_nonoptional_read_head':'Use actual read result, no production assert or omitted None guard','standalone_causal_test_retained':True,'no_size_readiness_claim':True,'native_after_unrun':True}
(out/'ADOPTION-PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
exe=str(B/'.venv/Scripts/python.exe')
for root,paths,tag in [(W2,['src/trader/sys/service/control_fallback_files.py','tests/unit/service/test_control_fallback_files.py'],'goal2'),(W3,paths3+['tests/unit/service/test_control_fallback_temp_failure.py'],'goal3')]:
    for path in paths:
        p=root/path;s=p.read_text(encoding='utf-8');c=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=root,input=s.encode('utf-8'),capture_output=True,check=True)
        assert ast.dump(ast.parse(s))==ast.dump(ast.parse(c.stdout.decode('utf-8')));p.write_bytes(c.stdout)
    for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(out/(tag+'-mypy')),*paths])]:
        c=subprocess.run([exe,'-I','-B','-m',*args],cwd=root,capture_output=True);raw=c.stdout+c.stderr
        (out/f'{tag}-{name}-first.log').write_bytes(raw)
        print(tag,name,c.returncode,raw.decode('utf-8',errors='replace')[:4000],flush=True)
        if c.returncode:raise SystemExit(c.returncode)
