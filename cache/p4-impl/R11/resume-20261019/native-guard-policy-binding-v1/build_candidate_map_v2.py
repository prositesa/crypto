"""Preserve v1; add real finite native evidence mapping entry custody."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def once(body, old, new):
    assert body.count(old) == 1, (old[:90], body.count(old))
    return body.replace(old, new)


def main():
    old_path = HERE / 'candidate-bundle-v1-positive2.json'
    assert sha(old_path) == 'a7cd84aacd5ca1b0fe630c61fe60558260c4678cc184d3d0d2ccefe7f50fe5c7'
    bundle = json.loads(old_path.read_text())
    destination = HERE / 'candidates-v2'
    assert not destination.exists()
    bodies = {}
    for name, row in bundle['paths'].items():
        p = Path(row['candidate'])
        assert sha(p) == row['candidate_sha256']
        bodies[name] = p.read_text()
    p = 'src/trader/risk/paper_guard.py'
    body = bodies[p]
    body = once(body, 'type _GuardCommitCutset = tuple[', 'type _GuardCommitEvidenceMap = tuple[MappingProxyType[object, object], tuple[object, ...], tuple[object, ...]]\ntype _GuardCommitCutset = tuple[')
    body = once(body, '    tuple[object, ...],\n    tuple[object, ...],\n]\n', '    tuple[object, ...],\n    tuple[object, ...],\n    tuple[_GuardCommitEvidenceMap, ...],\n]\n')
    body = once(body, 'type(storage) in (dict, proxy)', '(type(storage) is dict or type(storage) is proxy)')
    body = once(body, '        models: list[_GuardCommitModel] = []\n', '        models: list[_GuardCommitModel] = []\n        evidence_maps: list[_GuardCommitEvidenceMap] = []\n')
    old = '''            elif kind is proxy:
                for key, item in cast("Mapping[object, object]", value).items():
                    if type(key) not in (str, CeilingKey, ContractFamily, VenueId):
                        raise TypeError("guard commit mapping key has no original native type")
                    visit(item)'''
    new = '''            elif kind is proxy:
                evidence = cast("MappingProxyType[object, object]", value)
                keys = tuple(evidence)
                if any(not any(type(key) is known for known in (str, CeilingKey, ContractFamily, VenueId)) for key in keys):
                    raise TypeError("guard commit mapping key has no original native type")
                values = tuple(evidence[key] for key in keys)
                evidence_maps.append((evidence, keys, values))
                for item in values:
                    visit(item)'''
    body = once(body, old, new)
    body = once(body, 'tuple(models), producer, (owner_storage, *owner_values), financial,', 'tuple(models), producer, (owner_storage, *owner_values), financial, tuple(evidence_maps),')
    body = once(body, 'rows, storages, links, maps, models, producer, owner_values, _financial = cutset', 'rows, storages, links, maps, models, producer, owner_values, _financial, evidence_maps = cutset')
    needle = '        for value, storage, values, field_set in models:\n'
    insert = '''        for evidence, keys, values in evidence_maps:
            if type(evidence) is not proxy or len(evidence) != len(keys):
                return False
            actual_keys = tuple(evidence)
            if any(not any(type(key) is known for known in (str, CeilingKey, ContractFamily, VenueId)) for key in actual_keys):
                return False
            if any(actual is not expected for actual, expected in zip(actual_keys, keys, strict=True)):
                return False
            if any(evidence[key] is not expected for key, expected in zip(keys, values, strict=True)):
                return False
'''
    body = once(body, needle, insert + needle)
    body = once(body, 'if type(source) not in (dict, proxy) or any(type(key) is not str for key in source):', 'if (type(source) is not dict and type(source) is not proxy) or any(type(key) is not str for key in source):')
    bodies[p] = body
    for name, body in bodies.items():
        ast.parse(body)
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        bundle['paths'][name]['candidate'] = str(target)
        bundle['paths'][name]['candidate_sha256'] = sha(target)
    bundle['schema'] = 'cache-guard-association-prototype-source-v2-positive2'
    bundle['v1_bundle_sha256'] = sha(old_path)
    bundle['mapping_entry_custody'] = 'Actual finite expected mapping container, native keys, lengths and individual value identities captured before initial publication; bounded final checks after original function/link guards. Includes Decimal leaf replacement under the same backing dictionary.'
    bundle['helper_sha256'] = sha(Path(__file__))
    output = HERE / 'candidate-bundle-v2-positive2.json'
    assert not output.exists()
    output.write_text(json.dumps(bundle, indent=2) + '\n')
    print(json.dumps({'receipt': str(output), 'sha256': sha(output), 'paths': len(bodies), 'mapping_entry_custody_added': True, 'runtime': False}))


if __name__ == '__main__':
    main()
