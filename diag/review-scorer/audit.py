"""Reviewer's own audit: every file qa.py opens, every module it imports from the workspace, any subprocess."""
import sys, io, contextlib, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "diag/review-scorer/min_baseline"
opened, procs = set(), []
def hook(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        try:
            p = Path(os.fsdecode(args[0])).resolve()
        except Exception:
            return
        mode = args[1] if len(args) > 1 else "?"
        opened.add((str(p), str(mode)))
    elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork"):
        procs.append((event, str(args)[:200]))
sys.addaudithook(hook)
sys.path.insert(0, str(ROOT))
before = set(sys.modules)
import qa
sys.argv = ["qa.py", "--run", str(RUN), "--quiet"]
with contextlib.redirect_stdout(io.StringIO()):
    qa.main()
ws = sorted((p, m) for p, m in opened if p.startswith(str(ROOT)) and "/.venv/" not in p and "__pycache__" not in p)
print("workspace files opened (mode):")
for p, m in ws:
    print("   %-60s %s" % (os.path.relpath(p, ROOT), m))
print("subprocess / exec events:", procs)
mods = sorted((n, getattr(m, "__file__", None)) for n, m in sys.modules.items() if n not in before and getattr(m, "__file__", None) and str(ROOT) in str(m.__file__) and "/.venv/" not in str(m.__file__))
print("modules loaded from the workspace:", mods)
print("environment variables read by qa.py source:", "environ" in (ROOT / "qa.py").read_text(), "| by bench_holdout.py:", "environ" in (ROOT / "bench_holdout.py").read_text())
