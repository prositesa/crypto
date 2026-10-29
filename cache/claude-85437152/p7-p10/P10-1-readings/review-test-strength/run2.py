"""Batch 2 of the reviewer mutants on tree3 (runs beside batch 1)."""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
env = dict(os.environ, RV_TREE=os.path.join(HERE, "tree3"), RV_TAG="-b2")
ids = ["P23-p2-stale-level-read", "P24-p3-reference-aged", "P25-advance-no-age-check",
       "V09-s11-market-condition", "P26-empty-calendar-unknown"]
ids = sys.argv[1:] or ids
sys.exit(subprocess.call([sys.executable, "-I", os.path.join(HERE, "mutate.py"), "trigger", *ids], env=env))
