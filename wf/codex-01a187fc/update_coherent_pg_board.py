from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
states = {
    'P5 current PAPER consumer integration': ('Root01a187fc / win-naji', 'Coherent69f9e1f2 ordinary union frozenCLEAN/pushed: copye831/Funding0b1/fixture0119, all other tracked inputs exact0119. Root CURRENT official DEFAULT fullaffectedPG RUNNING in own immutable detached W; all35selectors/93cases input-qualified. Olde4 actual26PASS15FAIL/CLEAN retained. New37+40/failed15/genuineService1 native NOTSTARTED; default operating/fullphase OPEN.'),
    'P5 checked terminal market copy': ('Root01a187fc / UID source / Recon review / win-naji', 'Exacte831 SAMEbatch CLOSED0 source integrated69f9e1f2. Root currentfullaffectedPG RUNNING on coherent candidate; whole37 nativeUNRUN. Original HOST2-to-1 and newField6 donor0/restore retained; actual performance sufficiency and phase acceptance OPEN.'),
    'P5 funding issued-cut/current-root pairing (PR162/final train)': ('Root01a187fc / E11 source+integration / Recon review / win-naji', 'Exact0b1 SAMEbatch CLOSED0 source integrated730 then69f9e1f2, all other inputs qualified. Root currentfullaffectedPG RUNNING, new40 nativeUNRUN and genuineServicepositive1 stillRED on original6905 until actualchanged-source proof. All cut/history/Clock constraints held; fullphase OPEN.'),
    'P5 nonempty S9 operating recovery facts': ('Root01a187fc / UID read-only cofactor refinement / E11 retained recovery source / win-naji', 'Existing source501/new11 UNRUN and current bridge preflightdbbed retained. UID now refines ONLY exact missing Source/Runtime/Store STATE cofactor contract against immutable0119; no source lease/edit yet, no remap of delivered evidence. Nonempty restart/physical closure/receivers/midnight outcome remain explicit blockers.'),
}
found = set()
for i, line in enumerate(lines):
    for title, (owner, state) in states.items():
        if line.startswith('| ' + title + ' |'):
            assert title not in found
            found.add(title)
            lines[i] = f'| {title} | {owner} | {state} |\n'
assert found == states.keys()
assert hf.read_bytes() == before
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Update current coherent preflight owners and exact recovery next step'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('CURRENT_COHERENT_PG_BOARD_UPDATED')
