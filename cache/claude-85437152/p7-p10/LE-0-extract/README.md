# LE-0-extract evidence (Claude 85437152 lane LE, branch claude/le1-le2)

Source: Codex PR #28, origin/codex/p11-position-management at a578b26f4 (verbatim copy is
commit eca181b1c on claude/le1-le2). Plan: .cache/learning-design/PLAN.md LE1, LE2, sections
5, 7, 8, 12, 14, 18.

## Files here
- mutations-run1.md / .log: 30 mutations + baseline on a scratch copy (mutroot/), Windows .venv:
  28 KILLED, 2 SURVIVED: LM30 (the test matched the field name "freeze" in a ValidationError)
  and LM03-min (equivalent, see below).
- mutations-run2-freeze.md / .log: after commit a06a5a563 tightened the freeze tests: LM30
  KILLED, LM28 KILLED, LM03-min SURVIVED (equivalent).
- Totals over the 30 unique round-1 mutants: 29 KILLED, 1 equivalent survivor (LM03-min).
  Corrected in round 2 (review finding): the first text said "29 KILLED" for run 1 and the
  PR body "31 mutants, 30 killed", which counted 31 outcomes for 30 mutants.
- Round 2 (review findings, commits 352fd7a12..14a33ea01): see round2/README.md.
- linux-legB-learn.log, linux-legA-learn.log: tests/unit/learn on the Linux runner, 204 passed
  each (pytest step 12.5 s leg B, 14.4 s leg A).
- linux-legB-broad.log: tests/unit/learn + tests/architecture + tests/unit/scaffold/test_hypothesis.py.
- kernel-cost-*.txt: per-update Decimal cost (measure_kernel.py), laptop under varying load.
- mutate.py, measure_kernel.py: the drivers.

## LM03-min (equivalent mutant)
Removing the defensive `min(1, max(0, result))` in m_learn_of cannot change any output:
m_learn_of revalidates the manifest (revalidate_instances="always"), every factor is typed
Factor <= 1 (LM02 kills a raised ceiling) and bound to its discrete set (LM03 kills its removal).
No reachable input makes the product leave [0, 1].

## Behaviour preservation of the learn_seq refactor
kernel_fingerprint() with PR #28's verbatim learn_seq.py and with this branch's learn_seq.py
(memoised ln(2/alpha), ln(1/level); named CUSUM_CLIP_RATIO) are both
c4459199686a8cf8f1b276f7462798132a99fc6ee25b2bea42e299a3b57f3d19.

## Kernel cost (Windows, CPython 3.14.6)
| run | Cusum update | EB update | EB crossed | DecayedMoments update |
|---|---|---|---|---|
| verbatim, idle laptop | 9.5 us | 183.2 us | 56.6 us | 91.2 us |
| memoised, idle laptop | 8.4 us | 75.2 us | 2.9 us | 31.1 us |
| memoised, Docker busy | 15.1 us | 106.6 us | 6.8 us | 144.6 us |
| verbatim, Docker busy | 12.4 us | 270.6 us | 80.5 us | 83.5 us |

Gate sizing taken from this: the MC worlds at gate run the THROTTLE Siegmund check (400 reps,
about 7-9 s Windows) and the EB null (400 x 100, about 9-16 s Windows); the two ARL0 2000 OFF
detectors (about 24-27 s each on Windows) run only under HYPOTHESIS_PROFILE=thorough with 4000 reps.
