#!/usr/bin/env python3
"""Dashboard server — see scripts/dashboard/ for implementation."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from dashboard.server import main
main()
