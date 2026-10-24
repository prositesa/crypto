"""Propagate each original native row owner into the local-USD conversion seams."""
import ast
from pathlib import Path
import json
import hashlib

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
OUT=Path(__file__).parent/'usd-parity-before'
OUT.mkdir(exist_ok=False)
changes={}
for relative in ('src/trader_domain/risk_book.py','src/trader_domain/risk_evaluate.py','src/trader_domain/risk_verify.py'):
    path=WT/relative
    text=path.read_text(encoding='utf-8')
    (OUT/path.name).write_text(text,encoding='utf-8')
    lines=text.splitlines(keepends=True)
    offsets=[0]
    for line in lines:
        offsets.append(offsets[-1]+len(line))
    edits=[]
    calls=[]
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node,ast.Call):
            continue
        name=ast.unparse(node.func)
        owner=None
        if name=='_asset_usd':
            asset=ast.unparse(node.args[1])
            assert asset in ('pool.asset','position.margin_asset','item.margin_asset','spec.margin_asset'),asset
            owner=asset.rsplit('.',1)[0]+'.venue'
        elif name in ('self._usd','self._usd_fraction'):
            asset=ast.unparse(node.args[0])
            if asset=='asset':
                owner='venue'
            else:
                assert asset in ('p.asset','spec.margin_asset','row_spec.margin_asset','pool.asset','position.margin_asset','item.margin_asset','self.spec.margin_asset','held.margin_asset','row.margin_asset'),asset
                owner=asset.rsplit('.',1)[0]+'.venue'
        if owner is not None:
            assert not any(keyword.arg=='venue' for keyword in node.keywords)
            end=offsets[node.end_lineno-1]+node.end_col_offset-1
            assert text[end]==')'
            # Existing calls can have a trailing argument comma on a previous line.
            before=text[offsets[node.lineno-1]+node.col_offset:end].rstrip()
            insertion=(' ' if before.endswith(',') else ', ')+f'venue={owner}'
            edits.append((end,insertion))
            calls.append({'line':node.lineno,'call':ast.unparse(node),'owner':owner})
    for index,insertion in sorted(edits,reverse=True):
        text=text[:index]+insertion+text[index:]
    if relative.endswith('risk_book.py'):
        text=text.replace('def _asset_usd(inputs: RiskInputs, asset: str, amount: Decimal, terms: BookTerms) -> Fraction:', 'def _asset_usd(inputs: RiskInputs, asset: str, amount: Decimal, terms: BookTerms, *, venue: ContractVenue) -> Fraction:')
    elif relative.endswith('risk_evaluate.py'):
        text=text.replace('def _usd(self, asset: str, amount: Decimal) -> Decimal:', 'def _usd(self, asset: str, amount: Decimal, *, venue: ContractVenue) -> Decimal:')
        text=text.replace('def _usd_fraction(self, asset: str, amount: Decimal) -> Fraction:', 'def _usd_fraction(self, asset: str, amount: Decimal, *, venue: ContractVenue) -> Fraction:')
    else:
        text=text.replace('def _usd(self, asset: str, amount: Fraction) -> Fraction:', 'def _usd(self, asset: str, amount: Fraction, *, venue: ContractVenue) -> Fraction:')
    old='if asset == "USD" and account is not None and account.settlement_pool is not None:'
    assert text.count(old)==1,(relative,text.count(old))
    text=text.replace(old,'if asset == "USD" and venue_of(venue) is VenueId.KRAKEN and account is not None and account.settlement_pool is not None:')
    # The original ContractFamily imports are multi-line in both consumer modules.
    if not relative.endswith('risk_book.py'):
        assert '    ContractFamily,\n' in text
        text=text.replace('    ContractFamily,\n','    ContractFamily,\n    ContractVenue,\n',1)
    ast.parse(text)
    path.write_text(text,encoding='utf-8',newline='\n')
    changes[relative]={'before_sha256':hashlib.sha256((OUT/path.name).read_bytes()).hexdigest(),'calls':calls}
(OUT/'callsite-map.json').write_text(json.dumps(changes,indent=2)+'\n',encoding='utf-8')
print(json.dumps({path:len(row['calls']) for path,row in changes.items()}))
