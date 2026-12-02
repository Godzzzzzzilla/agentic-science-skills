#!/usr/bin/env python3
"""One-command audit; delegates to run.py audit."""
import subprocess, sys
from pathlib import Path
raise SystemExit(subprocess.call([sys.executable, str(Path(__file__).with_name("run.py")), "audit"]))
