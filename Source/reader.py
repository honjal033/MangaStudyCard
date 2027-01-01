"""Stable entry point used by the Windows launcher and embedded Python runtime."""
import sys
from pathlib import Path

# The embedded runtime disables site imports; add only this application's source root.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.bootstrap import create_app, main

if __name__ == '__main__':
    main()
