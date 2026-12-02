#!/usr/bin/env python3
"""Judge B stress run: every case of stress_one.py for one engine, each in its own process.

    python diag/paint/judgeB/stress_all.py <engine name> [case,case,...]

A case that runs longer than LIMIT seconds is killed and recorded as a failure (status TIMEOUT).
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIMIT = 1500
REQUIRED = ["muuu_60", "muuu_150", "muuu_200", "bull_30", "frog_40", "muuu_threads6", "muuu_widthonly"]

engine = sys.argv[1]
ename = Path(engine).name
cases = sys.argv[2].split(",") if len(sys.argv) > 2 else REQUIRED
for name in cases:
    try:
        p = subprocess.run([sys.executable, str(HERE / "stress_one.py"), engine, name], cwd=str(ROOT), timeout=LIMIT,
                           capture_output=True, text=True)
        sys.stdout.write(p.stdout)
        if p.returncode != 0:
            print("%-16s %-18s process exit %d: %s" % (engine, name, p.returncode, p.stderr[-1500:]))
            out = HERE / "stress" / ename / (name + ".json")
            if not out.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(dict(engine=engine, case=name, status="CRASH", message=p.stderr[-1500:]), indent=1))
    except subprocess.TimeoutExpired:
        print("%-16s %-18s TIMEOUT after %d s" % (engine, name, LIMIT))
        out = HERE / "stress" / ename / (name + ".json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(dict(engine=engine, case=name, status="TIMEOUT", seconds=LIMIT), indent=1))
    sys.stdout.flush()
