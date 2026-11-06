from pathlib import Path
import hashlib
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
names=['tests/architecture/rules/scope_sb.py','tests/architecture/rules/scope_brain.py']
tree=ROOT/'.claude/worktrees/p6-attestd-runkinds'
proof={'owner':'Root serialized companion ONLY; UID/E11/p6 do not edit rules','paths':names,'total_leased_paths':42,
 'source_pins':{n:hashlib.sha256((tree/n).read_bytes()).hexdigest() for n in names},
 'effective_owner':'Brain B6 official logout/REMOVE afterlogout (PLAN903), AMENDMENT6 B6 native attestd1120/root helper transport (1567+), B7 HUMAN operation journal; SI4.7 local attestor. Current brainc588/SI7298/precedenceebf512; original three-row direct-spawner draft is superseded by AM6. No new product verb/runtime UID/network destination.',
 'exact_expected_findings':[
  ['src/trader_safebox/attestd/account_core_rpc.py','SCOPE-NET','calls sock_connect'],
  ['src/trader_safebox/attestd/account_core_rpc.py','SCOPE-NET','calls sock_sendall'],
  ['src/trader_harness/supervisor/account_control.py','SCOPE-NET','calls open_unix_connection']
 ],
 'semantic_companion':'Existing Core status_rpc rows must accurately name its distinct closed ACCOUNTOP current/claim/cancel/complete dispatcher as well as original STATUS; no borrowed STATUSpurpose authority or UID widening. account_control row includes genuine preexisting H2 STATUS and new ACCOUNTOP transport at same fixed attestd peer.',
 'mandatory_proof':'Only actual assembled source violations/call sites and public fixed endpoints; before/after actual architecture tests and meaningful wrongpath/purpose/UID refusal tests. No generic path exemption, skipped tests, weakened restricted pins or allowed arbitrary endpoints.',
 'classification':'Any added SCOPE-NET finding is PERMISSION_WIDENING for release classification, at least CORE/TW7 and its receipt requirements; SafeBox changes remain SAFE_BOX as applicable. No initial-image/development cap inference or approval/review/gate waiver.',
 'status':'PRECLAIM_ONLY; no rule edits yet; source/final native/gates/integratedreview/verifiedmerge/deploy/phase acceptance OPEN'}
out=HERE/'ROOT_SCOPE_COMPANION_PREFLIGHT.json';assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'
line=next(x for x in lines if x.startswith(prefix)).replace('exact40 disjoint','exact42 disjoint')
line+=(' BEFORE any rule edits Root exact architecture companion lease tests/architecture/rules/scope_sb.py +scope_brain.py (40to42), ROOT_SCOPE_COMPANION_PREFLIGHT.json. '
 'Only actual newaccount_core_rpc sock_connect/sock_sendall and existingH2/newaccount_control open_unix_connection at fixed native endpoints; accurate distinct ACCOUNTOP purpose on existing server rows. '
 'No STATUSpurposeborrow/UIDwidening/arbitraryendpoint/genericexception/restrictedpin change. AddedNET is release PERMISSION_WIDENING at leastCORE/TW7/receipts, SAFE_BOXclassification retainedwhereapplicable, no review/approval/gatewaiver. '
 'Native architecture on actualassembledsource and refusal/mutation proofs required beforequalification; rulesstillUNEDITED.')
leaseprefix='  Exactlease (';lease=next(x for x in lines if x.startswith(leaseprefix));assert all(n not in lease for n in names)
lease=lease.replace('40 paths;','42 paths;').replace('exact account-book retry producer','exact account-book retry producer + Root exact architecture companions')[:-1]+', '+', '.join(names)+'.'
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |';row=next(x for x in lines if x.startswith(rowprefix)).replace('exact40 disjoint','exact42 disjoint')
update(ROOT,checked(ROOT,'git','rev-parse','HEAD'),'docs: claim exact account-operation architecture companions and strict release classification',[(prefix,line),(leaseprefix,lease),(rowprefix,row)],
 '- ROOT حُجز توثيق استثناءات الاتصال المحددة للعملية الجديدة في فحص المعمارية، دون توسيع المستخدمين أو الوجهات. ستبقى خاضعة لتصنيف الصلاحيات وفحوص الرفض والقبول؛ لا إعفاء للمرحلة أو النشر.')
