"""cherry 源码 -> chpymodule/src/cherry 同步器（壳工程的唯一胶水）。

源码唯一真相在仓库根的 ``cherry/`` 目录（它永远不依赖本工程）；本脚本做两件事：

1. 把 ``../cherry`` 整个包（含 ``devkit`` 内置副本）复制到 ``src/cherry/``；
2. 删除旧文件，避免改名后留下残骸。

构建（pip install / python -m build）时由 setup.py 自动调用；源码目录不存在但
``src/cherry`` 已有内容时跳过复制（sdist 二次构建场景）。
"""

from __future__ import annotations

import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
#: 源码目录（仓库根 cherry/）
SOURCE = HERE.parent / "cherry"
#: 同步目标（src 布局）
TARGET = HERE / "src" / "cherry"


def sync() -> Path:
    """执行同步，返回 ``src/cherry`` 路径。"""
    if SOURCE.is_dir() and any(SOURCE.glob("*.py")):
        if TARGET.exists():
            shutil.rmtree(TARGET)
        shutil.copytree(
            SOURCE,
            TARGET,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )
    elif not any(TARGET.glob("*.py")):
        raise SystemExit(f"cherry 源码目录不存在且无现成副本: {SOURCE}")

    source_devkit = TARGET / "devkit"
    if not source_devkit.is_dir():
        raise SystemExit(
            "cherry 内置 devkit 缺失，请先在仓库根执行 sync_devkit.py"
        )
    return TARGET


if __name__ == "__main__":
    target = sync()
    print(f"已同步 cherry -> {target}")
