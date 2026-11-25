"""Ordinary main coordination merges with lossless documentation conflict history."""
import ast
import json
from pathlib import Path
import re
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-coordination-01a20b61'
O = C / '.cache/integration/p6-coordination-ordinary-merges-01a20b61'


def git(*args):
    return subprocess.check_output(['git', '-C', str(R), *args], stderr=subprocess.STDOUT)


def check_documentation_eof(folder):
    try:
        git('diff', '--cached', '--check')
        return
    except subprocess.CalledProcessError as error:
        lines = error.output.decode('utf-8', 'replace').splitlines()
        matches = [re.fullmatch(r'(docs/[^:]+):\d+: new blank line at EOF\.', line) for line in lines]
        if not lines or not all(matches):
            raise
        names = sorted({match.group(1) for match in matches})
        if any(not name.endswith('.md') or '..' in Path(name).parts for name in names):
            raise
        with zipfile.ZipFile(folder / 'RAW-DOC-EOF.zip', 'x', compression=zipfile.ZIP_DEFLATED) as saved:
            for name in names:
                raw = (R / name).read_bytes()
                saved.writestr(name, raw)
                (R / name).write_bytes(raw.rstrip(b'\r\n') + b'\n')
                git('add', '--', name)
        git('diff', '--cached', '--check')


def main():
    assert git('branch', '--show-current').decode().strip() == 'codex/p6-coordination-linear-01a20b61'
    assert not git('status', '--porcelain'), 'Preserve changed coordination checkout'
    module = ast.parse((C / '_wf/codex-01a20b61/join_returned_b6_32.py').read_text())
    fn = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == 'both')
    namespace = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), '<original-doc-union>', 'exec'), namespace)
    for _attempt in range(3):
        git('fetch', 'origin', 'main')
        prior = git('rev-parse', 'HEAD').decode().strip()
        incoming = git('rev-parse', 'origin/main').decode().strip()
        folder = O / (prior[:12] + '-' + incoming[:12])
        folder.mkdir(parents=True, exist_ok=False)
        result = subprocess.run(['git', '-C', str(R), '-c', 'merge.conflictStyle=merge',
                                 'merge', '--no-ff', '--no-commit', incoming], capture_output=True)
        (folder / 'merge.stdout.txt').write_bytes(result.stdout)
        (folder / 'merge.stderr.txt').write_bytes(result.stderr)
        conflicts = git('diff', '--name-only', '--diff-filter=U').decode().splitlines()
        if result.returncode:
            assert conflicts and all(p.startswith('docs/') for p in conflicts), 'Preserve unexpected source conflict'
            with zipfile.ZipFile(folder / 'CONFLICT-STAGES.zip', 'x', compression=zipfile.ZIP_DEFLATED) as saved:
                for name in conflicts:
                    raw = (R / name).read_bytes()
                    for stage in (1, 2, 3):
                        saved.writestr(str(stage) + '/' + name, git('show', f':{stage}:{name}'))
                    saved.writestr('working/' + name, raw)
                    (R / name).write_bytes(namespace['both'](raw))
                    git('add', '--', name)
        marker = Path(git('rev-parse', '--git-path', 'MERGE_HEAD').decode().strip())
        if not marker.is_absolute():
            marker = R / marker
        if marker.exists():
            check_documentation_eof(folder)
            git('commit', '-m', 'docs: preserve concurrent phase coordination histories')
        push = subprocess.run(['git', '-C', str(R), 'push', 'origin', 'HEAD:main'], capture_output=True)
        (folder / 'push.stdout.txt').write_bytes(push.stdout)
        (folder / 'push.stderr.txt').write_bytes(push.stderr)
        summary = {'prior': prior, 'incoming': incoming,
                   'head': git('rev-parse', 'HEAD').decode().strip(),
                   'conflicts': conflicts, 'push_exit': push.returncode,
                   'clean': not bool(git('status', '--porcelain'))}
        (folder / 'RESULT.json').write_text(json.dumps(summary, indent=2) + '\n')
        print(json.dumps(summary), flush=True)
        if push.returncode == 0:
            return
        if b'non-fast-forward' not in push.stderr and b'fetch first' not in push.stderr:
            raise RuntimeError('Preserve committed coordination and actual push refusal')
    raise RuntimeError('Preserve committed ordinary merges after three concurrent push races')


if __name__ == '__main__':
    main()
