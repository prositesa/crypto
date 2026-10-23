"""Three KR5 causal probes on isolated domain packages; never edit the working source."""
import hashlib
import json
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-kr5-book'
out=root/'.cache/continuation-20261024/kr5/mutations'
assert not out.exists()
out.mkdir(parents=True)
original=(tree/'src/trader_domain/ws_book.py').read_bytes()
text=original.decode('utf-8')
prefix='tests/unit/domain/test_kraken_ws_book.py::'
probes=[
 ('K5-1', 'if frame.seq != last_id + 1:', 'if frame.seq < last_id + 1:',
  prefix+'test_gap_duplicate_and_old_frame_withdraw_until_snapshot'),
 ('K5-2', '        if quantity == _ZERO:\n            if price not in self.quantities:',
  '        if quantity == _ZERO:\n            return True\n            if price not in self.quantities:',
  prefix+'test_buy_sell_zero_delete_and_snapshot_replace_never_accumulate_old_levels'),
 ('K5-3', '        super().__init__(product_id, MAX_LEVELS_PER_SIDE, full_depth=True)',
  '        super().__init__(product_id, MAX_LEVELS_PER_SIDE, full_depth=True)\n'
  '        if not hasattr(KrakenBookSync, "_connection_window"):\n'
  '            KrakenBookSync._connection_window = self._window\n'
  '        self._window = KrakenBookSync._connection_window',
  prefix+'test_interleaved_products_keep_independent_sequence_and_absolute_quantities'),
]
records=[]
for name,needle,replacement,test in probes:
    assert text.count(needle)==1,(name,text.count(needle))
    scratch=out/name
    package=scratch/'src/trader_domain'
    shutil.copytree(tree/'src/trader_domain',package,
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.egg-info'))
    mutated=text.replace(needle,replacement,1)
    compile(mutated,str(package/'ws_book.py'),'exec')
    (package/'ws_book.py').write_text(mutated,encoding='utf-8')
    env=dict(os.environ)
    env['PYTHONPATH']=os.pathsep.join(map(str,[scratch/'src',tree/'src',tree]))
    code='import pathlib,sys; import trader_domain.ws_book as b; '
    code+=f'assert pathlib.Path(b.__file__).is_relative_to(pathlib.Path({str(scratch)!r})),b.__file__; '
    code+='print("MUTANT_SOURCE",b.__file__,flush=True); import pytest; raise SystemExit(pytest.main(sys.argv[1:]))'
    xml=scratch/'pytest.xml'
    command=[str(root/'.venv/Scripts/python.exe'),'-B','-c',code,'-q','-p','no:cacheprovider',
             '--basetemp='+str(scratch/'tmp'),'--junitxml='+str(xml),test]
    log=scratch/'pytest.txt'
    with log.open('w',encoding='utf-8') as handle:
        done=subprocess.run(command,cwd=tree,env=env,stdout=handle,stderr=subprocess.STDOUT)
    suites=ET.parse(xml).getroot().iter('testsuite')
    counts={key:0 for key in ('tests','failures','errors','skipped')}
    for suite in suites:
        for key in counts:
            counts[key]+=int(suite.get(key,'0'))
    killed=(done.returncode==1 and counts['failures']>0 and counts['errors']==counts['skipped']==0
            and 'AssertionError' in log.read_text(encoding='utf-8'))
    record={'mutation':name,'test':test,'exit':done.returncode,'counts':counts,'killed':killed,
            'mutated_source_sha256':hashlib.sha256((package/'ws_book.py').read_bytes()).hexdigest()}
    records.append(record)
    assert (tree/'src/trader_domain/ws_book.py').read_bytes()==original
    print(json.dumps(record),flush=True)
    assert killed,(name,log.read_text(encoding='utf-8')[-4000:])
(out/'result.json').write_text(json.dumps({'baseline_source_sha256':hashlib.sha256(original).hexdigest(),
                                        'working_source_unchanged':True,'probes':records},indent=2),encoding='utf-8')
