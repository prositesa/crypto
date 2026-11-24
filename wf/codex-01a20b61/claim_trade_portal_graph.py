from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61')
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!='a09e2d448e5b09a6f7572310525deba44c1333ed':
    raise RuntimeError('Coordination moved')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8')
a='- **P6-DEFAULT-PORTAL-TLS-SOURCE16-LEASE-20261124'
line='''- **P6-TRADE-PORTAL-GRAPH-SOURCE8-LEASE-20261124:** Root Codex01a20b61/win-naji delegates p6_canary_delivery finite8 disjoint tracked paths in new WT/branch from clean59016bd750c82c31467cf7a4bf73207fda908a67 (product identical a4/e900; old proposals retained). NEW scripts/linux_trade_portal_control.py; NEW scripts/linux_trade_portal_data.py; scripts/linux_gate.py ONLY additive closedcase/courier/sourcepins/findings/fence and NEWcase-only pre-byte bootstrap/OID exclusion; scripts/linux_si9_root_control.py ONLY ROLE_PRECONDITIONS newcase row; NEW tests/unit/service/trade_portal_native_controls.py; NEW tests/unit/service/test_trade_portal_native_controls.py; NEW tests/unit/scaffold/test_linux_trade_portal_control.py; tests/unit/scaffold/test_linux_gate_precondition.py ONLY newcase literal/CASES/directfixtures. No Source16 server/Kernel/IMAGE/build/Dockerfile, financial, Store, schema or production-source lease; preserve original Core10/Brain/CLI/disposition/Clock2/historical80573+8bcc and all generic32MiB/wheel/180s/target/UID/command/capability/deadline/cleanup guards. Actual Hub+one BinanceClockBundle/rawHTTPDATA/Core1001/Portal1002/deploy1003 required, no private-allowset/UID mocks/second poller. Newcase-only exactlegacy/data1000:1000/0750 sameinode metadata window is a reviewed proposal pending actual negative/positive Linux/native census, not profile acceptance: fixed readonly1000 metadata child under original Root broker may transfer heldFD viaSCM_RIGHTS without payload/key/bootstrap reads; refuse live/foreign/uncertain ownership before mutation. No addedCAP or manualSSH; restore sameinode originaluid/gid/mode only after owned children/FDs/prefix retirement, ctime change honestly retained, uncertain restore holds reservation/debt. Same integrated actual source review/full officialtool scopes/actual native/default acceptance required. Root retains all other Gate/helper paths and custody returns only on terminal handoff. No test2 borrowing.

- **P7-OFFICIAL-IDENTITY-PROFILE-AUDIT-20261124:** read-only source audit finds existing RouterTarget accepts frozen ROOT/.cache/sync-router/manifest.json identity-only public PATH metadata, with fixedtarget/test2 host unaffected. A governed exactprofile staging can bind canonical public manifestSHA/currentqualifiedb9/identityPATH/explicitclosedtarget without key read/copy or Gate source change; P7 alone validates and executes. This is a proposed existing interface input, not observed network success, agentcause proof, census, ACK or reservation release. Full deploy manifest must not be copied into an incident metadata freeze.

'''
if t.count(a)!=1 or 'P6-TRADE-PORTAL-GRAPH-SOURCE8-LEASE-20261124' in t:
    raise RuntimeError('Unexpected lease anchor')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent writer')
p.write_bytes(t.replace(a,line+a,1).encode('utf-8'))
print('Prepared finite graph8 lease and read-only official profile finding')
