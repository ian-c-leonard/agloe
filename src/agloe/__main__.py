"""``python -m agloe`` runs the command, as ``agloe`` does."""

import sys

from agloe.cli import main

# A check that works in several processes starts them from here, and they must not run it.
if __name__ == "__main__":
    sys.exit(main())
