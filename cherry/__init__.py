"""cherry：在 devkit 之上的软件包管理器。

裸脚本与 Python 模块共用同一套源码。为了让内置的 devkit 始终以
``import devkit`` 的方式工作（devkit 内部全部是绝对导入），本包把自己的
目录放到 ``sys.path`` 最前面；这样无论从哪里导入 cherry，都会优先使用
``cherry/devkit``，而不会误用系统里安装的其它 devkit。
"""

from __future__ import annotations

import sys
from pathlib import Path

_package_dir = str(Path(__file__).resolve().parent)
if _package_dir not in sys.path:
    sys.path.insert(0, _package_dir)

from ._version import __version__

__all__ = ["__version__"]
