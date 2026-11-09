from pathlib import Path
import datetime
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-price-target-integration'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/target-integration-v1'
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
source=json.loads((Q/'SOURCE_PORT.json').read_text(encoding='utf-8')); assert source['head']=='ee2d035f84cecb3f4fa50892311c164287aa065e'
entry=f'''ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID: FULL17:35 ACK ledger factual correction/sharedtool precision/devtools port. OldPG RED122 preserved, current89cf triage83 (50literal500/15fixedfor/18capturedsubprocess),39 no longer flags/no waivers added. Recon TRIAGE.json SHA4b78f8833aea461125d5223d0f13c0687cc004f7c5a85bdd988a0fab3515ee1f; actual11functional500 fixes5files plus currentflagged justifiedlinecomments RELEASED on separate SAMEproject guard-repair FROM9a; UIDtestjournal/Rootpricefile excluded pending exactline handoff. RootPRICE ordinary target port sourceee2d035f84cecb3f4fa50892311c164287aa065e complete: ONLY3tool/testfiles changed vsfcb; allproduct/price testbytesexactfcb;13criticaltargetnodesASTexactreviewed796b, originalinstalled-purposeallowlistheld (unrelatedPR166metadata/ADV12 prerequisites intentionallynotimported). Both realcherry-pick conflicts ALL3stages preserved, ordinary resolvedcommits037ca9/ee2d; no hidden tool replacement/no broadSI9merge. Sourceproof target-integration-v1/SOURCE_PORT.json. One workflow-prep assertion guessed3 targetpurposeoccurrences but actual4; stopped beforetests/native; immutable conflict snapshots retained, fixedpreflight completesALLinput/AST checks beforeeitherwrite (ledger records cost). Next OWNdetached freeze+currentofficialpregate, then originalfailedPRICE callback measurement ontest2 onlywhen preflight/sourcecontrols permit, parallelwithtest3single/max2. No normal READY or E2Eprogress from this toolport. NativePAPER frontier stays8d7startup/P4→FIRSTorderREFUSED; UIDscalar actualobservedpublisher implementing, operatingS9existing-stateadapter stillmissing; acceptedorder/durable/restart/full5/6 OPEN.
'''
def update(repo, ledger=False):
    assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=repo).strip()
    p=repo/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8')
    assert '## Now (current entries only)\n' in s
    s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
    old='CLAIMED: frozen PRICEfcb plus only target tool commits0e13/796b; verify actual source/static/selector then diagnostic native test2 while test3 single runs, max2. Original price W frozen. No phase acceptance.'
    new='SOURCE PORT ee2d complete:3tool/testfiles only,13criticaltargetnodes exact796b, allproduct/PRICE bytesexactfcb/oldRootpurposeheld. Own detached current preflight next; test2actualfailedPRICE diagnostic queued, max2 whiletest3single. No READY/E2E acceptance.'
    if old in s: s=s.replace(old,new,1)
    assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
    files=['docs/HANDOFF.md']
    if ledger:
        p=repo/'docs/spec/mistakes-ledger.md'; b=p.read_bytes(); t=b.decode('utf-8')
        anchor='|---|---|---|---|---|---|---|\n'
        row='| 2026-11-09 | Codex/Root | A target-port prep assertion assumed three literal purpose occurrences; actual source has four, and the first prepared file had already been written | Prep stopped; no test/native ran; original conflict stages retained | Count guessed before inspecting all immutable inputs | Automated prep now validates ALL source/AST inputs before either write and resumes from immutable saved conflict bytes without overwriting evidence | .cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/target-integration-v1; _wf/codex-01a187fc/resolve_price_target_port.py |\n'
        assert anchor in t and row not in t
        t=t.replace(anchor,anchor+row,1); assert p.read_bytes()==b; p.write_bytes(t.encode('utf-8')); files.append('docs/spec/mistakes-ledger.md')
    subprocess.run(['git','add','--',*files],cwd=repo,check=True)
    assert set(subprocess.check_output(['git','diff','--cached','--name-only'],cwd=repo).decode().splitlines())==set(files)
    subprocess.run(['git','commit','-m','Record exact target dependency port and guard preflight disposition'],cwd=repo,check=True)
    subprocess.run(['git','push','origin','HEAD'],cwd=repo,check=True)
update(R,ledger=True)
update(W)
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
F=R/'.claude/worktrees/run-price-target-port-pg'
assert not F.exists()
subprocess.run(['git','worktree','add','--detach',str(F),head],cwd=R,check=True)
(Q/'FROZEN.json').write_text(json.dumps({'source':source['head'],'head':head,'worktree':str(F),'native':'UNRUN'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/integration/run_root_current_pregate.py'),str(F),str(Q/'pg'),head,'ROOT-PRICE-TARGET-PORT'],cwd=R).returncode)
