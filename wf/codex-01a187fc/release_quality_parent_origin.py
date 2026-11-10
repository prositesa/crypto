from pathlib import Path
import datetime
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-paper-current-integration'
parent = F / 'src/trader_domain/__init__.py'
raw_parent = parent.read_bytes()
assert raw_parent.decode('utf-8').startswith('"""Layer L0:')
assert b'import ' not in raw_parent
rules = (F / 'pyproject.toml').read_text(encoding='utf-8')
assert 'id = "AR-D-01-L0"' in rules and 'id = "SW-4"' in rules
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO UID/ROOT: Actualqualitynewhelper coldjointalias gapdiscoveredBEFOREsource; no weakened donor0scope. RootREADcurrentDomainparentdoc-only SHA{hashlib.sha256(raw_parent).hexdigest()} +AR-D-01-L0/SW4/credentialcontracts +existinglawfulMarketDatafixedoriginpattern. SUPPLEMENTALfinitelease SAMEqualitytask src/trader_domain/__init__.py ONLYstdlib+ONEfixedDomainmarket_sourcequality-copy definingorigin, literalownalreadyloadedModuleType/noimportresolver. ExactzeroargdeclareatDomainchildEOF andzeroargrequire ofSAMEoriginal immutablemetadata; capturechildmodule/classcompletion/prepare+copy requireFunction/Code/globals/closure/defaults/MRO/slots/descriptors beforecall/getter, parentissuerfunction originals beforeinvocation. Duplicate/early/foreign declaration REFUSE, coldchildrequire+completionjointalias+Code donors0 thenactualrestore. Noinstance/Source/financialpermission/readycache/genericmodule-class-function registry/caller suppliedtarget/authority token/uncheckedcodec/schemaexpansion. Original3Source+oneexistingtestlease retained, Domainchecked2kindbodies/qualitycodecs/math/Clock/Store/CAS/terminalcopyindependence unchanged. Branchclaimcommit+push BEFOREparentedit; wholeoldparentsubsequentimportimpactactualcanonicaltoolaffectedscope+architecture/hardening required, no guessedscope or fullphaseacceptance.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P5 PRICE native target integration |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '| P5 PRICE native target integration | Root01a187fc / UID samequalitysource / win-naji | Sourceclaim3d026e/current3deordinary81a711 retained. Measuredmiddlecopy2→1 implementation scoped3Source+existingtest, nowadditionalDomainparentfixedONEqualityorigin lease afteractualcoldjointaliasgapbeforecode; no genericregistry/authority/schema/cache/guardrelaxation. ExistingStorefirst/terminalstrictcopy/independentlegacy/CAS/Clock/math held. CurrentPG/affectedarchitecture/nativeoriginalfailedcase/full5 OPEN; no soleTCPcause/performanceclaim. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Anchor quality copy helpers to their fixed defining package origin'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('QUALITY_FIXED_PARENT_ORIGIN_SUPPLEMENTAL_LEASE_PUSHED')
