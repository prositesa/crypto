import ast
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
P = Path(__file__).parent.parent
path = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/src/trader/sys/service/recon_runtime.py'
before = path.read_text(encoding='utf-8')
old = (P / 'ABSENCE_RETIRE_PREP_BROKEN.txt').read_text(encoding='utf-8')
oldtree, tree = ast.parse(old), ast.parse(before)
lines, oldlines = before.splitlines(), old.splitlines()
for name in ['quiesce', '_complete_native_algo_publication']:
    oldnode = next(n for n in ast.walk(oldtree) if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
    if name == 'quiesce':
        directives = [line.split('# noqa:', 1)[1] for line in oldlines[oldnode.lineno - 1:oldnode.end_lineno] if line.lstrip().startswith('except BaseException as error:') and '# noqa:' in line and line.startswith('                except')]
        matches = [i for i in range(node.lineno - 1, node.end_lineno) if lines[i] == '                except BaseException as error:']
    else:
        directives = [line.split('# noqa:', 1)[1] for line in oldlines[oldnode.lineno - 1:oldnode.end_lineno] if 'raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")' in line and '# noqa:' in line]
        matches = [i for i in range(node.lineno - 1, node.end_lineno) if 'raise NativeReconHeldError("RECON_ALGO_PREPARATION_TYPE_REQUIRED")' in lines[i] and '# noqa:' not in lines[i]][:len(directives)]
    assert len(matches) == len(directives), (name, matches, directives)
    for at, directive in zip(matches, directives, strict=True):
        lines[at] += '  # noqa:' + directive
for i, line in enumerate(lines):
    if line.startswith('    async def _prepare_native_algo_batch('):
        lines[i] = line.split('# noqa:', 1)[0].rstrip() + '  # noqa: C901, PLR0912, PLR0915 -- Preserve original sidecar order and one sorted actual Cover lock across both producer types.'
    elif line.startswith('    async def _complete_native_algo_publication('):
        lines[i] = line.split('# noqa:', 1)[0].rstrip() + '  # noqa: C901, PLR0912, PLR0915 -- Preserve one actual task/lock lifetime across the closed preparation types.'
    elif 'def write(writer: WriterConnection) -> _NativeCommittedPass:' in line:
        lines[i] = line.split('# noqa:', 1)[0].rstrip() + '  # noqa: C901, PLR0912, PLR0915 -- Keep all original validation, derived rows and final marker in one physical transaction.'
    elif line.startswith('    async def publish_pass(') or line.startswith('    def _closed_native_position_obligations('):
        lines[i] = line.split('# noqa:', 1)[0].rstrip()
after = '\n'.join(lines) + '\n'
assert ast.dump(ast.parse(before), include_attributes=False) == ast.dump(ast.parse(after), include_attributes=False)
path.write_text(after, encoding='utf-8', newline='\n')
