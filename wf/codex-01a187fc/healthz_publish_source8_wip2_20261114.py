from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'public-healthz-author-v1'
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(*args):
    return subprocess.run(['git', *args], cwd=W, capture_output=True, check=True).stdout.decode('utf-8').strip()
assert git('branch', '--show-current') == 'codex/p6-public-core-healthz'
assert git('diff', '--cached', '--name-only') == ''
assert git('rev-parse', 'HEAD') == '91a33ce57dbfcfa2b279e5d89b424a359f628b29'
proof_path = E / 'source8-preservation-v1/PROOF.json'
proof = json.loads(proof_path.read_text(encoding='utf-8'))
paths = list(proof['sources'])
raw = {p: (W / p).read_bytes() for p in paths}
assert all(sha(b) == proof['sources'][p]['after_sha256'] for p, b in raw.items())
static = json.loads((E / 'static-source8-001/RESULT.json').read_text(encoding='utf-8'))
assert all(row['exit'] == 0 for row in static['checks'].values())
assert {p: sha(b) for p, b in raw.items()} == static['sources']
agents = W / 'AGENTS.md'
original_agents = (E / 'before/AGENTS.md').read_bytes()
assert agents.read_bytes().startswith(original_agents)
assert agents.read_bytes()[len(original_agents):].decode('utf-8').count('Retaining an adapter object') == 1
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
idx = [i for i, line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ9 ' in line]
row = [i for i, line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx) == len(row) == 1
lines[idx[0]] = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ9 SOURCE8_WIP_STATIC_PRESERVATION_PASS_FINAL9_PENDING; '
 'SBox HealthW/Draft198 own8+GitHF; sibling fe9895eb exclusivelyownsnewtest notstagedhere. Originalclaims210960+d057+972 andinputcompanion91a/33b preserved. '
 'Source8 exactRuff/format/strictMypy PASSfe1d15e7; immutable source8-preservation-v1/PROOF.json SHA90130b6d confirmswholewireprefix/read-disable/safector/factory3/oldmutantparams-oracles andwholebyteinverse; ONLYdeclared finite3 list/rawinputs changed. '
 'Rootactualoriginalscanner705255ce on38fa measured13raw=old12+oneCorehealthUnixcall, no newSTREAM/process/networkpurpose; finalapp/corebytesexactscanned, laterwire/securitystorage/MRO/localdispatchdelta qualifiedSOURCEONLY; no newscannerexecution claimed. '
 'Independent H1mutableadapterstorage/H2inheritedconstructorpath/H3postyieldforeignmethod dispatch sourcefixes implemented, exact2static98f7, causalruntimecontrolsUNRUN. Finiteproducerrawstorage+nativevalidator/serializer/class/getter/metaclass original paths beforecode; localretained current.check beforecurrent.function afteryield. '
 'OneAGENTSlesson addedsamecommit; oldSource4 WIP c45f/38fa historicalpartial, notfinalIR. Source8 includesexact3 identity-ownedhealthchannelcontexts/no genericgrant; ROLE DATA only not1001/1002/1003credit. '
 'Initialstatics/patchprecondition refusal preserved; old142RED/FIRST3/35passes/sourceboundretained, no replays. NEXT siblingfrozenreturn+source9static/inverse/census/CP+integratedRootreview thenHOLD; no runtime/PG/Docker/native/router/main/sharedmemory. '
 'Phase6/fullpairedhealthRootfacts/default/TLS/cohort/wholegates/merge/release/deployOPEN, realaccountsBLOCKEDP7P8. Originalsync57150LOCKHELD1 nooverride/fullmirrorcredit.\n')
lines[row[0]] = ('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox source9 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'Source8 WIP staticPASSfe1d/proof9013; Rootoriginalscanner13raw7052, source-onlyH1/H2/H3 fixes98f7 +newcontrolsUNRUN. Prefix/oldbusiness/mutantoracles/tableidentities held; onlyfinite3inputdelta. Siblingownsnewtest; NEXT final9static/census/CP/IR, no runtime/native/full6 credit. |\n')
text = ''.join(lines)
old = 'اكتمل مصدر أولي مترابط لفحص الصحة العام واجتاز فحص أربعة ملفات ثابتًا؛ اكتمل ربط الأدوار وثبتت ملفات الاختبار الحالية ثابتًا؛ يجري ربط الحارس بالعملية الثالثة مع حفظ بيانات الاختبارات القديمة، والتشغيل لم يبدأ.'
new = 'اجتازت ملفات فحص الصحة الثمانية الفحص الثابت وإثبات حفظ المصدر القديم؛ أكد الفاحص الأصلي أن الزيادة اتصال صحة واحد فقط. أُصلحت ملاحظات حفظ أصل المحلل واستئناف الحارس، وتُجمع الاختبارات الجديدة قبل التشغيل الذي لم يبدأ.'
assert text.count(old) == 1
text = text.replace(old, new)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='')
git('add', '--', *paths, 'AGENTS.md', 'docs/HANDOFF.md')
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(paths + ['AGENTS.md', 'docs/HANDOFF.md'])
git('commit', '-m', 'wip(portal): close finite health origins and third-channel guards')
git('push', 'origin', 'HEAD:refs/heads/codex/p6-public-core-healthz')
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-public-core-healthz').split()[0] == head
d = {'head': head, 'tree': git('rev-parse', 'HEAD^{tree}'), 'count': len(git('ls-tree', '-r', '--name-only', 'HEAD').splitlines()),
     'source8': {p:sha(b) for p,b in raw.items()}, 'proof_sha256': sha(proof_path.read_bytes()), 'static_sha256': sha((E / 'static-source8-001/RESULT.json').read_bytes()),
     'push_verified': True, 'newtest_not_staged_by_author': True, 'remaining': git('status', '--porcelain')}
(E / 'SOURCE8_WIP_PUBLISHED.json').write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
print(json.dumps(d, indent=2))
