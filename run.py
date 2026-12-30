#!/usr/bin/env python3
"""Development launcher (``make run`` / ``python run.py [file1 ...]``).

A thin wrapper around :func:`npp.app.main`; the real logic lives in the
package so installed console scripts and frozen builds behave identically.
"""
import sys

from npp.app import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
