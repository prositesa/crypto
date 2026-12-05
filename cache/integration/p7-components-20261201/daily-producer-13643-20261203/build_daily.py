"""Build an isolated, content-only Daily producer candidate; never edit the worktree."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import textwrap

ROOT = Path('C:/Users/NSDAA/Documents/Codex/2026-12-02/p7-normal-final-production')
OUT = Path(__file__).resolve().parent / 'candidate'
DONOR = '841a6e846d2195d8e624601604376abc5e370083'
BASE = '13643cf6a4b48c385b9c7435a46064ab1414154a'
BEFORE: dict[str, bytes] = {}
AFTER: dict[str, bytes] = {}


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def source(path: str, ref: str = DONOR) -> str:
    return git('show', f'{ref}:{path}').decode('utf-8')


def original(path: str) -> str:
    try:
        value = git('show', f'{BASE}:{path}')
    except subprocess.CalledProcessError:
        value = b''
    BEFORE[path] = value
    return value.decode('utf-8')


def save(path: str, text: str) -> None:
    if path not in BEFORE:
        original(path)
    AFTER[path] = text.encode('utf-8')


def node_source(text: str, node: ast.AST) -> str:
    first = min([node.lineno, *(x.lineno for x in getattr(node, 'decorator_list', []))])
    return '\n'.join(text.splitlines()[first - 1:node.end_lineno])


def definitions(text: str) -> dict[str, ast.AST]:
    return {n.name: n for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def imports(text: str) -> dict[tuple[int, str], ast.ImportFrom]:
    return {(n.level, n.module or ''): n for n in ast.parse(text).body if isinstance(n, ast.ImportFrom)}


def add_imports(base: str, donor: str) -> str:
    """Only add donor import names; preserve base names, order and aliases."""
    donor_tree = ast.parse(donor)
    donor_froms = [n for n in ast.walk(donor_tree) if isinstance(n, ast.ImportFrom)]
    for n in donor_froms:
        if n.module == '__future__':
            continue
        tree = ast.parse(base)
        candidates = [x for x in ast.walk(tree) if isinstance(x, ast.ImportFrom) and (x.level, x.module) == (n.level, n.module)]
        if candidates:
            target = candidates[0]
            existing = {(a.name, a.asname) for a in target.names}
            extra = [a for a in n.names if (a.name, a.asname) not in existing]
            if not extra:
                continue
            all_names = [*target.names, *extra]
            module = '.' * target.level + (target.module or '')
            code = 'from ' + module + ' import (\n' + ''.join('    ' + a.name + ((' as ' + a.asname) if a.asname else '') + ',\n' for a in all_names) + ')'
            indent = ' ' * target.col_offset
            code = code.replace('\n', '\n' + indent)
            lines = base.splitlines(keepends=True)
            lines[target.lineno - 1:target.end_lineno] = [indent + code + '\n']
            base = ''.join(lines)
        else:
            # All new runtime imports belong before TYPE_CHECKING. Type-only
            # dependencies are copied inside the existing TYPE_CHECKING block.
            is_type = any(isinstance(parent, ast.If) and isinstance(parent.test, ast.Name) and parent.test.id == 'TYPE_CHECKING' and n in list(ast.walk(parent)) for parent in donor_tree.body)
            line = textwrap.dedent(node_source(donor, n))
            if is_type:
                tree = ast.parse(base)
                blocks = [x for x in tree.body if isinstance(x, ast.If) and isinstance(x.test, ast.Name) and x.test.id == 'TYPE_CHECKING']
                if not blocks:
                    raise ValueError('TYPE_CHECKING block required')
                at = blocks[0].end_lineno
                lines = base.splitlines(keepends=True)
                lines[at:at] = ['\n' + '\n'.join('    ' + x for x in line.splitlines()) + '\n']
                base = ''.join(lines)
            else:
                marker = '\nif TYPE_CHECKING:'
                if marker not in base:
                    raise ValueError('runtime import insertion marker required')
                base = base.replace(marker, '\n' + line + '\n' + marker, 1)
    # Ordinary imports (Decimal/Fraction/etc) absent from base.
    for n in donor_tree.body:
        if isinstance(n, ast.Import):
            code = node_source(donor, n)
            if code not in base:
                base = base.replace('\nfrom typing import', '\n' + code + '\nfrom typing import', 1)
    return base


def additive_defs(path: str, names: set[str] | None = None) -> str:
    before, donor = original(path), source(path)
    olddefs, newdefs = definitions(before), definitions(donor)
    for name in olddefs.keys() & newdefs.keys():
        if ast.dump(olddefs[name], include_attributes=False) != ast.dump(newdefs[name], include_attributes=False):
            raise ValueError(f'existing definition drift: {path}:{name}')
    value = add_imports(before, donor)
    for n in ast.parse(donor).body:
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or n.name in olddefs or (names is not None and n.name not in names):
            continue
        following = [x for x in ast.parse(donor).body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and x.lineno > n.lineno and x.name in olddefs]
        text = node_source(donor, n)
        if following:
            target = definitions(value)[following[0].name]
            first = min([target.lineno, *(x.lineno for x in getattr(target, 'decorator_list', []))])
            lines = value.splitlines(keepends=True)
            lines[first - 1:first - 1] = [text + '\n\n\n']
            value = ''.join(lines)
        else:
            value = value.rstrip() + '\n\n\n' + text + '\n'
    return value


def main() -> None:
    assert git('rev-parse', BASE).decode().strip() == BASE
    scores = 'src/trader/agent/brain/scores.py'
    s = additive_defs(scores)
    s = s.replace('type _CellKey =', 'type _PoolKey = tuple[Role, int, int]\ntype _Identity = tuple[tuple[object, ...], int, str]\n\n_KINDS: Final = (ScoreRecord, WeightSnapshotRecord, CalibrationSnapshotRecord)\n\ntype _CellKey =', 1)
    save(scores, s)
    daily = 'src/trader/agent/brain/daily_snapshots.py'
    save(daily, additive_defs(daily))
    factory = 'src/trader/sys/service/brain_snapshots.py'
    save(factory, source(factory))
    keys = 'src/trader/config/brain_keys.py'
    text = original(keys)
    addition = '''ENSEMBLE_POOL_W_CLIM_INITIAL: Final = _decimal("ensemble.pool.w_clim_initial", "0.25", "0", "0.5")
ENSEMBLE_WEIGHTS_MIN_N_EFF: Final = _integer(
    "ensemble.weights.min_n_eff", 150, 50, 2000, source=_P9_SOURCE
)
ENSEMBLE_WEIGHTS_SHRINK_N0: Final = _integer(
    "ensemble.weights.shrink_n0", 300, 50, 5000, source=_P9_SOURCE
)
ENSEMBLE_WEIGHTS_STEP_CAP: Final = _decimal("ensemble.weights.step_cap", "0.10", "0.01", "0.5")
DAILY_WEIGHT_H_KEYS: Final[tuple[AnyKey, ...]] = (
    ENSEMBLE_POOL_W_CLIM_INITIAL,
    ENSEMBLE_WEIGHTS_MIN_N_EFF,
    ENSEMBLE_WEIGHTS_SHRINK_N0,
    ENSEMBLE_WEIGHTS_STEP_CAP,
)

'''
    text = text.replace('P9_H_KEYS: Final[tuple[AnyKey, ...]] = (', addition + 'P9_H_KEYS: Final[tuple[AnyKey, ...]] = (', 1)
    text = text.replace('    ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS,\n)', '    ENSEMBLE_WEIGHTS_HALF_LIFE_DAYS,\n    *DAILY_WEIGHT_H_KEYS,\n)', 1)
    save(keys, text)
    # Preserve the exact original FINAL score joins, pruning unrelated pairing
    # helpers and the unused label-id formatter from this NEW pure leaf.
    final_path = 'src/trader/agent/brain/final_labels.py'
    final_source = source(final_path)
    final_tree = ast.parse(final_source)
    final_defs = definitions(final_source)
    needed = {'final_score_cells'}
    while True:
        names = {x.id for name in needed for x in ast.walk(final_defs[name]) if isinstance(x, ast.Name)}
        extra = set(final_defs).intersection(names) - needed
        if not extra:
            break
        needed |= extra
    # Annotations/constants and imported names participate in the closure.
    final_nodes = [n for n in final_tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in needed]
    names = {x.id for n in final_nodes for x in ast.walk(n) if isinstance(x, ast.Name)}
    names.add('TYPE_CHECKING')
    while True:
        previous = set(names)
        for n in final_tree.body:
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                assigned = {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
                if assigned & names:
                    names.update(x.id for x in ast.walk(n) if isinstance(x, ast.Name))
        if names == previous:
            break
    parts = ['"""Pure original FINAL scoring over the actual journal prefix; no publisher."""', 'from __future__ import annotations']
    for n in final_tree.body:
        if isinstance(n, ast.ImportFrom) and n.module != '__future__':
            selected = [x for x in n.names if (x.asname or x.name) in names]
            if selected:
                parts.append('from ' + (n.module or '') + ' import (' + ', '.join(x.name + (' as ' + x.asname if x.asname else '') for x in selected) + ')')
        elif isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == 'TYPE_CHECKING':
            child = []
            for imp in n.body:
                if not isinstance(imp, ast.ImportFrom):
                    continue
                selected = [x for x in imp.names if (x.asname or x.name) in names]
                if selected:
                    child.append('    from ' + (imp.module or '') + ' import ' + ', '.join(x.name for x in selected))
            if child:
                parts.append('if TYPE_CHECKING:\n' + '\n'.join(child))
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            assigned = {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
            if assigned & names:
                parts.append(node_source(final_source, n))
        elif n in final_nodes:
            parts.append(node_source(final_source, n))
    save(final_path, '\n\n\n'.join(parts) + '\n')
    label_source = source('src/trader/agent/brain/labels.py')
    error = definitions(label_source)['LabelRefusedError']
    save('src/trader/agent/brain/labels.py', '"""Original label kernel error and pack read port; no label owner."""\n\nfrom collections.abc import Callable\n\nfrom trader_domain.brain_pack import EvidencePack\n\ntype PackLoader = Callable[[str], EvidencePack | None]\n\n\n' + node_source(label_source, error) + '\n')
    save('src/trader_domain/brain_final_label_state.py', source('src/trader_domain/brain_final_label_state.py'))
    ids = 'src/trader_domain/brain_ids.py'
    ids_source = source(ids)
    save(ids, original(ids).rstrip() + '\n\n\n' + node_source(ids_source, definitions(ids_source)['final_label_id_of']) + '\n')
    records = 'src/trader_domain/brain_records.py'
    before_records, donor_records = original(records), source(records)
    record = node_source(donor_records, definitions(donor_records)['OutcomeLabelRecordV3'])
    before_records = before_records.replace('type NativeOutcomeLabel = OutcomeLabelRecord | OutcomeLabelRecordV2', record + '\n\n\ntype NativeOutcomeLabel = OutcomeLabelRecord | OutcomeLabelRecordV2 | OutcomeLabelRecordV3', 1)
    before_records = before_records.replace('from trader_domain.brain_ids import (', 'from trader_domain.brain_final_label_state import FinalLabelEvidenceV1, FinalLabelTargetV1\nfrom trader_domain.brain_ids import (\n    final_label_id_of,', 1)
    before_records = before_records.replace('        (RecordKind.OUTCOME_LABEL, 2): OutcomeLabelRecordV2,', '        (RecordKind.OUTCOME_LABEL, 2): OutcomeLabelRecordV2,\n        (RecordKind.OUTCOME_LABEL, 3): OutcomeLabelRecordV3,', 1)
    assert 'class OutcomeLabelRecordV3' in before_records and '(RecordKind.OUTCOME_LABEL, 3): OutcomeLabelRecordV3' in before_records
    save(records, before_records)
    admin = 'src/trader/sys/service/brain_admin.py'
    admin_source = original(admin)
    admin_source = admin_source.replace('    P9_H_KEYS,', '    P9_H_KEYS,\n    DAILY_WEIGHT_H_KEYS,', 1)
    admin_source = admin_source.replace('    {key.name: key for key in (*_CYCLE_KEYS, AI_BOOK, *MODEL_KEYS.values(), *PROVIDER_ENABLED_KEYS)}', '    {key.name: key for key in (*_CYCLE_KEYS, *DAILY_WEIGHT_H_KEYS, AI_BOOK, *MODEL_KEYS.values(), *PROVIDER_ENABLED_KEYS)}', 1)
    # The original key-specific adapter pattern already used by cycle_values
    # serializes Decimal as the strict text form used by this existing wire.
    admin_source = admin_source.replace('            aw.SettingChangeV2.model_validate({"key": row.key, "value": native}, strict=True)', '''            if key in DAILY_WEIGHT_H_KEYS:
                raw = registry.adapter(key).dump_json(native, warnings="error")
                aw.SettingChangeV2.model_validate_json(
                    canonical_bytes({"key": row.key, "value": loads_strict(raw)}), strict=True
                )
            else:
                aw.SettingChangeV2.model_validate({"key": row.key, "value": native}, strict=True)''', 1)
    admin_source = admin_source.replace('        if key is AI_BOOK and not any(row.key == name for row in values):', '        if (key is AI_BOOK or key in DAILY_WEIGHT_H_KEYS) and not any(row.key == name for row in values):', 1)
    admin_source = admin_source.replace('            value = registry.parse_value(key, json.dumps(value))\n        result[name] =', '''            if key in DAILY_WEIGHT_H_KEYS:
                raw = registry.adapter(key).dump_json(value, warnings="error")
                value = registry.parse_value(key, raw.decode("utf-8"))
                raw = registry.adapter(key).dump_json(value, warnings="error")
                value = loads_strict(raw)
            else:
                value = registry.parse_value(key, json.dumps(value))
        result[name] =''', 1)
    # _ALLOWED supplies the existing V2 HUMAN CYCLE_SET writer. Register these
    # four keys in that verb's own tuple without admitting other P9 H keys.
    admin_source = admin_source.replace('    ENSEMBLE_POOL_MIN_OK,\n)', '    ENSEMBLE_POOL_MIN_OK,\n    *DAILY_WEIGHT_H_KEYS,\n)', 1)
    save(admin, admin_source)
    factory_source = AFTER[factory].decode()
    factory_source = factory_source.replace('from trader_domain.brain_weights import', 'from trader.sys.service.brain_admin import _merged\nfrom trader_domain.brain_weights import', 1)
    factory_source = factory_source.replace('    return cast(\n', '''    if key.name not in values:
        current = _merged(files._base, files.values, registry=files._registry)  # noqa: SLF001 -- Same checked settings owner and actual registered overrides.
        value = current.get(key)
        raw = files._registry.adapter(key).dump_json(value, warnings="error")  # noqa: SLF001 -- Same strict native key adapter.
        return cast("T", files._registry.parse_value(key, raw.decode("utf-8")))  # noqa: SLF001 -- Same original key validator.
    return cast(
''', 1)
    save(factory, factory_source)
    service = 'src/trader/sys/service/brain.py'
    service_source = original(service)
    service_source = service_source.replace('from trader.agent.brain.journal import BrainJournal', 'from trader.agent.brain.daily_snapshots import DailySnapshotRun, DailySnapshots\nfrom trader.agent.brain.journal import BrainJournal', 1)
    service_source = service_source.replace('from trader.sys.service.brain_status_listener import', 'from trader.sys.service.brain_snapshots import production_daily_snapshots\nfrom trader.sys.service.brain_status_listener import', 1)
    # Constructor-bound optional DATA; no new lifetime or background actor.
    marker = '        self._cycle: BrainCycleEngine | None = None'
    assert marker in service_source
    service_source = service_source.replace(marker, marker + '\n        self._daily: DailySnapshots | None = None\n        self._daily_snapshot_result: DailySnapshotRun | None = None', 1)
    marker = '            self._baselines = self._cycle.baselines'
    service_source = service_source.replace(marker, marker + '\n            if isinstance(exchange_time, ObservedExchangeTime):\n                self._daily = production_daily_snapshots(\n                    self.runtime, self._settings_file, self._packs, exchange_time\n                )', 1)
    marker = '    async def _market_events(self) -> None:'
    service_source = service_source.replace(marker, '    @property\n    def daily_snapshot_result(self) -> DailySnapshotRun | None:\n        """Last daily publication DATA from this existing service owner."""\n        return self._daily_snapshot_result\n\n' + marker, 1)
    service_source = service_source.replace('                await events.get()\n                cycle.wake()', '                await events.get()\n                if self._daily is not None:\n                    self._daily_snapshot_result = self._daily.tick()\n                cycle.wake()', 1)
    service_source = service_source.replace('            if self._cycle is not None:\n                await self._cycle.start()', '            if self._cycle is not None:\n                if self._daily is not None:\n                    self._daily_snapshot_result = self._daily.tick()\n                await self._cycle.start()', 1)
    save(service, service_source)
    OUT.mkdir(parents=True, exist_ok=True)
    for path, data in AFTER.items():
        target = OUT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    patch = ''.join(''.join(difflib.unified_diff(BEFORE[p].decode().splitlines(keepends=True), AFTER[p].decode().splitlines(keepends=True), fromfile='a/' + p if BEFORE[p] else '/dev/null', tofile='b/' + p)) for p in AFTER)
    (OUT.parent / 'source.patch').write_text(patch, encoding='utf-8', newline='\n')
    manifest = {'base': BASE, 'donor': DONOR, 'functional_status': 'UNRUN', 'paths': [{'path': p, 'before_sha256': hashlib.sha256(BEFORE[p]).hexdigest() if BEFORE[p] else None, 'after_sha256': hashlib.sha256(AFTER[p]).hexdigest(), 'before_blob': git('hash-object', '--stdin',).decode().strip() if False else None} for p in AFTER]}
    (OUT.parent / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'paths': len(AFTER), 'cache': str(OUT), 'patch_bytes': len(patch.encode())}))


if __name__ == '__main__':
    main()
