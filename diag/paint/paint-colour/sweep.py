"""Run proxy.py with engine constants overridden: sweep.py case tag NAME=value ..."""
import sys, runpy
sys.path.insert(0, 'engines/paint-colour')
import digitize as dg
case, tag = sys.argv[1], sys.argv[2]
for kv in sys.argv[3:]:
    k, v = kv.split('=')
    setattr(dg, k, type(getattr(dg, k))(float(v)))
sys.argv = ['proxy.py', case, tag]
runpy.run_path('diag/paint/paint-colour/proxy.py', run_name='__main__')
