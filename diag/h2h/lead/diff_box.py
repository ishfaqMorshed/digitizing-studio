"""Box (mm) round the blocks of plan B that are not in plan A: diff_box.py A.json B.json out.json"""
import json, sys, numpy as np
A, B = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
sa = {json.dumps(b) for c in A['colours'] for b in c['blocks']}
new = [b for c in B['colours'] for b in c['blocks'] if json.dumps(b) not in sa]
pts = np.array([p for b in new for p in b])
print(len(new), 'changed blocks, box', pts.min(0).round(1), pts.max(0).round(1))
json.dump([float(v) for v in list(pts.min(0) - 1.0) + list(pts.max(0) + 1.0)], open(sys.argv[3], 'w'))
