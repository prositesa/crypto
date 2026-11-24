from pathlib import Path
import subprocess
repo=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-trade-join-01a20b61');area=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-trade-market-01a20b61')
p=repo/'tests/unit/marketdata/test_trade_display_owner.py';s=p.read_text(encoding='utf-8')
s=s.replace('            assert page.rows and all(row.ticker24h is not None for row in page.rows)','            assert page.rows\n            assert all(row.ticker24h is not None for row in page.rows)',1)
s=s.replace('                assert detail is not None and detail.recent_trades[-1].trade.aggregate_id == 50','                assert detail is not None\n                assert detail.recent_trades[-1].trade.aggregate_id == 50',1)
s=s.replace('            assert detail is not None and detail.recent_trades == ()','            assert detail is not None\n            assert detail.recent_trades == ()',1)
old='''            assert all(
                rows[name].ticker24h is not None
                and rows[name].ticker24h.source is DataSource.STREAM
                for name in ("BTCUSDT", "BTCUSD_PERP")
            )'''
new='''            for name in ("BTCUSDT", "BTCUSD_PERP"):
                ticker = rows[name].ticker24h
                assert ticker is not None
                assert ticker.source is DataSource.STREAM'''
if old not in s: raise RuntimeError('Inspect actual formatted ticker assertion')
s=s.replace(old,new,1);p.write_text(s,encoding='utf-8',newline='\n')
python='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe';subprocess.run([python,'-m','ruff','format','--no-cache','tests/unit/marketdata/test_trade_display_owner.py'],cwd=repo,check=True,encoding='utf-8')
commands=[['ruff','check','--no-cache','tests/unit/marketdata/test_trade_display_owner.py'],['mypy','--strict','--cache-dir',str(area/'hub-control-mypy-v1'),'tests/unit/marketdata/test_trade_display_owner.py']]
for i,args in enumerate(commands):
 out=area/f'hub-control-static-v2-{i}.stdout.txt';err=area/f'hub-control-static-v2-{i}.stderr.txt'
 with out.open('wb') as o,err.open('wb') as e: subprocess.run([python,'-m',*args],cwd=repo,check=True,stdout=o,stderr=e)
 print(out.read_text(encoding='utf-8')[-1000:],flush=True)
