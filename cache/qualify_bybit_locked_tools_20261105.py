from pathlib import Path
import ast,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');archive=root/'.cache/continuation-20261024/linux-archives/P5-BYBIT-MARGIN-ACTUAL-57b';label='P5-BYBIT-MARGIN-LOCKED-TOOLS-57b'
record=json.loads((archive/f'tool-{label}-result.json').read_text(encoding='utf-8'));log=archive/f'tool-{label}.log';assert record['exit']==record['acceptance_exit']==0 and record['source_unchanged'] and hashlib.sha256(log.read_bytes()).hexdigest()==record['log_sha256']
text=log.read_text(encoding='utf-8');native=json.loads(next(l[len('LINUX-GATE-RESULT '):] for l in text.splitlines() if l.startswith('LINUX-GATE-RESULT ')))
expected={'ruff-check','ruff-format','mypy','lint-imports','lock-verify'};assert expected<=set(native['steps']);assert all(s['exit']==0 for s in native['steps'].values());assert native['machine']=='x86_64' and native['python']=='3.14.8'
qualification={'head':record['head'],'inner_cli_exit':0,'all_actual_locked_tool_steps_green':True,'source_unchanged':True,'log_sha256':record['log_sha256'],'outer_wrapper_exit':1,'outer_failure':'UnicodeEncodeError in console cp1256 ONLY at printing saved UTF-8 log after actual result and source check','original_error_preserved':True,'scope':'QUALIFIED_INNER_TOOLS_ONLY_NOT_WHOLE_GATE','whole_phase_accepted':False,'no_green_check_replayed':True}
(archive/'console-display-failure-qualification.json').write_bytes(json.dumps(qualification,indent=2).encode('utf-8'))
p=root/'.cache/continuation-20261024/run_pinned_tools.py';t=p.read_text(encoding='utf-8');assert 'sys.stdout.reconfigure' not in t;t=t.replace("root = Path('C:/Users/NSDAA/CRYPTO')","sys.stdout.reconfigure(encoding='utf-8', errors='strict')\nsys.stderr.reconfigure(encoding='utf-8', errors='strict')\nroot = Path('C:/Users/NSDAA/CRYPTO')");ast.parse(t);p.write_bytes(t.encode('utf-8'))
result='Actual57b lockedLinuxToolall INNERCLIexit0/all5ruffcheck+format+mypy+importcontracts+lockGREEN/sourceheld/log2f0b18da, Python3.14.8. Outerwrapper CP1256UnicodeEncodeError occurred ONLY printing already-savedUTF8log AFTERresult/sourcecheck; originalouterexit1 preserved, console-display-failure-qualification.json qualifies INNERTOOLS ONLY (no wholegate upgrade). Fixed only ignoredconsoleUTF8/outputlauncher; no source/test/payload change or GREENcheck rerun. PriorhostC:/Python314 ruff module unavailable wastoolenvfailure, notsourceerror. ActualNEW24 native next; no passes inferred. Originalcca9 baseline20FAIL3PASS EACH2846/8741 retained; reviewed3source+whole152testpins exact, oldtests unchanged; actualproducer231/whole237at57b. FullB2/positiveWS/atomicity/freshness/runtimebudget/genuinewallet/requiredgates/merge/full5+6 OPEN.'
for tree in [root/'.claude/worktrees/bybit-margin-facts',root]:
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 Bybit position margin correctness B2 '):lines[i]='- **P5 Bybit position margin correctness B2 CURRENT (Codex successor p8-gemini / win-naji; PR102DRAFT):** '+result;hits+=1
  elif line.startswith('| P5 Bybit position margin correctness B2 |'):
   c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' LatestB2: old23actual20FAIL3PASS EACH; source57b EXACTreviewedproduceradopted237ALL, innerlockedToolsGREEN2f0b qualified, outerconsole-onlyerrorpreserved. NEW24next, fullB2/phase5+6 OPEN. ';hits+=1
 assert hits==3,(tree,hits)
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: qualify actual locked tools and preserve console-only wrapper error'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
