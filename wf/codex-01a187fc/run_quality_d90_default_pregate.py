from pathlib import Path
import datetime
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
F = R / '.claude/worktrees/run-quality-copy-d90-pg'
HEAD = 'd90d905ccadb29e4e2ecef41e2a58600339ae28d'
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
packet_raw = (Q / 'UID_QUALITY_FROZEN_DOCS_SUCCESSOR.json').read_bytes()
assert sha(packet_raw) == 'da6065f900d0e285ec173993a7f66782141c79d0e0614ecb77f9057ce03c5d1d'
packet = json.loads(packet_raw)
assert packet['head'] == HEAD and packet['source5_bytes_held_by_Git_diff']
assert packet['physical_manifest']['physical_files_credited'] == 2563
assert packet['physical_manifest']['protected_physical_credit'] == 'UNQUALIFIED'
assert sha(T.read_bytes()) == TSHA
N = Q / 'root-d90-pregate'
assert not N.exists() and not F.exists()
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw_hf = hf.read_bytes()
text = raw_hf.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT/RECON: Currentqualitymiddlecopy source253ba+DOCONLYscopefixd90d905ccadb29e4e2ecef41e2a58600339ae28d CLEAN/PUSHED/packetda6065f9,4Product+existingTest static5GREEN25f342cf/20ALLUNRUN. OldDomain40classes+alloldfunctions+checked2kindheld; onlyAdmin._quality_updates/Risk._publish declaredcopyblocks, originalStorefirst/terminalstrictcodec/independentlegacy/global/one-use/CAS/financewinnerheld, nofunctionmove/waiver. ONEfixedstdlibDomainorigin guardsnewcallback beforecall/coldalias/Code/MRO/ctor/getters; no registry/financialpermission. ACTUALproofrecordermistake: genericloop READ/HASHprotectedNAME andclaimedall2564; originalf167/89b retainedhistorical/no relabelnever-read/no protectedcredit. Correctedd90scope2564Git+2563physical/protectedOIDONLYUNQUALIFIED92bb943d; OWNguardd848 BEFOREpath/stat/read/hash +puresentinel/ASTguard7f749567. RootfuturePG guardexcludesBEFOREread, neverborrowsoldprotectedSHA. RootSTARTS currentDEFAULT3da9 fullaffectedPG OWNDETACHEDrun-quality-copy-d90-pg/nooverride andRELEASES ReconONEindependentintegratedSourcebatchreviewexactd90/4Product+whole20test+originalcodec/Store/CAS/sourceinputs; no reviewtests/sourceedits. NoRuntime/cause/phaseclaim fromSourcepacket; actual20RootdispatchaftercurrentPG/findingsdisposition, firstfailedPAPERcaseafteractualcontrolledcopyqualification. P6current63A/B stillRUNNING separatefrozen6a24; noimagesbuild/useract/Claudeinbox. Existingfeedback_live-sync memory updatedINPLACE withuserSOLOexception; ignoredmirrorUNCONFIRMEDLOCK_HELD/nooverride. Full5/6OPEN.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P5 PRICE native target integration |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '| P5 PRICE native target integration | Root01a187fc / Recon oneSource review / UID author held / win-naji | Currentquality253ba/DOCscopefixd90/packetda6065f9/static5GREEN/20ALLUNRUN. OriginalStorefirst+terminalfullstrictcopy/independentlegacy/CAS held; ONEfixedDomainorigin. ActualprotectedNAME recorderread/hash+falseall2564credit retainedhistorical; corrected2564metadata/2563physical/UNQUALIFIEDprotected +BEFORE-readguardd848. Root currentDEFAULTPG ownrun-quality-copy-d90-pg andReconintegratedSourcebatchreview released; actual20/failedPAPERcase/full5 OPEN, noTCP/performanceclaim. |\n'
prefix = '- فحص التداول الأخير فشل'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- إصلاح النسخ المتكرر صار في مصدر ثابت واجتاز فحوص الملفات الخمسة؛ الفحص التنفيذي للعشرين حالة لم يبدأ بعد. بدأ فحصه السابق ومراجعة المصدر. فحص التداول السابق ما زال فاشلًا قبل الأمر؛ ثبت وصول صفحتين ونشرهما، وباقي إثبات الأمر والحفظ والاستعادة والقبول.\n'
updates = {'docs/HANDOFF.md': (raw_hf, ''.join(lines))}
agents = R / 'AGENTS.md'
raw = agents.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
assert 'Protected-NAME evidence boundary (2026-11-10):' not in text
text += '\n- Protected-NAME evidence boundary (2026-11-10): before any generic tracked-file physical inventory, apply the current explicitly protected NAME table BEFORE path construction, stat, read or hash. Record only its original Git/index OID and UNREAD_UNQUALIFIED for future runs; never borrow an earlier derived content hash as acceptance. Enforce separate index/physical counts and a no-filesystem sentinel proving the protected branch returns first. Preserve an actual historical read/hash truthfully; withdraw its physical acceptance credit without relabelling it never-read. Identity Git probes always retain GIT_OPTIONAL_LOCKS=0.\n'
updates['AGENTS.md'] = (raw, text)
ledger = R / 'docs/spec/mistakes-ledger.md'
raw = ledger.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
assert '### Quality evidence protected-NAME scope correction' not in text
text += '\n### Quality evidence protected-NAME scope correction (2026-11-10)\n\nCodex UID generic final recorder read/hash all2564 tracked files including one protected deploy bootstrap NAME, then claimed all physical credit. Root rejected that scope. Original f167de4d packet/89b4ae56 manifest remain immutable historical; the read happened and is not relabelled never-read. Product/test source253ba is unchanged by docs carrierd90. Corrected scope92bb943d credits2563 physical rows and2564 Git/index entries; protected physical evidence stays UNQUALIFIED and no protected content is reopened, rehashed or old-hash-borrowed. Own recorderd848e5fc now branches on that NAME before any path/stat/read/hash, enforces separate counts, and its actual no-filesystem sentinel/AST guard passed7f749567. Root current qualification uses a separately guarded full physical boundary; no passing runtime or whole phase is inferred.\n'
updates['docs/spec/mistakes-ledger.md'] = (raw, text)
for rel, (before, after) in updates.items():
    assert (R / rel).read_bytes() == before
    (R / rel).write_text(after, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', *updates], ['commit', '-m', 'Qualify the guarded quality copy source and preserve proof scope correction'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
N.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env)

def capture():
    assert git('rev-parse', 'HEAD').decode().strip() == HEAD
    assert git('rev-parse', 'HEAD^{tree}').decode().strip() == packet['tree']
    assert not git('branch', '--show-current').strip() and not git('status', '--porcelain')
    assert git('rev-parse', '--show-object-format').strip() == b'sha1'
    entries = {}
    for value in git('ls-tree', '-r', '-z', HEAD).split(b'\0'):
        if not value:
            continue
        meta, name = value.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        assert kind == 'blob' and mode in ('100644', '100755')
        entries[name.decode('utf-8')] = {'mode': mode, 'git_blob': oid}
    index = {}
    for value in git('ls-files', '--stage', '-z').split(b'\0'):
        if not value:
            continue
        meta, name = value.split(b'\t', 1)
        mode, oid, stage = meta.decode('ascii').split()
        assert stage == '0'
        index[name.decode('utf-8')] = {'mode': mode, 'git_blob': oid}
    assert entries == index and len(entries) == 2564
    rows = {}
    for name, item in entries.items():
        if name == PROTECTED:
            assert item['git_blob'] == OID
            rows[name] = {**item, 'physical_status': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'}
            continue
        path = F / name
        assert path.resolve().is_relative_to(F.resolve()) and stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), name
        data = path.read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest() == item['git_blob'], name
        rows[name] = {**item, 'bytes': len(data), 'sha256': sha(data), 'physical_status': 'RAW_MATCHES_GIT_BLOB'}
    assert sum(item['physical_status'] == 'RAW_MATCHES_GIT_BLOB' for item in rows.values()) == 2563
    assert sha(T.read_bytes()) == TSHA
    for name, spec in packet['source_test'].items():
        assert rows[name]['sha256'] == spec['sha256']
    return {'head': HEAD, 'tree': packet['tree'], 'git_metadata_count': len(entries), 'physical_included_count': 2563, 'protected_NAME': PROTECTED, 'protected_physical': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT', 'files': rows, 'pregate_sha256': TSHA, 'clean': True, 'detached': True, 'git_optional_locks': '0'}

before = capture()
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': packet['tree'], 'worktree': str(F), 'packet_sha256': sha(packet_raw), 'tool_sha256': TSHA, 'mode': 'CURRENT_CANONICAL_DEFAULT_FULL_AFFECTED_NO_OVERRIDES', 'status': 'RUNNING_NO_TESTS_OR_NATIVE', 'source_scope': '2564Git/index,2563physical; protectedNAME excluded BEFORE path/read/hash'}, indent=2) + '\n', encoding='utf-8')
print('QUALITY_D90_CURRENT_DEFAULT_PG_RUNNING', HEAD, flush=True)
with (N / 'PREGATE.stdout.log').open('xb') as out, (N / 'PREGATE.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(T), str(F)], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'pregate_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
stdout = (N / 'PREGATE.stdout.log').read_text(encoding='utf-8')
affected = [json.loads(line.removeprefix('PREGATE-AFFECTED ')) for line in stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')]
result = {'head': HEAD, 'tree': packet['tree'], 'exit': code, 'public2563_RAW_and2564metadata_before_after_exact': before == after, 'protected_physical': 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT', 'tool_sha256': TSHA, 'stdout_sha256': sha((N / 'PREGATE.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'PREGATE.stderr.log').read_bytes()), 'before_sha256': sha((N / 'BEFORE.json').read_bytes()), 'after_sha256': sha((N / 'AFTER.json').read_bytes()), 'actual_affected_paths': affected[-1] if affected else [], 'status': 'TERMINAL_STATIC_ONLY; no20/native/performance/READY or whole phase acceptance'}
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('QUALITY_D90_DEFAULT_PG_TERMINAL', json.dumps({key: result[key] for key in ['head', 'exit', 'public2563_RAW_and2564metadata_before_after_exact']}), 'affected', len(result['actual_affected_paths']), flush=True)
print(stdout[-1200:])
print((N / 'PREGATE.stderr.log').read_text(encoding='utf-8')[-1000:])
assert before == after
raise SystemExit(code)
