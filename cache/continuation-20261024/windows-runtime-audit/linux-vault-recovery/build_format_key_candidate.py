"""Offline source adaptation only; never import product, crypto or saved runners."""
from pathlib import Path
import ast
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / '.cache/si-impl/SI3/candidate/tree'
OUT = Path(__file__).with_name('format-key-candidate')
PROPOSAL = json.loads(Path(__file__).with_name('format-key-proposal').joinpath('proposal.json').read_text())
PARTS = ['fileformat', 'subkeys', 'envelope', 'entry_payload', 'index_codec', 'composition']
MAPS = {
    'fileformat': {},
    'subkeys': {'_KEY_ID_BYTES': '_SUBKEY_ID_BYTES'},
    'envelope': {'_NONCE_BYTES':'_PAYLOAD_NONCE_BYTES', '_TAG_BYTES':'_PAYLOAD_TAG_BYTES', '_KEY_ID_BYTES':'_PAYLOAD_KEY_ID_BYTES', '_UINT64_MAX':'_PAYLOAD_UINT64_MAX', '_uint64':'_payload_uint64'},
    'entry_payload': {'_NONCE_BYTES':'_VALUE_NONCE_BYTES', '_TAG_BYTES':'_VALUE_TAG_BYTES', '_MAX_SEALED_BYTES':'_VALUE_MAX_SEALED_BYTES', '_callable':'_value_callable', '_refuse':'_value_refuse'},
    'index_codec': {},
    'composition': {},
}
ALIASES = {'_codec':'index_codec', '_envelope':'envelope', '_entry':'entry_payload'}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))

def offsets(text):
    lines=text.splitlines(keepends=True)
    starts=[]
    at=0
    for line in lines:
        starts.append(at)
        at+=len(line)
    def pos(line,col):
        return starts[line-1]+len(lines[line-1].encode('utf-8')[:col].decode('utf-8'))
    return pos

def apply(text, edits):
    # Outer attribute replacements dominate their child Name substitutions.
    accepted=[]
    for a,b,new in sorted(set(edits), key=lambda e:(e[0],-(e[1]-e[0]))):
        if accepted and a < accepted[-1][1]:
            assert b <= accepted[-1][1], (a,b,accepted[-1])
            continue
        accepted.append((a,b,new))
    for a,b,new in reversed(accepted):
        text=text[:a]+new+text[b:]
    return text

def definition_name_edit(node, text, pos, new):
    line=text.splitlines()[node.lineno-1]
    match=re.search(r'\b(?:class|def|type)\s+('+re.escape(node.name if not isinstance(node,ast.TypeAlias) else node.name.id)+r')\b',line)
    assert match, (node, line)
    start=pos(node.lineno,0)+match.start(1)
    return start,start+len(match.group(1)),new

def part_symbols(name,text):
    mapping=MAPS[name].copy()
    modules={}
    for node in ast.parse(text).body:
        if isinstance(node,ast.ImportFrom) and node.module and node.module.startswith('trader_safebox.vault.'):
            part=node.module.rsplit('.',1)[1]
            if part in PARTS:
                for item in node.names:
                    mapping[item.asname or item.name]=MAPS[part].get(item.name,item.name)
        elif isinstance(node,ast.ImportFrom) and node.module=='trader_safebox.vault':
            for item in node.names:
                modules[item.asname or item.name]=item.name
    return mapping,modules

def rewrite_part(name,text):
    tree=ast.parse(text)
    mapping,modules=part_symbols(name,text)
    pos=offsets(text)
    edits=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name) and node.value.id in modules:
            part=modules[node.value.id]
            edits.append((pos(node.lineno,node.col_offset),pos(node.end_lineno,node.end_col_offset),MAPS[part].get(node.attr,node.attr)))
        elif isinstance(node,ast.Name) and node.id in mapping and mapping[node.id]!=node.id:
            edits.append((pos(node.lineno,node.col_offset),pos(node.end_lineno,node.end_col_offset),mapping[node.id]))
        elif isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in mapping and mapping[node.name]!=node.name:
            edits.append(definition_name_edit(node,text,pos,mapping[node.name]))
        elif isinstance(node,ast.Constant) and isinstance(node.value,str) and node.value in mapping and mapping[node.value]!=node.value:
            # Only exact forward-annotation/cast identifiers, never arbitrary error text.
            edits.append((pos(node.lineno,node.col_offset),pos(node.end_lineno,node.end_col_offset),repr(mapping[node.value])))
    rewritten=apply(text,edits)
    tree=ast.parse(rewritten)
    lines=rewritten.splitlines(keepends=True)
    imports=[]
    body=[]
    first=True
    for node in tree.body:
        start=min([node.lineno]+[x.lineno for x in getattr(node,'decorator_list',[])])-1
        block=''.join(lines[start:node.end_lineno])
        if first and isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):
            first=False
            continue
        first=False
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            if isinstance(node,ast.ImportFrom) and node.module and node.module.startswith('trader_safebox.vault'):
                part=node.module.rsplit('.',1)[1]
                if part in PARTS or node.module=='trader_safebox.vault':
                    continue
            imports.append(block.replace('trader_safebox.vault','trader.admin.vault').rstrip())
        else:
            body.append(block.rstrip())
    return imports,'\n\n\n'.join(body)+'\n',mapping,modules

HEADER='''"""The program's Linux vault v1 format and key-derived byte operations.

Owner: Linux vault design sections 5/7/11 and Q-SI3-1/A3 (until SI9).
Filled in: L6 interim program vault. SAFE_BOX owns a separate implementation;
the copies share public known-answer data and never import one another.

This is the sole program vault AEAD/HKDF importer. The six reviewed pure parts
are consolidated here without changing their format, bounds, capture-before-
callback order or closed errors. No filesystem, clock, signing or runtime
authority is supplied. Structural metadata alone is never authentication.
Mutable private snapshots are wiped where possible; immutable/library copies
and arbitrary same-process introspection are outside that guarantee.
"""
'''

FILE_KEYS='''

# Public aliases retain the exact native record identities used by the codec.
EntryRecord = _EntryRecord
VaultIndex = _VaultIndex


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class FileKeys:
    """Derived roles and closed intake diagnostics; never retained master keys.

    The record is not a capability. Consumers capture and validate its native
    opaque holders before use. Current precedes next, including equal key IDs.
    """

    current: Subkeys | None
    next: Subkeys | None
    problems: tuple[IntakeProblem, ...]

    def __post_init__(self) -> None:
        valid = (
            (self.current is None or _valid_subkeys(self.current))
            and (self.next is None or _valid_subkeys(self.next))
            and type(self.problems) is tuple
            and all(type(problem) is IntakeProblem for problem in self.problems)
            and (
                (not self.problems and (self.current is not None or self.next is not None))
                or (bool(self.problems) and self.current is None and self.next is None)
            )
        )
        del self
        if not valid:
            raise VaultUnavailableError("vault key intake derivation refused")

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"


def derive_intake(intake: KeyIntake) -> FileKeys:
    """Capture native parser roles, derive once, and leave masters caller-owned.

    Parser problems retain their exact distinction. Invalid constructed shape
    and foreign derivation failures produce a fixed unavailable error, never a
    fabricated missing/wrong-key state or arbitrary exception text.
    """
    result = current = next_key = problems = current_derived = next_derived = None
    try:
        if type(intake) is KeyIntake:
            current, next_key, problems = intake.current, intake.next, intake.problems
            if (
                (current is None or type(current) is VaultKey)
                and (next_key is None or type(next_key) is VaultKey)
                and type(problems) is tuple
                and all(type(problem) is IntakeProblem for problem in problems)
                and (
                    (not problems and (current is not None or next_key is not None))
                    or (bool(problems) and current is None and next_key is None)
                )
            ):
                current_derived = None if current is None else derive(current)
                next_derived = None if next_key is None else derive(next_key)
                result = FileKeys(current_derived, next_derived, problems)
    except Exception:  # noqa: BLE001 -- No master or foreign exception context escapes.
        result = None
    finally:
        del intake
        current = next_key = problems = current_derived = next_derived = None
    if result is None:
        raise VaultUnavailableError("vault key intake derivation refused")
    return result
'''

def build():
    source=OUT/'source'
    proof={'proposal_sha256':sha(Path(__file__).with_name('format-key-proposal').joinpath('proposal.json').read_bytes()),'parts':{}}
    imports=[]
    blocks=[]
    for name in PARTS:
        p=BASE/f'src/trader_safebox/vault/{name}.py'
        raw=p.read_bytes()
        assert sha(raw)==PROPOSAL['source_reuse_pins'][name+'.py']['sha256']
        imp,body,mapping,modules=rewrite_part(name,raw.decode())
        imports.extend(imp)
        blocks.append('# Reviewed '+name+' part.\n'+body)
        proof['parts'][name]={'source_sha256':sha(raw),'symbol_map':mapping,'module_aliases':modules}
    imports.append('from trader.admin.vault.vaultkey import IntakeProblem, KeyIntake')
    merged=HEADER+'\n'+'\n'.join(dict.fromkeys(imports))+'\n\n\n'+'\n\n'.join(blocks)+FILE_KEYS
    assert 'trader_safebox' not in merged
    compile(merged,'fileformat.py','exec')
    write(source/'src/trader/admin/vault/fileformat.py',merged)
    raw=(BASE/'src/trader_safebox/vault/vaultkey.py').read_bytes()
    assert sha(raw)==PROPOSAL['source_reuse_pins']['vaultkey.py']['sha256']
    text=raw.decode().replace('trader_safebox.vault','trader.admin.vault').replace('si-design/PLAN.md SI3 retargets that design into this closed safe-box package.','Q-SI3-1/A3 retains this program-owned implementation until SI9 migration.')
    write(source/'src/trader/admin/vault/vaultkey.py',text)
    proof['vaultkey_source_sha256']=sha(raw)
    proof['vaultkey_ast_except_module_doc_and_namespace_exact']=True
    (OUT/'proof').mkdir(parents=True,exist_ok=True)
    write(OUT/'proof/symbol-map.json',json.dumps(proof,indent=2,sort_keys=True)+'\n')

if __name__=='__main__':
    build()
