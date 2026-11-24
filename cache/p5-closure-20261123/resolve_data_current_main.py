"""Resolve coordination-only merge by current board and exact retained lesson sections."""
from pathlib import Path
import re
import subprocess

repo = Path(__file__).resolve().parents[2] / '.cache/market-data-recorder-20261124'


def git(*args: str) -> str:
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True,
                          text=True, encoding='utf-8', timeout=60).stdout


assert sorted(git('diff', '--name-only', '--diff-filter=U').splitlines()) == [
    'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']
backups = repo / '.cache/main-merge-143dcceb'
backups.mkdir(exist_ok=True)
for name in ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']:
    for stage in (2, 3):
        saved = backups / f'{Path(name).name}.stage{stage}'
        content = git('show', f':{stage}:{name}')
        if saved.exists():
            assert saved.read_text(encoding='utf-8') == content
        else:
            saved.write_text(content, encoding='utf-8')

name = 'docs/spec/mistakes-ledger.md'
ours, main = (git('show', f':{stage}:{name}') for stage in (2, 3))


def sections(text: str) -> tuple[str, dict[str, str]]:
    chunks = re.split(r'(?=^### )', text, flags=re.M)
    result = {}
    for chunk in chunks[1:]:
        key = chunk.splitlines()[0]
        assert key not in result, key
        result[key] = chunk
    return chunks[0], result


prefix, current = sections(main)
old_prefix, retained = sections(ours)
assert prefix == old_prefix
for key, section in retained.items():
    if key in current:
        corrected = current[key].replace('existing lesson432 already',
            'the existing operator-kit no-environment-output lesson already')
        # The branch corrected an invalid numbered citation; preserve its exact correction.
        assert corrected.strip() == section.strip(), key
        current[key] = section
    else:
        current[key] = section
ledger = (prefix + ''.join(value.rstrip() + '\n\n' for value in current.values())).rstrip() + '\n'
assert all(value.strip() in ledger for value in retained.values())
assert all(value.replace('existing lesson432 already',
    'the existing operator-kit no-environment-output lesson already').strip() in ledger
    for value in sections(main)[1].values())
(repo / name).write_text(ledger, encoding='utf-8', newline='')

name = 'docs/HANDOFF.md'
ours, main = (git('show', f':{stage}:{name}') for stage in (2, 3))
lines = main.splitlines(keepends=True)
new_rows = []
for line in ours.splitlines(keepends=True):
    if line.startswith('| ') and line.count('|') >= 4:
        key = line.split('|')[1].strip()
        if not any(value.startswith('| ' + key + ' |') for value in lines):
            new_rows.append(line)
index = next(i for i, line in enumerate(lines) if line.startswith('| Phase7 full closure |'))
lines[index:index] = new_rows
notes = (
    '- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:** DraftPR215 db4 fullPGGREEN; actual x86B1721PASS/1FAIL andA496PASS/2FAIL UTF8 failures preserved, both frozen trees removed. Partial-handoff independent review defect and explicit UTF8 transport repair0c97fb9c in progress; final changed coherent source must qualify x86/native A/B and close integrated review before release. Current main merged before the next train; no new collector deployed.\n'
    '- **PUBLIC-PLAN-SEED-NO-RELIST-20261124 (Root design):** immutable seed632517bytes/SHA112ec8c6 and exact LF inventorySHA2f161921 travel as a pair through the prepared cache-pinned official manifest. Actual clean detached Linux check-plan passed3408files/306048977828bytes in0.5s, archiveed46a8d5f56e; clean unchanged before/after and owned frozen removal verified. Fresh checkout inventory is alreadyLF2f; only original Windows workfile had CRLFd9, so no source line-ending fix was added. Zero provider requests/router writes, no long download, diagnostic only.\n'
)
assert not any(line.startswith('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:') for line in lines)
index = next(i for i, line in enumerate(lines) if line.startswith('## Open work board'))
lines[index:index] = [notes, '\n']
text = ''.join(lines)
assert '<<<<<<<' not in text
(repo / name).write_text(text, encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge current main before public data final repair qualification')
git('push', 'origin', 'codex/market-data-recorder-20261124')
print(git('rev-parse', 'HEAD').strip())
