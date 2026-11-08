import ast
import copy
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/p5-native-paper-issuer'
proof_dir = root / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/native-flat-pool-v1'
path = work / 'src/trader/store/repos/paper.py'
old = ast.parse((proof_dir / 'b5.py').read_text(encoding='utf-8'))
new = ast.parse(path.read_text(encoding='utf-8'))
old_class = next(node for node in old.body if isinstance(node, ast.ClassDef) and node.name == 'PaperRepository')
new_class = next(node for node in new.body if isinstance(node, ast.ClassDef) and node.name == 'PaperRepository')
old_methods = {node.name: node for node in old_class.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_methods = {node.name: node for node in new_class.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
constructor = copy.deepcopy(new_methods['__init__'])
constructor.body = [node for node in constructor.body if not (
    isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Attribute)
    and node.target.attr == '_native_flat_reads'
)]
assert ast.dump(constructor, include_attributes=False) == ast.dump(old_methods['__init__'], include_attributes=False)
for name in old_methods:
    if name != '__init__':
        assert ast.dump(old_methods[name], include_attributes=False) == ast.dump(new_methods[name], include_attributes=False), name
proof = {
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'grade': 'READ_PRIMITIVE_WIP_NOT_FINANCIAL_PRODUCER_READY',
    'path': 'src/trader/store/repos/paper.py',
    'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    'original_methods': len(old_methods),
    'original_all_methods': 'ASTEXACT except constructor one metadata weakregistry; constructor inverse exact',
    'new': 'Actual same-Writer async startup census with early SAME original risk journal binding to observe restart history; complete scopes/roots/finance returned as DATA, unknown errors propagate. Closed read-witness bytes and actual sameWriter fingerprint checked before use; no liveWriter handle exported. No new table/pool/loop.',
    'statics': 'WIP2_STATIC.json Ruff/format/mypy1 GREEN',
    'tests': 'Actual bootstrap/foreign/copied/fresh/restart controls pending same5filelease; no native acceptance',
    'missing': 'Native flat closed financial-source enforcement and Runtime-owned Venue witness/asyncGR1 still OPEN; primitive mints no entry/source permission',
    'dependency_next': 'Root273a420a9 funding development candidate; pairedI/O/native tests pending author, no authoritycredit',
    'preserved_prep_failure': 'Inline proof unmatched parenthesis refused before any writes; corrected to this parsed helper per existing lesson23.',
}
(proof_dir / 'WIP2_SOURCE_PROOF.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
path = work / 'docs/HANDOFF.md'
lines = path.read_text(encoding='utf-8').splitlines(keepends=True)
now = [index for index, line in enumerate(lines) if line.startswith('E11 SAME149 profile identity remedy78ca314b7')]
row = [index for index, line in enumerate(lines) if line.startswith('| P5 MV20 native PAPER profile DATA |')]
assert len(now) == len(row) == 1
lines[now[0]] = 'E11 SAME149 financial WIP2: actual same-Writer async startup history primitive/closed read witness authored; only existing constructor one metadata weakregistry added, every other old PaperRepository method ASTexact/ctor inverse exact. Ruff/format/mypy1 GREEN, all native primitive/bootstrap controls UNRUN; no new table/ledger/pool/loop or Writer handle export. Proof native-flat-pool-v1/{WIP2_SOURCE_PROOF,WIP2_STATIC}.json. Original flat DATA/Core b951 WIP13UNRUN retained; actual Source constructor/Venue transition custody/realGR1 stillOPEN. Root pairedfunding273a420a9 SOURCE development candidate (37newALLUNRUN/healthyI/O debt), ordinary merge next after this preserved checkpoint; exact actualclockcut/require_source/ctor tombstone consumed without guessing ABI. Prior codec78 currentPG162STATIC GREEN+RootSourceCLOSED0 preserved; Root isolatedProfile31 actualARM RUNNING8b50759/nofinancialWIP. Root accepted existing virtualUSD USDT1 ONLY original seed accounting convention forGR1, not observedFX or other wallet/funding/ENTRY permission. Existing guard builder supplies actualselected ceilings/steps DATA; full SOURCE/GR1/ENTRY/default/ARM/fullgates/review/merge/5/6 OPEN. Sync82895 terminalLOCK_HELD, no override/mirror-success.\n'
lines[row[0]] = '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | Financial WIP2 same-Writer async census/read witness source+statics1 GREEN/no native, original repository methods preserved; flat13cases UNRUN. ActualSource/Venue/GR1 stillOPEN; preserve then ordinaryconsume Root273 fundingdevcandidate/37UNRUN and qualifyinputs. Priorcodec78 PG162+review retained, isolated31ARM RootRUNNING. ENTRY/default/fullphase OPEN. |\n'
path.write_text(''.join(lines), encoding='utf-8')
for args in [
    ['git', 'diff', '--check'],
    ['git', 'add', 'src/trader/store/repos/paper.py', 'docs/HANDOFF.md'],
    ['git', 'commit', '-m', 'Retain actual same-writer native bootstrap read witness (WIP)'],
    ['git', 'push', 'origin', 'HEAD'],
]:
    subprocess.run(args, cwd=work, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
(proof_dir / 'WIP2_COMMIT.json').write_text(json.dumps({'head': head, 'source_proof_sha256': hashlib.sha256((proof_dir / 'WIP2_SOURCE_PROOF.json').read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print('WIP2', head)
