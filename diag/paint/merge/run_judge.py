#!/usr/bin/env python3
"""Merge step: run the reviewers' own check scripts on an engine WITHOUT writing into the reviewers' folders.

    python diag/paint/merge/run_judge.py tiny_sizes  engines/paint
    python diag/paint/merge/run_judge.py falsepos    engines/paint
    python diag/paint/merge/run_judge.py stress_one  engines/paint muuu_150
    python diag/paint/merge/run_judge.py stress_all  engines/paint [case,case,...]
    python diag/paint/merge/run_judge.py inspect_plan out/paint/paint [case ...]
    python diag/paint/merge/run_judge.py extra_checks leak paint      (or: fqs paint)

The script that runs is the reviewer's file as it stands (diag/paint/judgeB/*.py, diag/paint/judgeA/inspect_plan.py),
read from disk and executed under its own path, so every input it reads (degraded copies, frozen cases) is the
same. The one thing changed, by an asserted text replacement, is the folder it writes to: diag/paint/merge/
instead of diag/paint/judgeB/ or diag/paint/judgeA/. stress_all is the reviewer's loop (one case, one process,
one after the other, the same case list and time limit, both read from stress_all.py) around the redirected
stress_one."""
import ast
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
JB, JA = ROOT / "diag" / "paint" / "judgeB", ROOT / "diag" / "paint" / "judgeA"
SWAPS = {
    "tiny_sizes": (JB / "tiny_sizes.py", 'out = HERE / "tiny" / engine\n', 'out = Path(%r) / "tiny" / engine\n' % str(HERE)),
    "falsepos": (JB / "falsepos.py", 'out = HERE / "falsepos" / engine\n', 'out = Path(%r) / "falsepos" / engine\n' % str(HERE)),
    "stress_one": (JB / "stress_one.py", 'out_dir = ROOT / "diag" / "paint" / "judgeB" / "stress" / engine\n',
                   'out_dir = ROOT / "diag" / "paint" / "merge" / "stress" / engine\n'),
    "inspect_plan": (JA / "inspect_plan.py", 'dest = Path(__file__).resolve().parent / ("inspect_%s.json" % out.name)\n',
                     'dest = Path(%r) / ("inspect_%%s.json" %% out.name)\n' % str(HERE)),
    "extra_checks": (JB / "extra_checks.py", 'HERE = Path(__file__).resolve().parent\nROOT = HERE.parents[2]\n',
                     'HERE = Path(%r)\nROOT = HERE.parents[2]\n' % str(HERE)),
}


def run(what, args):
    path, old, new = SWAPS[what]
    src = path.read_text()
    assert src.count(old) == 1, (what, src.count(old))
    sys.argv = [str(path)] + args
    exec(compile(src.replace(old, new), str(path), "exec"), {"__name__": "__main__", "__file__": str(path)})


def stress_all(engine, cases):
    tree = ast.parse((JB / "stress_all.py").read_text())
    consts = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
              for t in n.targets if isinstance(t, ast.Name) and t.id in ("LIMIT", "REQUIRED")}
    ename = Path(engine).name
    for name in cases or consts["REQUIRED"]:
        out = HERE / "stress" / ename / (name + ".json")
        try:
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "stress_one", engine, name], cwd=str(ROOT),
                               timeout=consts["LIMIT"], capture_output=True, text=True)
            sys.stdout.write(p.stdout)
            if p.returncode != 0:
                print("%-16s %-18s process exit %d: %s" % (engine, name, p.returncode, p.stderr[-1500:]))
                if not out.exists():
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps(dict(engine=engine, case=name, status="CRASH", message=p.stderr[-1500:]), indent=1))
        except subprocess.TimeoutExpired:
            print("%-16s %-18s TIMEOUT after %d s" % (engine, name, consts["LIMIT"]))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(dict(engine=engine, case=name, status="TIMEOUT", seconds=consts["LIMIT"]), indent=1))
        sys.stdout.flush()


if __name__ == "__main__":
    what, rest = sys.argv[1], sys.argv[2:]
    if what == "stress_all":
        stress_all(rest[0], rest[1].split(",") if len(rest) > 1 else None)
    else:
        run(what, rest)
