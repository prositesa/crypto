from pathlib import Path

p = Path('docs/HANDOFF.md')
s = p.read_text(encoding='utf-8')
old = 'No current H5 row edit delegated; report actual broken anchor.'
new = ('E11 dispatch source is authored. Whole original module AST is exact after removing only the new protocol, optional keyword and postclaim predicate. '
       'Original lost-claim H1-M03 anchor remains exact once; no H5 row is changed. '
       'Ten literal direct-dispatch cases are authored and unrun, using real DbJournal CAS plus a controlled async barrier and original observation spy. '
       'Invalid metadata keeps actual SENT, reports claimed clock uncertainty and CLOCK_SKEW, and emits no byte; zero and exact-bound values remain legal. '
       'Original stored record and cutoff stay unchanged. Ruff, format and strict mypy pass for both leased files. '
       'Evidence: async-publication-seam-v1/dispatch-k3-v1/SOURCE_AND_SELECTOR_PROOF.json. '
       'Native execution waits for complete clean combined source; Root independently reviews this authored dispatcher.')
assert s.count(old) == 2
s = s.replace(old, new)
heading = '## Summary for the user\n'
assert s.count(heading) == 1
summary = ('\n- The async publication K3 repair is in progress on the same Root branch. '
           'E11 authored only the optional dispatch uncertainty port and ten direct real-Store tests. '
           'Static checks and whole-module inverse pass; native cases remain unrun until the combined source is clean. '
           'Root owns the Engine continuations and independently reviews the dispatcher. '
           'Original 35 passes and the isolated fixture pass remain separate evidence. Full acceptance remains open.\n')
s = s.replace(heading, heading + summary, 1)
p.write_text(s, encoding='utf-8', newline='\n')
