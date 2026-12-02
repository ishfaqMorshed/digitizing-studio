"""On a ring: angle between each stitch and the ring's radial direction, by clock position.
0 deg = stitch lies across the ring (a satin column), 90 deg = stitch lies along the ring (rows parallel to the edge)."""
import sys
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import plan as P


def ring(name, side, pass_idx, r0, r1, cx=48.0, cy=48.0, min_len=1.0):
    c = P.load(name, side)[pass_idx]
    rows = []
    for b in c["blocks"]:
        d = np.diff(b, axis=0)
        mid = (b[:-1] + b[1:]) / 2
        L = np.hypot(d[:, 0], d[:, 1])
        rad = np.hypot(mid[:, 0] - cx, mid[:, 1] - cy)
        ok = (rad >= r0) & (rad <= r1) & (L >= min_len)
        th = np.degrees(np.arctan2(mid[ok, 1] - cy, mid[ok, 0] - cx))        # 0 = 3 o'clock, 90 = 6 o'clock (y down)
        radial = np.arctan2(mid[ok, 1] - cy, mid[ok, 0] - cx)
        sd = np.arctan2(d[ok, 1], d[ok, 0])
        a = np.degrees(np.abs(((sd - radial) + np.pi / 2) % np.pi - np.pi / 2))
        rows.append(np.c_[th, a, L[ok]])
    rows = np.vstack(rows)
    print("%s / %s pass %d (%s): %d stitches on the ring r=%.1f..%.1f mm" % (name, side, pass_idx, c["name"], len(rows), r0, r1))
    clock = {-90: "12h", -45: "1:30", 0: "3h", 45: "4:30", 90: "6h", 135: "7:30", 180: "9h", -135: "10:30"}
    for t0 in (-90, -45, 0, 45, 90, 135, 180, -135):
        dth = np.abs(((rows[:, 0] - t0) + 180) % 360 - 180)
        s = rows[dth < 10]
        if len(s):
            print("   %-6s n=%4d  median angle to radial %5.1f deg   median stitch %.2f mm  max %.2f mm" % (clock[t0], len(s), np.median(s[:, 1]), np.median(s[:, 2]), s[:, 2].max()))


if __name__ == "__main__":
    # badge: white ring r 33.3..37.4 ; outer blue band r 37.6..44
    ring("badge", "ours", 1, 33.6, 37.2)
    ring("badge", "theirs", 1, 33.6, 37.2)
    ring("badge", "ours", 0, 38.5, 43.5)
    ring("badge", "theirs", 0, 38.5, 43.5)
    # thin_lines thick ring: r ~ 35.6..38.6 ; outer thin ring r ~ 43.4..44
    ring("thin_lines", "ours", 1, 35.0, 38.2)
    ring("thin_lines", "theirs", 0, 35.0, 38.2)
    ring("thin_lines", "ours", 1, 42.8, 44.3, min_len=0.3)
