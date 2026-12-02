"""Shared helpers for the palette track (diag/p1b)."""
import sys, importlib.util
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def load(engine):
    spec = importlib.util.spec_from_file_location("dg_" + engine.replace("/", "_").replace("-", "_"), ROOT/engine/"digitize.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def flat_mask(rgb):
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    return (hi - lo).max(axis=2) <= 18


def used(lab, pal, share=0.0005):
    """Palette indices that hold at least `share` of the design area (the count pal_check.py uses)."""
    n = (lab != -1).sum()
    return [k for k in range(len(pal)) if (lab == k).sum() > share * n]


def fmt(c):
    return "(%d,%d,%d)" % tuple(int(round(v)) for v in c)
