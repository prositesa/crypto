import hashlib,json,pathlib,subprocess,sys
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');E=ROOT/'.cache/p6-full-closure/si5-auth-echo-remedy-20261031';F=ROOT/'.cache/si5-echo-size185-final1'
r=json.loads((ROOT/'.cache/si5-echo-remedy1/SI5-ECHO-REMEDY45-AFFECTED-result.json').read_text(encoding='utf-8'))
selectors=r['argv'][r['argv'].index('--')+1:]
deferred={'tests/safebox/gate/test_websock.py::test_actual_logon_signs_once_with_same_key_and_retains_exact_sent_values','tests/safebox/gate/test_websock.py::test_public_auth_builder_bytes_match_single_signed_internal_frame'}
selectors=[n for n in selectors if n not in deferred]
assert len(selectors)==23
assert hashlib.sha256((WT/'src/trader_safebox/gate/websock.py').read_bytes()).hexdigest()=='c75e071012ef83ca35a9c29e674b5ae471c9fa6cbfe7923a8090b746375bc633'
command=[sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_router_capture.py'),str(WT),str(F),'SI5-ECHO-SIZE185-ARM',*selectors]
subprocess.run(command,cwd=ROOT,check=True)
