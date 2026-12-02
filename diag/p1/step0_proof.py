"""Step 0 proof: the refactored-only engine gives byte-identical stitch plans.

    python diag/p1/step0_proof.py

Copies engines/p1-foundation/refactor_only.py to a scratch engine folder (bench.py needs a folder
holding digitize.py), runs the benchmark into out/bench/p1-foundation-step0 and compares each
<case>_stitches.json and <case>.dst byte for byte with out/bench/baseline."""
import filecmp, hashlib, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
eng = ROOT / "diag/p1/steps/step0"
eng.mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "engines/p1-foundation/refactor_only.py", eng / "digitize.py")
out = ROOT / "out/bench/p1-foundation-step0"
subprocess.run([sys.executable, str(ROOT / "bench.py"), "--engine", str(eng), "--out", str(out)], check=True, stdout=subprocess.DEVNULL)
ok = True
for case in ("saints", "bull", "frog", "bull_cap"):
    for ext in ("_stitches.json", ".dst"):
        a, b = ROOT / "out/bench/baseline" / (case + ext), out / (case + ext)
        same = filecmp.cmp(a, b, shallow=False)
        ok &= same
        print("%-9s %-15s %s  sha256 %s" % (case, ext, "IDENTICAL" if same else "DIFFERENT", hashlib.sha256(b.read_bytes()).hexdigest()[:16]))
print("=> %s" % ("BYTE-IDENTICAL ON ALL FOUR CASES" if ok else "NOT IDENTICAL"))
sys.exit(0 if ok else 1)
