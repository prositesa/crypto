from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-healthz-author-v1'
def git(*args):
    return subprocess.run(['git', *args], cwd=W, capture_output=True, check=True).stdout.decode('utf-8').strip()
assert git('branch', '--show-current') == 'codex/p6-public-core-healthz'
assert git('diff', '--cached', '--name-only') == ''
head = git('rev-parse', 'HEAD')
assert head == 'c45f75fd13a6b00afd2342fd8751a53c3cadf8a4'
proposal = E / 'ARCHITECTURE_INPUT_AMENDMENT_PROPOSAL.json'
p = json.loads(proposal.read_text(encoding='utf-8'))
out = E / 'ARCHITECTURE_INPUT_QUALIFICATION_BEFORE_EDIT.json'
assert not out.exists()
d = {'status': 'EXISTING_SOURCE9_LEASE_COMPANION_NOT_NEW_ROOT_RELEASE_NOT_SCANNER_CREDIT',
     'before_head': head, 'source9_claim': '210960b0+d057ebf1+972ec3b0',
     'scope_basis': 'Root claimed finite3 read/disable/health ROLE DATA and exact3 owner IPCpurpose/grants; same2 architecture paths already owned; no additional path/verb/general grant',
     'proposal': str(proposal), 'proposal_sha256': hashlib.sha256(proposal.read_bytes()).hexdigest(),
     'old_function_deltas': p['proposed_exact_dependent_old_functions'],
     'raw_numbers': 'PROSPECTIVE_FROM_LITERAL_SOURCE_ONLY_NOT_ORIGINAL_SCANNER_MEASURED',
     'actual_original_scanner_owner': 'Root before gate acceptance; author cannot run Docker/native/scanner',
     'no_business_payload_oracle_changes': True, 'newtable_or_newrule': False}
out.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
idx = [i for i, line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ9 ' in line]
row = [i for i, line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx) == len(row) == 1
lines[idx[0]] = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ9 SOURCE9_ARCH_INPUT_COMPANION_BEFORE_OLD_INPUT_EDIT; '
 'Sameclaimedfinite3 source9/Draft198, no newRootrelease or capability. Source4 WIP c45f/71eee/2543 staticPASSb84d immutable38fa; sourceproducer finiteBaseModel.__init__ row WIP staticPASSd187, wholeoldprefix held. '
 'Existingarchitecture2 sourcelease explicitly extends onlythirdhealthpurpose: beforeeditproposal372faeee+ARCHITECTURE_INPUT_QUALIFICATION_BEFORE_EDIT names exact7 dependent helpers/tests; old165definitionAST held beforeedit. '
 'Corefiniteimports addhw/CodeType, exactread/disable/health callsite identity/order, oldNETraw/count andallraw union input literals prospectively update onlyforthatone call; oldmutantpayloads/oracles unchanged, no newtable/rule. '
 'Rawcounts prospective AST ONLY untilRootoriginalscanner; no scanner/runtime/PG/pytest/nativecredit. Newhealthpositive+12causalAST cases/finite3fixture static3774; literalmutantparse/inverse00bb notcallbackexecution. '
 'Sibling owns ONLYnewtest underfe9895eb; others8+GitHF ownerSBox. Originalclaims210960+d057+972/MF321fixed/noMFedit; oldsafe-response/read/disablebusiness held exceptexplicitrows2->3. '
 'NEXT finish9/static/inverses/CP thenRootoriginalscanner+integratedreview/gates separately; full6/default/TLS/pairedhealthRootfacts/deployOPEN, realaccountsBLOCKEDP7P8, sync57150LOCKHELD1/no mirrorcredit.\n')
lines[row[0]] = ('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox source9 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'Source4 WIP c45f/staticPASS; beforeedit source9 finite3 architecture input companion/proposal372f recorded, only7 dependent helper/input changes preserving oldmutantoracles. RawcountsASTprospective/scannerUNRUN. Newhealthpositive+12controls/finite3fixture WIP; siblingonlynewtest. NEXT final9/static/proof/CP, no runtime/native/full6 credit. |\n')
text = ''.join(lines)
old = 'ربط الأدوار والحراس المعمارية والاختبارات الجديدة باقية، والتشغيل لم يبدأ.'
new = 'اكتمل ربط الأدوار وثبتت ملفات الاختبار الحالية ثابتًا؛ يجري ربط الحارس بالعملية الثالثة مع حفظ بيانات الاختبارات القديمة، والتشغيل لم يبدأ.'
assert text.count(old) == 1
text = text.replace(old, new)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='')
git('add', '--', 'docs/HANDOFF.md')
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
git('commit', '-m', 'docs: bind health architecture inputs before finite third-purpose edit')
git('push', 'origin', 'HEAD:refs/heads/codex/p6-public-core-healthz')
after = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-public-core-healthz').split()[0] == after
published = {'head': after, 'push_verified': True, 'companion_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'source_unstaged_not_part_of_this_commit': git('status', '--porcelain')}
(E / 'ARCH_INPUT_COMPANION_PUBLISHED_BEFORE_EDIT.json').write_text(json.dumps(published, indent=2) + '\n', encoding='utf-8')
print(json.dumps(published, indent=2))
