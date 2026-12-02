"""Full benchmark of a variant of the engine: trial.py tag [--cases a,b] NAME=value ...
Copies engines/paint-colour/digitize.py to diag/paint/paint-colour/trials/<tag>/ with the named constants
replaced, runs paint_bench.py on it and prints the result rows."""
import re, subprocess, sys
from pathlib import Path
root = Path('.').resolve()
tag, args = sys.argv[1], sys.argv[2:]
cases = 'muuu_127'
if args and args[0] == '--cases':
    cases, args = args[1], args[2:]
src = (root / 'engines/paint-colour/digitize.py').read_text()
for kv in args:
    k, v = kv.split('=')
    src, n = re.subn(r'(?m)^%s = [^#\n]*' % re.escape(k), lambda m: '%s = %s   ' % (k, v), src)
    assert n == 1, k
d = root / 'diag/paint/paint-colour/trials' / tag
d.mkdir(parents=True, exist_ok=True)
(d / 'digitize.py').write_text(src)
cmd = [str(root / '.venv/bin/python'), 'paint_bench.py', '--engine', str(d), '--out', str(d / 'out')] + (['--only', cases] if cases != 'all' else [])
r = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
rows = [l for l in r.stdout.splitlines() if l.startswith(('muuu', 'case', '    main'))]
print('\n'.join('%-10s %s' % (tag, l) for l in rows) if rows else r.stdout[-2000:] + r.stderr[-3000:])
