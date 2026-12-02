#!/usr/bin/env python3
"""One-command independent audit for the generated deliverables."""
import os
import sys

import p2_core

if __name__ == "__main__":
    sys.exit(p2_core.audit(os.environ.get("P2_OUTPUT", "/app/output"),
                           os.environ.get("P2_WORK", "/app/work")))
