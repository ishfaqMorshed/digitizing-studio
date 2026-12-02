"""Run proto.py's scoring for a few parameter settings.  python sweep.py "PAINT_GRAIN=0.6,PAINT_TRIM=0.2" ..."""
import subprocess, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
