from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
D = TA / 'observer2-actual-red1-record-20261117-v1'
HEAD = '0d1c05ffa8de6e8b18ebd30e021e21b2798d433a'
PROTECTED = 'deploy/router/bootstrap.toml'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
def save(name, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
    with (D / name).open('xb') as file:
        file.write(raw)
    return sha(raw)
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert git('branch', '--show-current').decode().strip() == 'claude/p5-primary-receiver'
assert not git('status', '--porcelain', '--', '.', ':(exclude)' + PROTECTED).strip()
index_raw = git('ls-files', '-s', '-z')
items = [row.split(b'\t', 1) for row in index_raw.split(b'\0') if row]
assert len(items) == 2596
assert [name.decode('utf-8') for meta, name in items if meta.split()[1] == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'] == [PROTECTED]
result_path = R / '.cache/p5-original-universe-producer-observer2-type1/RESULT.json'
result_raw = result_path.read_bytes()
assert sha(result_raw) == '0d4890d5966016a4586f62aa23700c05113ff3da6a262256cd6006e1d3dd4e48'
result = json.loads(result_raw)
assert result['status'] == 'RED' and result['process_exit'] == 1 and result['all_static2115_long_short_tools_metadata_identity']
assert result['before_sha256'] == result['after_sha256'] == 'f8c004ab0b5b517d8db8238532044fa3eb924863eaceae6e73f614d27ea86d62'
stdout = (result_path.parent / 'MYPY.stdout.txt').read_bytes()
assert sha(stdout) == result['stdout_sha256'] == '82f531e5c78edc966eb26b54f6824bf75b4e04bbc4e4fe80c0595f6cfa519fa1'
assert b':287: error:' in stdout and b'Found 1 error in 1 file' in stdout
at = datetime.now(timezone.utc).isoformat()
paths = [W / 'docs/HANDOFF.md', W / 'docs/evidence/phase-5/report.md']
old = {path: path.read_bytes() for path in paths}
lines = old[paths[0]].decode('utf-8').splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in line]
assert len(matches) == 1
i = matches[0]
now = lines[i]
now = 'ANSWER ' + at + now[now.index(' TO ROOT /'):]
needle = 'SourceC0+types1beforeONEactualnative.3.'
assert now.count(needle) == 1
now = now.replace(needle, 'Observer2freeze d3d89/candidateb921 independentSOURCECLOSED05d09 (wholeRAW/ASTinverse8dfa/old27tests43cases), FIRSTactualstrict1RED10d4890d5: test287 objectto str in fixedINVALID-prefix classification; full2115+longshort+1686tools+Rsrc704pth+metadataidentityf8c004abheld. RuntimeUNRUN/noWtestintegration. NEXTONLYsameactualrow-roletypingnarrowing, no cast/newgetter/guardwaiver; thenfailedONEstrict1withsamecurrentcandidatecontext. No nativeagainbeforeRootqualifiedintegration; Source8physicaltest574/2115map907fheld.')
lines[i] = now
prefix = '| P5 default Bootstrap full protected path |'
matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(matches) == 1
lines[matches[0]] = '| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review observer2 +recovery_source semantic3 / win-naji; PR181 | Native5f93actualReadyFALSE/listingsNonebothvenues+markcount0/WHYunknown; observer1retiredEXACT574/map907f. Observer2d3d89/b921 SOURCEC05d09; FIRSTstrict1RED10d489 test287object→str/full2115+tools+Rsrcpthidentityheld/runtimeUNRUN. NEXTnarrowactualrowtypingfixthenfailedONEstrict1, no guardwaiver/cast/getter. Source3typePASS293/C0b597+9df8cacheonly. 2UNRUN/Factory6PASSheld/no replay/fullpathOPEN. |'
h = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
assert lines[h + 1] == ''
lines[h + 2] = '- أُغلقت المراجعة المصدرية للمراقب الجديد، لكن فحص النوع كشف خطأ واحدًا في تمرير تصنيف الصف إلى دالة نصية. سيُصحح هذا الموضع وحده ثم يُعاد فحصه؛ لم يُدمج المراقب ولم يُشغّل على الراوتر. سبب غياب قائمتي السوق وmark ما زال مجهولًا، ونجاح حالات Factory الست محفوظ. إصلاح الاسترجاع قبل S9 مؤهل نوعيًا في الكاش فقط؛ ٥ و٦ مفتوحتان.'
new_handoff = ('\n'.join(lines).rstrip() + '\n').encode('utf-8')
report = old[paths[1]].decode('utf-8').splitlines()
matches = [i for i, line in enumerate(report) if line.startswith('Current checkpoint')]
assert len(matches) == 1
report[matches[0]] = f'Current checkpoint ({at}): Phase5OPEN. Observer2freezed3d89/candidateb921 independentSOURCECLOSED05d09/fullRAW+AST8dfa/old27tests43cases. FIRSTactualstrictMypy1RED10d4890d5966016a4586f62aa23700c05113ff3da6a262256cd6006e1d3dd4e48, sole test287 objectto str; complete2115+longshort+1686tools+Rsrc704pth+metadataidentityf8c004ab beforeafterheld. NEXTONLYsame-rowtypingnarrowingwithoutcast/getter/guardwaiver, thenfailedONEstrict1/currentcandidate; runtimeUNRUN/noobserver2physicalintegration. Source8test574861/2115map907fheld. Native5f93seen1overflow0ReadyFalse/listingUSD_M+COIN_M+markheartbeatmissing WHYunknown; duplicateprintsameevent/not2samples; originalfailed+error/2UNRUNretained, no nativeagainyet. Observer1exactretired23feb; Factory6PASSfec838notreplayed. Source3f5bdea/typePASS293semanticC0b597+9df8cacheonly/noSource3physicalor runtime. Allnormalstrategy/recovery/17exits/HYG/gates/IR/merges/releaseOPEN; conditionalClaude2percenthandover14remainingNOTactivated; normalSyncUNSAFE207notmerged/cachemirrorPENDING.203MERGED/206P6qualification/7-20PAUSED.'
new_report = ('\n'.join(report).rstrip() + '\n').encode('utf-8')
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert all(path.read_bytes() == raw for path, raw in old.items())
assert not D.exists()
D.mkdir(parents=True)
save('PREWRITE.json', {'head': HEAD, 'owned': ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'result_sha256': sha(result_raw), 'old_docs': {str(path): sha(raw) for path, raw in old.items()}, 'metadata2596_sha256': sha(index_raw), 'no_source_changes': True})
paths[0].write_bytes(new_handoff)
paths[1].write_bytes(new_report)
owned = ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
assert set(name.decode('utf-8') for name in git('diff', '--name-only', '-z', '--', '.', ':(exclude)' + PROTECTED).split(b'\0') if name) == set(owned)
assert git('ls-files', '-s', '-z') == index_raw
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *owned], cwd=W, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', '-m', 'docs: record observer type failure and narrow next step', '--', *owned], cwd=W, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert git('show', '--format=', '--name-only', 'HEAD').decode().strip().splitlines() == sorted(owned)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'HEAD:refs/heads/claude/p5-primary-receiver'], cwd=W, env=env, check=True)
assert git('ls-remote', 'origin', 'refs/heads/claude/p5-primary-receiver').decode().split()[0] == head
assert not git('status', '--porcelain', '--', '.', ':(exclude)' + PROTECTED).strip()
receipt_sha = save('DOCS_RECORD.json', {'source_head': head, 'source_tree': tree, 'owned_docs_only': owned, 'actual_type_result': sha(result_raw), 'source_review': '5d09d85ac22ffe2afec7767f992ce965dceee4073e3c38a959eeb2cfe169b74d', 'runtime': 'UNRUN', 'physical_source8_unchanged': True, 'source3_cache_typePASS293_unchanged': True, 'remote_verified': True, 'phase5': 'OPEN'})
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a', encoding='utf-8') as file:
    file.write(json.dumps({'at': at, 'action': 'recordObserver2ActualStrictRed1DocsOnly', 'head': head, 'tree': tree, 'receipt': receipt_sha, 'phase5': 'OPEN'}) + '\n')
print(json.dumps({'head': head, 'tree': tree, 'receipt': str(D / 'DOCS_RECORD.json'), 'receipt_sha256': receipt_sha, 'remote_verified': True}), flush=True)
