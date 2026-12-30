"""Console entry point (`npp` / `python -m npp`)."""
import sys

from npp.app import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
