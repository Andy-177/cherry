"""``python -m devkit`` 入口（cherry 内置副本）。"""

from __future__ import annotations

import sys

from devkit.cli import main

if __name__ == "__main__":
    sys.exit(main())
