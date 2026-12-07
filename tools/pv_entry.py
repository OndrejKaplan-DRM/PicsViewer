"""Vstupní bod pro PyInstaller (PicsViewer.exe)."""
import sys

from picsviewer.app import main

if __name__ == '__main__':
    sys.exit(main())
