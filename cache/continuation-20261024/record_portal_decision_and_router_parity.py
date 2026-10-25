from pathlib import Path
import json,hashlib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');b=root/'.cache/continuation-20261024';out=b/'portal-decision-and-home-router-readback';out.mkdir(exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();decision=root/'docs/spec/user-decision-2026-10-25-portal-secrets.md';content=decision.read_bytes();assert content.count(b'\n')==19;proof={'decision_path':'docs/spec/user-decision-2026-10-25-portal-secrets.md','decision_sha256':sha(decision),'source_commit':'62c5ea6a715c19724bea03f1abaeca15e3774599','user_confirmed_path_in_chat':True,'interpreted_scope':'portal entry/update of provider subscriptions and trading/exchange credentials allowed; exchange-site rotation unchanged; no LIVE/paidcallsbeforegates; AIneverreceivessecrets, no credentialfiles read','router_actual_system':'Linux aarch64','source_of_router_system':'actualread-onlySSH uname-sm execfed543','direct_sha256_tool_output':'actualread-onlySSH sha256sum exec1c528c','auto_deploy_changed':False,'router_writes':0}
known={'/data/archive/restart-venues.sh':'34b8861e13d8b3a64563f6cb281fb19657a402e416d55ad8c9d6b2201c6f869f','/data/archive/start-venues.sh':'685b46ca56df8166c77b7b4e7aa51bb86b8e14ab9219072994e1caa88e9cd7ac','/data/archive/venues.enabled':'9b7a7bd863194d84a583abb2ceebe5aea9835516e49296dc515b1bf3618f191c','/data/archive/venues.py':'cb4dd7297ebaee15c5c2765fb2a86e68ee7a339a23b215262c225fd75d83527e','/data/recorder/xv_replay_frames.json':'00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f'}
m=json.loads((root/'.cache/sync-router/manifest.json').read_text(encoding='utf-8'));inv=json.loads((root/'.cache/sync-router/inventory.json').read_text(encoding='utf-8'));assert m['auto_deploy'] is False;rows=[]
for entry in m['entries']:
 local=root/'.cache'/Path(entry['src']).relative_to('cache');digest=sha(local);remote=known.get(entry['dst'],inv['files'].get(entry['dst']));assert digest==remote;rows.append({'name':entry['name'],'dst':entry['dst'],'local_sha256':digest,'router_sha256':remote,'evidence':'actualdirectSSH' if entry['dst'] in known else 'actualbulkSSHinventory'})
proof.update(router_registered_files=rows,registered_all12_match=True,bulk_inventory_false_drift=5,inventory_snapshot_sha256=sha(root/'.cache/sync-router/inventory.json'),bulk_limit_cause='inventory_command uses find-xdev andsmalltextsize filters; excludes4archivepaths/large11.7MBreplay, directregisteredqueries match. deployremote_hashes already queriesexactdestinations. No recopy/restarts needed.');(out/'readback.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
ans=root/'docs/spec/readme-answers.md';old=ans.read_bytes();(out/'readme-answers.before.md').write_bytes(old);addition='''

## 2026-10-25 — Portal subscription and trading-credential entry

User explicitly confirmed the recorded decision in
[user-decision-2026-10-25-portal-secrets.md](user-decision-2026-10-25-portal-secrets.md),
committed62c5ea6a. Provider subscription/sign-in information and trading/exchange API
credentials may be entered and updated directly through the project portal. Actual API-key
rotation remains on the exchange website. This supersedes DP-03's blanket prohibition on
typing secrets in the browser for this portal flow. Use local HTTPS, access control and the
existing encrypted vault protections; no secret goes to AI/chat/source/logs. Official vendor
mechanisms and phase gates still apply; this authorizes no LIVE or paid calls before gates,
no present account activation request and no new vault/cross-import/LOCKED exception.

The user also reported returning to the home-router network. Actual read-only SSH now
answers Linux aarch64. All12 registered deployment files match: the bulk inventory's five
apparent differences were disproved by direct destination hashes, so no recopy or restart
was needed. auto_deploy remainsfalse; any future router changes use sync_state.py deploy.
''';assert b'## 2026-10-25 \xe2\x80\x94 Portal subscription and trading-credential entry' not in old;assert ans.read_bytes()==old;ans.write_bytes(old+addition.encode('utf-8'))
rules=root/'docs/spec/RULES-PRECEDENCE.md';oldr=rules.read_bytes();(out/'RULES-PRECEDENCE.before.md').write_bytes(oldr);amend='''

### User amendment of portal secret entry (2026-10-25)

The explicit [portal-entry decision](user-decision-2026-10-25-portal-secrets.md), confirmed by
the user and indexed in readme-answers, supersedes DP-03's blanket browser-entry prohibition:
provider subscriptions and trading/exchange credentials may be entered and updated through
the project portal. Key rotation still occurs on the exchange website. Local HTTPS, access
control, existing encrypted-vault protections, official mechanisms, no AI-visible secrets and
the phase gates remain; no LIVE or paid calls are authorized before their required gates.
''';assert b'### User amendment of portal secret entry (2026-10-25)' not in oldr;assert rules.read_bytes()==oldr;rules.write_bytes(oldr+amend.encode('utf-8'))
p=root/'docs/HANDOFF.md';oldh=p.read_bytes();(out/'HANDOFF.before.md').write_bytes(oldh);s=oldh.decode('utf-8');h=s.index('## Historical Now checkpoint before');cur,tail=s[:h],s[h:];cur=cur.replace('النشر ومزامنة ملفات الراوتر مؤجلان بطلب المستخدم.','اتصال الراوتر عاد، وملفات النشر الـ12 مطابقة فعليًا؛ لا حاجة لإعادة نسخها.',1);a=cur.index('- **Runtime / deferred actions:**');z=cur.index('- **Phase4 and accepted Linux CLOSED:**',a);cur=cur[:a]+'''- **Runtime / currenthome / credentialdecision:** product entirely LinuxCCR2116 separate
  containers; laptopdev/build/Linux-test/sync/browser only. User returnedhome; actualSSH
  Linuxaarch64. All12registeredrouterfiles matchcurrentexpectedbytes: bulkstatus5apparent
  differences omittedbyfind-xdev/size filters, all5directSSHhashes exact. Evidence
  portal-decision-and-home-router-readback/readback.json; no deploy/restarts needed,
  auto_deployfalse unchanged, futurewrites onlysync_state.py deploy. Routerreachability
  block isRESOLVED, notyetfullproductdeployment/L8/SI9. No credentialfiles read.
  NEWuserdecision62c5/portal-secrets.md readandindexed inreadme-answers+RULES-PRECEDENCE:
  subscription+tradingcredentialentry/update viaHTTPSportal allowed; rotationonexchange.
  ReplacesDP03browserblanketbanonly; AInevergetssecrets/officialmechanisms/phasegates remain.
  No LIVE/paidcalls/currentaccountactivation/fakecaptures/attest/pins. QSI3/A3 COREvaultuntil
  SI9 besideSB/sharedformat-KATDATAonly/no cross-import/TMP/LOCKED exception unchanged.
'''+cur[z:];a=cur.index('- **Workflow / NEXT:**');cur=cur[:a]+'- **Plan update applied narrowly:** exact19lineuserfile read, sourceplanbrain/p5/Linux hashes\n  unchanged; observercontract unaffected. handoff_audit NEW2implementation resumed onexisting\n  claim aftershortplan-check hold688b, no lostedits/no repeatedhistory oroldgates.\n'+cur[a:];lines=cur.splitlines();task='Router synchronization deferral';ix=[j for j,x in enumerate(lines) if x.startswith('| '+task+' |')];assert len(ix)==1;v=lines[ix[0]].split('|');v[3]=' HOME_REACHABLE actualSSH Linuxaarch64; all12registeredfiles exact (7inventory+5directhashes), bulkfalse5 explainedfind-xdev/sizefilters. auto_deployfalse unchanged/no deployment/restartneeded. Evidenceportal-decision-and-home-router-readback; productL8/SI9/realactivation separate. ';lines[ix[0]]='|'.join(v);cur='\n'.join(lines)+'\n';assert p.read_bytes()==oldh;p.write_bytes((cur+tail).encode('utf-8'))
for args in [('diff','--check','--','docs/spec/readme-answers.md','docs/spec/RULES-PRECEDENCE.md','docs/HANDOFF.md'),('add','--','docs/spec/readme-answers.md','docs/spec/RULES-PRECEDENCE.md','docs/HANDOFF.md'),('commit','-m','docs: apply portal credential decision and verify home router file parity'),('push','origin','main')]:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,check=True)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=mem.read_bytes();(out/'memory.before.bytes').write_bytes(old);at=old.index(b'name: pr-workflow');a=cur.index('## Now (');z=cur.index('## Work board (');prefix=('---\n\n## 2026-10-25 current: homeRouter12exact; portalentrydecision62c5; E0gateactive/SF1boundedclosed\n\nCanonicaloriginalsamecache/sharedmemory only. ClosedPR18+PR10 taskbranches frozen, oldsixrootcheckpoint writer prohibited. SourcekernelGrokNEW2claimed/resumed, no S09fixture untilactualauthenticatedfaultbridge.\n\n'+cur[a:z]+'\n## Historical metadata/content retained bytes\n\n').encode('utf-8');assert mem.read_bytes()==old;mem.write_bytes(prefix+old[at:]);rec={'main':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'decision_file_unchanged':decision.read_bytes()==content,'readback_sha256':sha(out/'readback.json'),'readme_sha256':sha(ans),'rules_sha256':sha(rules),'memory_sha256':sha(mem),'router_writes':0};(out/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n',encoding='utf-8');print(json.dumps(rec),flush=True)