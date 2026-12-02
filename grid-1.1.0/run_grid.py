#!/usr/bin/env python3
"""Convenience launcher for development (without installation)."""
import sys
from pathlib import Path

# Add parent directory to path so `grid` package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from grid.app import main

if __name__ == "__main__":
    sys.exit(main())
