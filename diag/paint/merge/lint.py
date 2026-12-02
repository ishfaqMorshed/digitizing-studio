#!/usr/bin/env python3
"""Merge: no dead code in the painted block. Lists PAINT_* constants and paint* / finish functions of the engine
that nothing uses, local names assigned in those functions and never read, and (if pyflakes is installed)
what pyflakes says about the lines the merge added.     python diag/paint/merge/lint.py [engine file]"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "engines" / "paint" / "digitize.py"
src = path.read_text()
tree = ast.parse(src)
bad = 0
for node in tree.body:
    names = []
    if isinstance(node, ast.Assign):
        names = [t.id for t in node.targets if isinstance(t, ast.Name) and t.id.startswith(("PAINT_", "TOO_SMALL"))]
    elif isinstance(node, (ast.FunctionDef, ast.ClassDef)) and (node.name.lower().startswith("paint") or node.name == "finish"):
        names = [node.name]
    for n in names:
        uses = len(re.findall(r"\b%s\b" % re.escape(n), src)) - 1
        if uses == 0:
            bad += 1
            print("UNUSED at module level: %s (line %d)" % (n, node.lineno))
for fn in ast.walk(tree):
    if isinstance(fn, ast.FunctionDef) and (fn.name.startswith("paint") or fn.name in ("finish", "digitize") or any(
            isinstance(p, ast.ClassDef) and p.name == "PaintLinker" and fn in p.body for p in tree.body)):
        stored, loaded = {}, set()
        for n in ast.walk(fn):
            if isinstance(n, ast.Name):
                if isinstance(n.ctx, ast.Store):
                    stored.setdefault(n.id, n.lineno)
                else:
                    loaded.add(n.id)
        for name, line in sorted(stored.items(), key=lambda t: t[1]):
            if name not in loaded and name != "_":
                bad += 1
                print("assigned, never read: %s in %s() (line %d)" % (name, fn.name, line))
print("%d finding(s) in %s" % (bad, path.name))
try:
    import subprocess
    out = subprocess.run([sys.executable, "-m", "pyflakes", str(path)], capture_output=True, text=True).stdout
    if out.strip():
        print("pyflakes:\n" + out)
except Exception as e:  # noqa: BLE001
    print("pyflakes not run:", e)
