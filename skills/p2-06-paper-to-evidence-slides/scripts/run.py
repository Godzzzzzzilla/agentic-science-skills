#!/usr/bin/env python3
"""Task entrypoint; MODE/TASK_SLUG are injected by the skill generator."""
import os
import sys

MODE = os.environ.get("P2_MODE", "paper_to_slides")
TASK_SLUG = "paper-to-evidence-slides"

import p2_core

if __name__ == "__main__":
    sys.exit(p2_core.main(MODE, TASK_SLUG))
