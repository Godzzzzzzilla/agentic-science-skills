#!/usr/bin/env python3
"""Task entrypoint; MODE/TASK_SLUG are injected by the skill generator."""
import os
import sys

MODE = os.environ.get("P2_MODE", "biological_pathway")
TASK_SLUG = "biological-pathway-cartographer"

import p2_core

if __name__ == "__main__":
    sys.exit(p2_core.main(MODE, TASK_SLUG))
