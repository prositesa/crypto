"""Apply the user's dedicated test-container assignment without touching RouterOS."""
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')


def git(*args: str) -> str:
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True,
                          text=True, encoding='utf-8', timeout=90).stdout.strip()


assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
git('fetch', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
head = git('rev-parse', 'HEAD')
names = ('AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md')
before = {name: (repo / name).read_bytes() for name in names}
texts = {name: value.decode('utf-8') for name, value in before.items()}
decision = 'ROUTER-PHASE-DEDICATED-TARGETS-20261124'
assert decision not in texts['docs/spec/readme-answers.md']
old = 'with closed test/test2/test3 targets, at most two native jobs.'
new = ('with closed targets dedicated by phase: Phase5=test3 (172.31.0.5), '
       'Phase6=test (172.31.0.3), Phase7=test2 (172.31.0.4). Name --target explicitly; '
       'do not borrow another phase\'s container. At most two simultaneous native jobs '
       'until a measured three-container parallel probe proves capacity.')
assert texts['AGENTS.md'].count(old) == 1
texts['AGENTS.md'] = texts['AGENTS.md'].replace(old, new)
texts['docs/spec/readme-answers.md'] += (
    '\n\n## ' + decision + ' — حاوية اختبار مستقلة لكل مرحلة (2026-11-24)\n\n'
    'قرار المستخدم: «في ٣ حاويات اختبار بالراوتر انت خصص وحده لمرحله ٥ ووحده لمرحله.٦ ووحده لمرحله ٧». '
    'التخصيص: المرحلة٥ trader-test3/172.31.0.5 (--target test3)، المرحلة٦ trader-test/172.31.0.3 '
    '(--target test)، المرحلة٧ trader-test2/172.31.0.4 (--target test2). كل مالك يلتزم بحاويته '
    'ولا يستعير حاوية مرحلة أخرى. هذا تخصيص للفحوصات عبر المشغّل الرسمي؛ لا يتطلب تغيير RouterOS أو نقل بيانات.\n\n'
    'The assignment supersedes older target reservations/borrowing, not source ownership or phase dependencies. '
    'Keep native runner locks, clean frozen receipts, real deadlines and production isolation. Existing maximum '
    'two simultaneous native jobs remains until the previously required measured three-container parallel '
    'capacity probe records actual router load/memory and each owned runner result; do not infer capacity '
    'from allocation alone. Phase owners coordinate that probe through HANDOFF and use their own source/target. '
    'No completed acceptance check is replayed without changed input or a concrete unresolved concern.\n')
texts['docs/spec/RULES-PRECEDENCE.md'] += (
    '\n\n## Dedicated router test targets (2026-11-24)\n\n' + decision +
    ' in readme-answers assigns Phase5 to test3, Phase6 to test, Phase7 to test2. '
    'It replaces older borrowing/reservations; official runner locks, production isolation and '
    'the measured parallel-capacity requirement remain.\n')
lines = texts['docs/HANDOFF.md'].splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('- **ROOT-NATIVE-DATA-RESERVATION-20261124:**'):
        lines[i] = ('- **' + decision + ' / USER ASSIGNMENT:** Phase5/Root owns trader-test3 '
            '172.31.0.5 (--target test3); Phase6/01a20b61 owns trader-test 172.31.0.3 (--target test); '
            'Phase7/01a20b62 owns trader-test2 172.31.0.4 (--target test2). No cross-phase borrowing. '
            'Current P5 native4058ce diagnostic stays on test3; other owners may run at most ONE '
            'additional native job until the measured3-container capacity probe is coordinated/recorded. '
            'TO P6/P7: use these explicit targets for your existing work, preserve owned source/receipts '
            'and record live/terminal status; prepare one meaningful concurrent capacity observation '
            'under your own target for the later3-way probe, without repeating passed acceptance checks. '
            'No RouterOS changes or new production tests.\n')
    if line.startswith('| Phase5 full closure |'):
        lines[i] = line.rstrip('\n').removesuffix(' |') + ' Native target exclusively test3 by user assignment. |\n'
    elif line.startswith('| Phase6 full closure |'):
        lines[i] = line.rstrip('\n').removesuffix(' |') + ' Native target exclusively test by user assignment. |\n'
    elif line.startswith('| Phase7 full closure |'):
        lines[i] = line.rstrip('\n').removesuffix(' |') + ' Native target exclusively test2 by user assignment. |\n'
texts['docs/HANDOFF.md'] = ''.join(lines)
assert decision in texts['docs/HANDOFF.md']
assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
for name in names:
    assert (repo / name).read_bytes() == before[name]
for name in names:
    (repo / name).write_text(texts[name], encoding='utf-8', newline='')
git('diff', '--check')
git('add', *names)
git('diff', '--cached', '--check')
git('commit', '-m', 'docs: dedicate one router test container to each of phases 5 6 and 7')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD'))
