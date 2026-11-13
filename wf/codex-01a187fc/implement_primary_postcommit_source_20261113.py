from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-postcommit-source-v1'
names = ['src/trader/risk/native_paper.py', 'src/trader/store/repos/paper.py']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout
assert git('rev-parse', 'HEAD').decode().strip() == 'f5ae2429652db63c2c88756f5d2050749d4ab86c'
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
before = {}
for name in names:
    raw = (W / name).read_bytes()
    with (E / (name.replace('/', '__') + '.BEFORE')).open('xb') as f:
        f.write(raw)
    before[name] = raw

def once(text, old, new):
    assert text.count(old) == 1, old[:150]
    return text.replace(old, new, 1)

name = names[0]
s = before[name].decode('utf-8').replace('\r\n', '\n')
for kind, next_marker in (
    ('NativePaperJournalPhysicalCommit', '\n_NATIVE_PAPER_SYSTEM_COMMIT_SEAL:'),
    ('NativePaperSystemCommitReceipt', '\nvars(copyreg)["_slotnames"](NativePaperSystemCommitReceipt)'),
):
    start = s.index('class ' + kind + ':')
    end = s.index(next_marker, start)
    part = s[start:end]
    part = once(part, '    machine: NativePaperMachineSnapshot\n    _seal: object\n', '    machine: NativePaperMachineSnapshot\n    source: NativePaperSourceV2 | None\n    _seal: object\n')
    part = once(part, '        *,\n        seal: object,\n', '        *,\n        source: NativePaperSourceV2 | None,\n        seal: object,\n')
    part = once(part, '            or type(machine) is not NativePaperMachineSnapshot\n', '            or type(machine) is not NativePaperMachineSnapshot\n            or (source is not None and type(source) is not NativePaperSourceV2)\n')
    part = once(part, '            ("machine", machine),\n', '            ("machine", machine),\n            ("source", source),\n')
    s = s[:start] + part + s[end:]
for operation, result_kind, seal_name in (
    ('_issue_native_paper_journal_commit', 'NativePaperJournalPhysicalCommit', '_NATIVE_PAPER_JOURNAL_COMMIT_SEAL'),
    ('_issue_native_paper_system_commit', 'NativePaperSystemCommitReceipt', '_NATIVE_PAPER_SYSTEM_COMMIT_SEAL'),
):
    start = s.index('def ' + operation + '(')
    end = s.index('\n\n\n', start)
    part = s[start:end]
    part = once(part, '    machine: NativePaperMachineSnapshot,\n) -> ' + result_kind, '    machine: NativePaperMachineSnapshot,\n    *,\n    source: NativePaperSourceV2 | None,\n) -> ' + result_kind)
    part = once(part, '        seal=' + seal_name + ',\n', '        source=source,\n        seal=' + seal_name + ',\n')
    s = s[:start] + part + s[end:]
start = s.index('    def _account_journal_physical(')
end = s.index('    def _retire_journal_physical(', start)
part = s[start:end]
part = once(part, '        before = capture.before\n', '        source = receipt.source\n        before = capture.before\n')
part = once(part, '        with self._publication:\n            latest = self._root\n', '        with self._publication:\n            if source is not None and source.risk_publication_id != machine.publication_id:\n                raise InvalidCommit("native PAPER JOURNAL post-commit source changed")\n            latest = self._root\n')
part = once(part, '            self._machine_snapshot = machine\n', '            self._machine_snapshot = machine\n            if source is not None:\n                self._source = source\n')
s = s[:start] + part + s[end:]
ast.parse(s)
assert (W / name).read_bytes() == before[name]
(W / name).write_bytes(s.encode('utf-8'))

name = names[1]
s = before[name].decode('utf-8').replace('\r\n', '\n')
s = once(s, '        self._native_returns: dict[\n', '        self._native_journal_sources: dict[\n            NativePaperWork, tuple[NativePaperSourceV2 | None, BaseException | None]\n        ] = {}\n        self._native_returns: dict[\n')
start = s.index('    def _verify_native_commit(')
end = s.index('\n    def ', start + 5)
part = s[start:end]
needle = '                or receipt.machine.risk_digest != receipt.digest\n'
assert part.count(needle) == 2
part = part.replace(needle, needle + '                or (source_commit := self._native_journal_sources.get(work)) is None\n                or source_commit[0] is not receipt.source\n                or (receipt.source is None) != (source_commit[1] is not None)\n')
s = s[:start] + part + s[end:]
s = once(s, '        self._native_machine_commits.pop(work, None)\n', '        self._native_machine_commits.pop(work, None)\n        self._native_journal_sources.pop(work, None)\n')
for operation, receipt_kind, account_kind in (
    ('_publish_native_journal', 'journal', 'journal'),
    ('_publish_native_primary_observed', 'journal', 'journal'),
    ('_publish_native_system', 'system', 'system'),
):
    start = s.index('    def ' + operation + '(')
    end = s.index('\n    def ', start + 5)
    part = s[start:end]
    marker = '            receipt = _issue_native_paper_' + receipt_kind + '_commit(\n'
    capture = '''            post_source: NativePaperSourceV2 | None = None
            post_error: BaseException | None = None
            self._trust = None
            try:
'''
    if receipt_kind == 'system':
        capture += '''                if _protection_store_operation("system_origin_is_protection")(captured.origin_json):
                    with writer.read_budget(
                        _protection_store_operation("read_check")(self, writer, captured.deadline_ns)
                    ):
                        self._sync(writer, self._financial_scopes)
                        post_cut = self._financial_cut
                        if post_cut is None:
                            raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")
                        post_source = journal.capture_source(writer, post_cut)
                else:
                    self._sync(writer, self._financial_scopes)
                    post_cut = self._financial_cut
                    if post_cut is None:
                        raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")
                    post_source = journal.capture_source(writer, post_cut)
'''
    else:
        capture += '''                self._sync(writer, self._financial_scopes)
                post_cut = self._financial_cut
                if post_cut is None:
                    raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")
                post_source = journal.capture_source(writer, post_cut)
'''
    capture += '''            except BaseException as error:
                # The FULL already committed: preserve accounting before the same error escapes.
                post_error = error
'''
    part = once(part, marker, capture + marker)
    part = once(part, '                work, calculated, owner, publication_id, checkpoint\n', '                work, calculated, owner, publication_id, checkpoint, source=post_source\n')
    part = once(part, '            self._native_machine_commits[work] = receipt, checkpoint\n', '            self._native_machine_commits[work] = receipt, checkpoint\n            self._native_journal_sources[work] = post_source, post_error\n')
    original_account = '            _account_native_paper_' + account_kind + '(work._owner, work, receipt)  # noqa: SLF001 -- Captured original accounting before replay/currentness.\n'
    if receipt_kind == 'system':
        old = original_account + '''            self._trust = None
            if _protection_store_operation("system_origin_is_protection")(captured.origin_json):
                with writer.read_budget(
                    _protection_store_operation("read_check")(self, writer, captured.deadline_ns)
                ):
                    self._sync(writer, self._financial_scopes)
            else:
                self._sync(writer, self._financial_scopes)
'''
    else:
        old = original_account + '            self._trust = None\n            self._sync(writer, self._financial_scopes)\n'
    new = '            _account_native_paper_' + account_kind + '(work._owner, work, receipt)  # noqa: SLF001 -- Original accounting consumes Store-registered source or preserved post-FULL error.\n            if post_error is not None:\n                raise post_error\n'
    part = once(part, old, new)
    s = s[:start] + part + s[end:]
ast.parse(s)
assert (W / name).read_bytes() == before[name]
(W / name).write_bytes(s.encode('utf-8'))
rule = '2026-11-13 post-FULL source custody: JOURNAL and SYSTEM receipts carry only the original Store-registered post-commit source, or None joined to its preserved actual post-commit exception. Their one existing accounting installer updates root, digest, machine and source together after original registry verification. Account the committed machine before re-raising that same error; retire the source/error registry with the original work. Never treat failed post-commit replay as rollback or refresh a source through a second setter.'
for name in ('AGENTS.md', 'docs/spec/mistakes-ledger.md'):
    p = W / name
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    assert rule not in text and p.read_bytes() == raw
    p.write_bytes((text + '\n\n' + rule + '\n').encode('utf-8'))
p = W / 'docs/HANDOFF.md'
raw = p.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
needle = 'Existing S5 postcommit source-installer claim/preflight active.'
assert text.count(needle) == 1
text = text.replace(needle, 'Existing S5 source implementation in progress: original post-FULL capture, registered source/error receipt custody, one existing accounting installer; statics and genuine/error controls UNRUN.', 1)
assert p.read_bytes() == raw
p.write_bytes(text.encode('utf-8'))
(E / 'SOURCE_PREPARATION.json').write_text(json.dumps({'base': 'f5ae2429652db63c2c88756f5d2050749d4ab86c', 'status': 'WIP_SOURCE_ONLY_STATIC_AND_GENUINE_ERROR_CONTROLS_UNRUN', 'scope': 'Existing S5, three current post-FULL paths; TX1 body unchanged, QUERY absent unchanged', 'files': {n: hashlib.sha256((W / n).read_bytes()).hexdigest() for n in names}}, indent=2) + '\n', encoding='utf-8')
print('POSTCOMMIT_SOURCE_WIP_READY_FOR_STATIC_AND_CONTROL_WORK', flush=True)
