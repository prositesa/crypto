from pathlib import Path
import ast,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/bybit-margin-facts';out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/old-fixture-disposition-20261105';out.mkdir(exist_ok=False)
changes={
'tests/unit/adapters/bybit/test_signed_reads.py':('test_positions_are_signed_and_flat_rows_are_zero', [('    reader = LoopbackReader(lambda _t, _p: (200, bybit_list(rows)))','''    def handler(target: str, _params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/v5/account/info":
            return 200, {
                "retCode": 0,
                "result": {"unifiedMarginStatus": 5, "marginMode": "ISOLATED_MARGIN"},
            }
        assert target == "/v5/position/list"
        return 200, bybit_list(rows)

    reader = LoopbackReader(handler)'''),('    assert reader.calls[0].params == {"category": "linear", "settleCoin": "USDT", "limit": "50"}','''    assert reader.calls[0].target == "/v5/account/info"
    assert reader.calls[0].params == {}
    assert reader.calls[1].params == {"category": "linear", "settleCoin": "USDT", "limit": "50"}''')]),
'tests/unit/adapters/bybit/test_user_stream.py':('test_position_and_wallet_rows_are_account_events',[('    assert short.margin_type is MarginType.ISOLATED\n    assert short.isolated_wallet == Decimal(24)','''    # These deprecated wire fields prove neither account mode nor isolated wallet.
    assert short.margin_type is MarginType.UNKNOWN
    assert short.isolated_wallet is None''')])}
proof={'lease':'ae21d7db12b0247ba7a68a99cecd0179b4191173','old_result':'194PASS2FAIL sourcec689/log673b53cd','files':{},'all_production_unchanged':True,'new24_test_unchanged':True}
before_product={p:hashlib.sha256((tree/p).read_bytes()).hexdigest() for p in ['src/trader/adapters/bybit/key_reads.py','src/trader/adapters/bybit/recon_reads.py','src/trader/adapters/bybit/user_stream.py','tests/unit/adapters/bybit/test_bybit_position_margin.py']}
for name,(fn,replacements) in changes.items():
 p=tree/name;raw=p.read_bytes();t=p.read_text(encoding='utf-8');syntax=ast.parse(t);node=next(n for n in syntax.body if isinstance(n,ast.FunctionDef) and n.name==fn);lines=t.splitlines(keepends=True);segment=''.join(lines[node.lineno-1:node.end_lineno])
 target=out/'original'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
 for old,new in replacements:assert segment.count(old)==1,(name,old);segment=segment.replace(old,new)
 updated=''.join(lines[:node.lineno-1])+segment+''.join(lines[node.end_lineno:]);after=ast.parse(updated)
 oldoutside=[ast.dump(n) for n in syntax.body if not(isinstance(n,ast.FunctionDef) and n.name==fn)];newoutside=[ast.dump(n) for n in after.body if not(isinstance(n,ast.FunctionDef) and n.name==fn)];assert oldoutside==newoutside
 p.write_bytes(updated.encode('utf-8'));proof['files'][name]={'original':hashlib.sha256(raw).hexdigest(),'after':hashlib.sha256(p.read_bytes()).hexdigest(),'only_function':fn,'ALL_other_functions_classes_globals_imports_AST_exact':True}
for name,sha in before_product.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha
python=root/'.venv/Scripts/python.exe';assert python.is_file();commands=[[str(python),'-I','-m','ruff','check',*changes],[str(python),'-I','-m','ruff','format','--check',*changes],[str(python),'-I','-m','mypy','--no-incremental',*changes]];checks=[]
for i,command in enumerate(commands):
 r=subprocess.run(command,cwd=tree,capture_output=True,text=True,encoding='utf-8');(out/f'check-{i}.log').write_bytes((r.stdout+r.stderr).encode('utf-8'));checks.append({'command':command,'exit':r.returncode})
 if r.returncode:break
green=len(checks)==3 and all(c['exit']==0 for c in checks);proof['checks']=checks;proof['focused_static_green']=green;(out/'proof.json').write_bytes(json.dumps(proof,indent=2).encode('utf-8'))
result='Actualc689 NEW24PASS EACH8946/1eb6/sourceheld+IR85d04/cleanup82a26, then OLDaffected6x86194PASS2FAIL673b retained. Exactleaseae21: correctedONLY2testfunctions, rawposition/stream payloads andallother194functions/helpers/imports/globals AST exact. Signedpositions fixture nowactualDATA accountInfo5/ISOLATED route; allquantity/leverage/mode/flat asserts held, originalpositionparamsassert movedtoactualcall1 plusaccountInfo target/emptyparamsasserts. PureWS legacyfields nowassertUNKNOWN/None, allotherprice/PnL/accountwalletasserts held; positiveWSactualproducerstillREQUIRED/notclaimed. Allproduction3/new152test bytes unchanged; '+('focusedRuff/format4+mypy2GREEN; exactfailed2 next, prior194+new24 retained underinputproof/no replay.' if green else 'STATIC_FAILED_WIP: nativeSTOP see old-fixture-disposition-20261105/proof.json; exactstaticcause next/no readiness.')+' Fullsourcecompatibility/currentarchitecture/wholegates/atomicREST/freshWS/actualconfigbudget/genuinewallet/runtime/merge/fullB2/5/6 OPEN.'
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 Bybit position margin correctness B2 CURRENT'):lines[i]='- **P5 Bybit position margin correctness B2 CURRENT (Codex successor p8-gemini / win-naji; PR102DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 Bybit position margin correctness B2 |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
assert hits==3
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'));subprocess.run(['git','add','docs/HANDOFF.md',*changes],cwd=tree,check=True);subprocess.run(['git','commit','-m','test(Bybit): bind legacy position fixtures to actual available account facts' if green else 'WIP: preserve exact Bybit fixture static failure before native checks'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip(),'static_green':green,'exact_failed2_next':green}))
if not green:raise SystemExit(1)
