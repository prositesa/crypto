from pathlib import Path

p = Path(".cache/eng-fix/spec_domain.py")
t = p.read_text(encoding="utf-8")
old = '("WA2 happy eyeballs 0.25, named test", WS, "happy_eyeballs_delay=None,", "happy_eyeballs_delay=0.25,", T_CANCEL),'
new = '("WA2 happy eyeballs 0.25, pin test alone", WS, "happy_eyeballs_delay=None,", "happy_eyeballs_delay=0.25,", T_CANCEL + ["-k", "tried_in_turn"]),'
assert old in t
p.write_text(t.replace(old, new), encoding="utf-8")
