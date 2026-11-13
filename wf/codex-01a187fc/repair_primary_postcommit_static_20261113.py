from pathlib import Path
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-postcommit-source-v1/static1'
assert not E.exists()
E.mkdir()
names = ['src/trader/risk/native_paper.py', 'src/trader/store/repos/paper.py']
for name in names:
    (E / name.replace('/', '__')).write_bytes((W / name).read_bytes())
(E / 'RESULT.json').write_text(json.dumps({'ruff': {'chunk': '312c73', 'exit': 1, 'findings': 14, 'classes': ['Explicit receipt constructor eighth field', 'Original post-FULL boundary complexity', 'Deliberate capture and same-exception rethrow after committed accounting']}, 'mypy': {'chunk': 'bc08e4', 'exit': 0, 'files': 2}, 'runtime': 'UNRUN'}, indent=2) + '\n', encoding='utf-8')
p = W / names[0]
raw = p.read_bytes()
s = raw.decode('utf-8')
for kind, end_marker in (
    ('NativePaperJournalPhysicalCommit', '\n_NATIVE_PAPER_SYSTEM_COMMIT_SEAL:'),
    ('NativePaperSystemCommitReceipt', '\nvars(copyreg)["_slotnames"](NativePaperSystemCommitReceipt)'),
):
    start = s.index('class ' + kind + ':')
    end = s.index(end_marker, start)
    part = s[start:end]
    assert part.count('    def __init__(\n') == 1
    part = part.replace('    def __init__(\n', '    def __init__(  # noqa: PLR0913 -- Each original physical receipt join stays explicit, including its Store-registered source.\n', 1)
    s = s[:start] + part + s[end:]
assert p.read_bytes() == raw
p.write_bytes(s.encode('utf-8'))
p = W / names[1]
raw = p.read_bytes()
s = raw.decode('utf-8')
old = '        def publish(writer: WriterConnection) -> PaperJournalCalculation:\n'
assert s.count(old) == 1
s = s.replace(old, '        def publish(writer: WriterConnection) -> PaperJournalCalculation:  # noqa: C901, PLR0912, PLR0915 -- One original FULL with post-commit capture and unconditional accounting before error propagation.\n', 1)
old = '    def _publish_native_primary_observed(\n'
assert s.count(old) == 1
s = s.replace(old, '    def _publish_native_primary_observed(  # noqa: C901, PLR0915 -- Preserve original observed FULL, source capture and failure accounting together.\n', 1)
old = 'raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")'
assert s.count(old) == 4
s = s.replace(old, old + '  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.')
old = '            except BaseException as error:\n                # The FULL already committed:'
assert s.count(old) == 3
s = s.replace(old, '            except BaseException as error:  # noqa: BLE001 -- Account every committed FULL, then re-raise this same exception.\n                # The FULL already committed:')
assert p.read_bytes() == raw
p.write_bytes(s.encode('utf-8'))
print('STATIC_PREPARATION_PRESERVED_AND_LOCAL_JUSTIFICATIONS_ADDED')
