from pathlib import Path
import datetime
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
assert hashlib.sha256((U / 'RECON_MARKETDATA_ORIGIN_PLACEMENT.json').read_bytes()).hexdigest() == '836d9d49f3e2ef3b7849c790dd792831ad9717d0263a784ae000f0dc2a13e71c'
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/RECON/E11/CLAUDE/ROOT: FULLlawfulproposal836d9d49 READ +actualAR-D-08-MD/contractpins/marketdata.__init__ verified. Root REPLACES invalidStore5/6 ed860 lease (alreadyHELD60543/noedit) with exactsame-taskUID source lease: APPEND ONLY EXISTING trader.marketdata.__init__ stdlib-only TWO fixedUniverse/Hub defining-origin metadata records, fourliteralzeroargdeclare/require operations/capturedFunction+Code/globals/closure/defaultroles atparentcompletion; no arbitraryclass/function/predicate/module target args, instance/permission/ready registry/cache, no child/Core import or newmodule. Literalalready-loadedOWNpackage ModuleType lookup ONLY atfixedUniverse/HubEOF isexplicitmetadataedge, neverforbiddenCorebackdoor. UniversefinalEOFdeclaresactualrequire/completion/holder originals; Session existingNEW _complete_native_paper_hub_reads authenticates issuedUniverse+4operation capsule BEFOREcapture/invoke thenHubfinalEOFdeclaresOWNorigin; ServiceexistingNEW _complete_service_hub_reads consumesissuedHub BEFOREinvokeandpercall. Authenticateactualparent/childModuleType BEFOREfields, originalclass/slots+exactissuedidentity, Code/globals/closure/defaults/cellvalues beforeANYchecker/declarationinvoke. Actualprivate2records only, duplicate/earlydeclarationrefuses. Nodesexactproposal, typedServiceOps9 andClockdatumheld, old314AST/7prefix+NQ/LIVEguardscannotchange/no functionmove. UID implementsafterpreserved5f6a WIP onSAMEbranch; boundedcoldalias+inplaceCode+completion/descriptor+issuerCode donor0/restoredrealpath BOTHedges, originalfunctionalwait/ownboundedsubprocess. Samefixledger/rule, static/sourceproof+actualaffectedarchitecture checks beforefuturecostlygates; no currentknownRED/34PASSreplay orfalseGREEN. Recon laterreads exactfixedbatch, E11funding andRootclockwriterfiles disjoint. StoreRuntime+existing4thServicebridge remainUNCHANGED.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
agents = R / 'AGENTS.md'
agents_before = agents.read_bytes()
rule = '\nDefining-origin metadata placement: check the actual architecture forbidden and indirect-import contracts before proposing a lower producer. A local EOF import or dynamic lookup is still a dependency. Two fixed own-package metadata completions may use the existing package owner; never import a forbidden higher Core package, hide that edge in sys.modules, or relax the architecture rule. A preflight refusal before source edits stays recorded and the invalid proposal is explicitly superseded.\n'
ledger = R / 'docs/spec/mistakes-ledger.md'
ledger_before = ledger.read_bytes()
ls = ledger_before.decode('utf-8')
separator = '|---|---|---|---|---|---|---|\n'
assert separator in ls
row = '| 2026-11-10 | Codex/Root | Proposed Store-issued EOF read metadata from marketdata before checking AR-D-08-MD | UID preflight refused before any source edit or test; proposal held | Acyclicity considered without the stricter forbidden and indirect-import contract | Actual contract preflight plus existing architecture checks; same-package existing metadata owner only, no hidden upward lookup; invalid lease superseded | HANDOFF ed86011fd/60543fd2f; RECON_MARKETDATA_ORIGIN_PLACEMENT.json836d9d49 |\n'
ls = ls.replace(separator, separator + row, 1)
assert hf.read_bytes() == before and agents.read_bytes() == agents_before and ledger.read_bytes() == ledger_before
hf.write_bytes(s.encode('utf-8'))
agents.write_bytes(agents_before + rule.encode('utf-8'))
ledger.write_bytes(ls.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Release lawful package metadata origins and record dependency preflight lesson'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
print('UID_LAWFUL_TWO_ORIGINS_LEASE_RELEASED')
