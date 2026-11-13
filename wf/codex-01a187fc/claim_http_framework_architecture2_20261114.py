from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
BASE = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
B = BASE / 'portal-http-runtime-next-v1'
E = B / 'framework-architecture2-claim-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == '1d59796f72cdb27b32b90078ce3be2aa29f80859'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
scanner = B / 'original-http-scope-scan-v1/actual-v1/RESULT.json'
assert sha(scanner.read_bytes()) == '68f68dd014c78c0f515341ff30b906898be913ec549bab392647312708f2097b'
qual = B / 'composed-input-qualification-v1/RESULT.json'
assert sha(qual.read_bytes()) == '9ad86d64e44e7ec6442ddf67066dcdcb04515e129062983a5900bd873d7fca79'
paths = ['tests/architecture/rules/scope_portal.py', 'tests/architecture/test_tripwires.py']
pins = {n: sha((W / n).read_bytes()) for n in paths}
assert pins[paths[0]] == '4e0993d8303b3f524c46930985c9decf64d2fa16f568cfab3de65f123efe72db'
assert pins[paths[1]] == 'e812757172a70eb8c7e64643b53288e5a7d4cd35a55b12a31579815b3c450221'
E.mkdir()
for name in paths:
    p = E / 'BEFORE' / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((W / name).read_bytes())
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; delegatedRootarchitecture2 /root/p6_safebox_failure; parentRoot exclusive Git/index/HF', 'base': '1d59796f72cdb27b32b90078ce3be2aa29f80859', 'paths2_before': pins,
    'actual_original_scanner': sha(scanner.read_bytes()), 'composed_input_qualification': sha(qual.read_bytes()),
    'new_exact_rows': [['src/trader_dash/app.py', 'SCOPE-NET', 'imports fastapi'], ['src/trader_dash/app.py', 'SCOPE-NET', 'imports starlette']],
    'scope': 'Separate finite identity-owned APP framework table2 in scope_portal; import+exactlyone ALL_GRANTS append in test_tripwires, new context/count/mutant controls only. Keep HTTP7/Pair4/Core2 rows/identities/contexts/old131 function bodies exact. Security3POST findings inherited and covered by existingHTTP7; no new STREAM grant. Original scanner/conftest/scope.py unchanged.',
    'context': 'Only actual FastAPI binding and TYPE_CHECKING starlette.types Message/Receive/Scope/Send imports in approved app; no new arbitrary framework targets. Production create_app mandatory one core_path data argument/no defaults/callback or authenticated flags; _framework exact native owner composition/single FastAPI debugFalse/docs disabled and existing root mount. Do not mirror all business method bodies; source5 C0 covers actual auth/lifetimes. Original scanner must still refuse any unrelated net/listener/provider/credential/process capability. No TCP/listen/Uvicorn or write permission from these import rows.',
    'controls': 'Actual raw finding counts/identity-owned table2/exactoncewiring and context; genuine current source and AST-normalized positive, finite changed-import-target, debug/docs exposure or factory auth-flag/default mutations, plus any extra networkcall remaining ungranted. Use literal selectors/reservedrequest check; allolddefinition business ASTs exact. Meaningful context proof, no presence-only guard or scanner fork.',
    'fixed': 'Source5 final7320/C02ad647/52UNRUN, all product9/current37/old fixture/domain/old91/package/deps/config unchanged. Root adds no route/authDTO/nativeRole/default/Rootgrant. Capability2 only citing existingL12/B11; source acceptance/native roles remain open.',
    'next': 'Author2 exactRuff/format/strictMypy/inverse/old131AST/newselectorcensus/checkpoint ->HOLD. Rootpreserve+integrateddelta/sourceH/Tbridge/defaultPG2542 then actualhealthy1; no pureAST result labeled pytest/native/phaseacceptance.'}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME' in p]
assert len(ids) == 1
parts[ids[0]] += ' ACTUAL ORIGINALSCAN68f68dd0/nativecachedLinux/realconftest/sourceheld shows ONLYnewNET2 appimportsfastapi/starlette; securityPOST3 inheritedcoveredHTTP7/noSTREAMchange. Composedinput9ad86d64 holdsall5C0/Portal9/Current37/actual23/codeconfig/package/effectivepins. BEFOREEDIT ROOTARCH2 CLAIM ' + stamp + ': finiteAPP2table+oncewiring/newcontext/causalmutant tests underframework-architecture2-claim-v1; delegatedSBoxactingRootONLY2paths, parentGitHF/index. OldHTTP7/Pair4/Core2/131definitions/source5allfixed, no listener/run/newHTTPsend/credentials/process/Rootauthority. Nextstatic2/inverse/census/freeze/Rootdelta ->observed2542defaultPG/actualhealthy1; native/default/remainingownedB11/full6OPEN.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = lines[ids[0]].rstrip(' |') + ' Actualoriginalscan68f68 newNET2frameworkimports ONLY; inherited3POSTHTTP7held. ROOTarchitecture2BEFOREEDITclaim finiteAPP2/context/no listener, source5C0fixed; defaultPG/healthy1next. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- أُغلقت مراجعة مصدر ربط المتصفح، وضُمّت مدخلات الإقلاع')]
assert len(ids) == 1
lines[ids[0]] = '- تأهلت مدخلات ربط المتصفح المجمعة، وحدد الماسح الأصلي استيرادَي إطار الويب فقط لإضافتهما إلى قائمة الصلاحيات المحددة وضوابطها. المصدر ثابت ومراجع، ولا صلاحية استماع أو إرسال جديدة؛ التشغيل السليم والحالات٥٢ والقبول الأصلي باقية.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim exact HTTP framework import grants and context guards'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'source2_release_now': True, 'source5_and_product_unchanged': True, 'new_import_rows_only': 2, 'native_or_runtime_acceptance': False}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_FRAMEWORK_ARCHITECTURE2_CLAIM_PUSHED', head)
