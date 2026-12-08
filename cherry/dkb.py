"""cherry 与 devkit 之间的唯一胶水。

cherry 本体不直接依赖 devkit 的内部实现，所有对 devkit 的使用都从这里进出：

* :func:`devkit` 直接执行一条 devkit 命令（等价于 ``devkit <参数...>``）；
* :func:`system` 返回 devkit 检测出的系统标识；
* :func:`expression_namespace` 返回 devkit 表达式系统使用的命名空间。

裸脚本与 Python 模块两种运行方式下，``devkit`` 都可能来自
``cherry/devkit`` 这个内置副本。这里主动把 cherry 包目录放到 ``sys.path``
最前面，保证 ``import devkit`` 命中的是 cherry 自带的那一份。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Sequence

_here = str(Path(__file__).resolve().parent)
if _here not in sys.path:
    sys.path.insert(0, _here)

try:  # 模块版 / 裸脚本都优先使用 cherry 内置的 devkit
    from devkit.cli import main as _cli_main
    from devkit.expr import get_builtin_namespace as _get_builtin_namespace
    from devkit.system import detect_system as _detect_system
except ImportError:  # 兼容以 cherry.dkb 形式导入、且包目录尚未进入 sys.path 的场景
    from .devkit.cli import main as _cli_main
    from .devkit.expr import get_builtin_namespace as _get_builtin_namespace
    from .devkit.system import detect_system as _detect_system

__all__ = ["devkit", "system", "expression_namespace"]


def devkit(command: Sequence[str]) -> int:
    """执行一条 devkit 命令并返回退出码。

    ``command`` 只接受 argv 序列列表，例如 ``["build", "recipe.json"]``。
    调用会阻塞并接管终端，直到 devkit 命令结束。
    """
    argv = list(command)
    return _cli_main(argv)


def system() -> str:
    """返回当前系统标识，例如 ``win_amd64``。"""
    return _detect_system()


def expression_namespace(recipe_path: Path | None = None, system: str | None = None, workdir: Path | None = None) -> dict[str, Any]:
    """构造 devkit 表达式命名空间（供 ``pyeval`` 使用）。"""
    return _get_builtin_namespace(recipe_path, system, workdir)
